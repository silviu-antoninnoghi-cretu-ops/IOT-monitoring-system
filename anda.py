import fitz  # PyMuPDF
import json
import re
import os
import tkinter as tk
from tkinter import messagebox
from PIL import Image, ImageTk
import random

# --- CONFIGURARE ---
NUME_PDF = "GRILE STATICĂ  (1).pdf"  # Asigură-te că numele este exact
FOLDER_IMAGINI = "imagini_quiz"
FISIER_INTREBARI = "intrebari.json"

# ==============================================================================
# PARTEA 1: SCRAPER PDF (Extrage întrebări + imagini)
# ==============================================================================
def curata_text(text):
    """Curăță textul de caractere nedorite."""
    return text.replace('\n', ' ').strip()

def extrage_date_din_pdf():
    if not os.path.exists(NUME_PDF):
        messagebox.showerror("Eroare", f"Nu am găsit fișierul PDF: {NUME_PDF}\nPune-l în același folder cu scriptul.")
        return []

    print("Încep scanarea PDF-ului... (poate dura puțin)")
    try:
        doc = fitz.open(NUME_PDF)
    except Exception as e:
        messagebox.showerror("Eroare PDF", f"Nu pot deschide PDF-ul: {e}")
        return []

    intrebari = []
    
    if not os.path.exists(FOLDER_IMAGINI):
        os.makedirs(FOLDER_IMAGINI)

    # Regex patterns
    pattern_start_intrebare = re.compile(r"(.*?)\*$") # Linii care se termină cu *
    pattern_scor = re.compile(r"(\d)/1") # Găsește scorul (0/1 sau 1/1)
    
    for i, page in enumerate(doc):
        text_blocks = page.get_text("blocks")
        text_blocks.sort(key=lambda b: b[1]) # Sortare verticală (top-down)

        current_q = None
        
        for block in text_blocks:
            text = block[4].strip()
            bbox = block[:4] # x0, y0, x1, y1
            
            # 1. Detectare Început Întrebare
            match_q = pattern_start_intrebare.search(text)
            if match_q and not current_q:
                current_q = {
                    "id": len(intrebari) + 1,
                    "text": curata_text(match_q.group(1)),
                    "page": i,
                    "bbox_start": bbox[1], # Y0
                    "variante": [],
                    "corect_index": -1,
                    "scor_detectat": 0,
                    "has_image": False
                }
                continue

            # 2. Detectare Variante și Final Întrebare
            if current_q:
                # Verificăm dacă e bloc de scor (Final de întrebare)
                match_scor = pattern_scor.search(text)
                if match_scor:
                    current_q['bbox_end'] = bbox[1] # Y-ul scorului
                    current_q['scor_detectat'] = int(match_scor.group(1))
                    
                    # --- FIX PENTRU IMAGINE (COORDONATE) ---
                    y_start = current_q['bbox_start'] - 5 
                    if y_start < 0: y_start = 0
                    
                    y_end = current_q['bbox_end'] - 20 # Scădem mai puțin
                    
                    # Verificare critică: Dacă y_end e mai mic decât y_start, le ajustăm
                    if y_end <= y_start + 10:
                        y_end = y_start + 150 # Înălțime minimă default dacă calculul eșuează
                    
                    # Nu depăși înălțimea paginii
                    if y_end > page.rect.height:
                        y_end = page.rect.height

                    try:
                        zoom = 2
                        mat = fitz.Matrix(zoom, zoom)
                        # Definim zona de tăiere
                        rect_crop = fitz.Rect(0, y_start, page.rect.width, y_end)
                        
                        pix = page.get_pixmap(matrix=mat, clip=rect_crop)
                        
                        # Verificăm dacă pixmap-ul e valid înainte de salvare
                        if pix.width > 0 and pix.height > 0:
                            img_path = os.path.join(FOLDER_IMAGINI, f"q_{current_q['id']}.png")
                            pix.save(img_path)
                            current_q['img_path'] = img_path
                        else:
                            current_q['img_path'] = "" # Nu salvăm imagini goale
                            
                    except Exception as e:
                        print(f"Eroare la extragerea imaginii pentru întrebarea {current_q['id']}: {e}")
                        current_q['img_path'] = ""

                    intrebari.append(current_q)
                    current_q = None
                    continue

                # Căutare variante în text
                lines = text.split('\n')
                for linie in lines:
                    linie = linie.strip()
                    if re.match(r"^[a-d][\.\)]", linie) or re.match(r"^Option \d", linie):
                        clean_opt = re.sub(r"^[a-d][\.\)]\s*", "", linie.replace("☑", "").replace("☐", "")).strip()
                        current_q['variante'].append(clean_opt)
                        if ("☑" in linie or "◉" in linie) and current_q.get('scor_detectat', 0) == 1:
                            current_q['corect_text'] = clean_opt

    # Salvare JSON
    with open(FISIER_INTREBARI, 'w', encoding='utf-8') as f:
        json.dump(intrebari, f, indent=4, ensure_ascii=False)
    
    print(f"Gata! Am extras {len(intrebari)} întrebări.")
    return intrebari
# ==============================================================================
# PARTEA 2: INTERFAȚA GRAFICĂ (QUIZ)
# ==============================================================================
class QuizApp:
    def __init__(self, root, intrebari):
        self.root = root
        self.root.title("Simulator Grile - PDF Mode")
        self.root.geometry("1000x800")
        self.root.configure(bg="#333")

        self.intrebari = intrebari
        # Filtru: păstrăm doar întrebările care au variante (pentru siguranță)
        self.intrebari = [q for q in self.intrebari if len(q['variante']) >= 2]
        random.shuffle(self.intrebari)
        
        self.idx = 0
        self.score = 0
        
        self.setup_ui()
        self.load_question()

    def setup_ui(self):
        # Zonă Imagine (Scrollable dacă e nevoie, dar fit to height e mai bine)
        self.img_label = tk.Label(self.root, bg="#333", text="Imagine")
        self.img_label.pack(pady=10, fill="both", expand=True)

        # Zonă Text Întrebare (Extrasă)
        self.txt_label = tk.Label(self.root, text="", font=("Arial", 12, "bold"), bg="#333", fg="white", wraplength=900)
        self.txt_label.pack(pady=5)

        # Container Butoane
        self.btns_frame = tk.Frame(self.root, bg="#333")
        self.btns_frame.pack(pady=20, fill="x")
        
        self.buttons = []
        for i in range(4):
            btn = tk.Button(self.btns_frame, text="", font=("Arial", 11), bg="white", 
                            command=lambda x=i: self.check(x), wraplength=800)
            btn.pack(pady=5, fill="x", padx=50)
            self.buttons.append(btn)
            
        self.lbl_feedback = tk.Label(self.root, text="", font=("Arial", 14), bg="#333", fg="yellow")
        self.lbl_feedback.pack(pady=10)
        
        self.btn_next = tk.Button(self.root, text="Următoarea ->", command=self.next_q, state="disabled", bg="#007BFF", fg="white")
        self.btn_next.pack(pady=10, ipadx=20)

    def load_question(self):
        if self.idx >= len(self.intrebari):
            messagebox.showinfo("Final", f"Scor: {self.score}/{len(self.intrebari)}")
            self.root.quit()
            return

        q = self.intrebari[self.idx]
        
        # 1. Afișare Text
        self.txt_label.config(text=f"Întrebarea {self.idx+1}: {q['text']}")
        
        # 2. Afișare Imagine
        if os.path.exists(q['img_path']):
            pil_img = Image.open(q['img_path'])
            # Resize să încapă în ecran
            max_h = 450
            ratio = min(1000/pil_img.width, max_h/pil_img.height)
            new_size = (int(pil_img.width*ratio), int(pil_img.height*ratio))
            pil_img = pil_img.resize(new_size, Image.Resampling.LANCZOS)
            
            self.photo = ImageTk.PhotoImage(pil_img)
            self.img_label.config(image=self.photo, text="")
        else:
            self.img_label.config(image="", text="(Imagine lipsă)")

        # 3. Variante
        self.current_vars = list(q['variante'])
        # Dacă avem < 4 variante, completăm cu unele goale sau lăsăm așa
        while len(self.current_vars) < 4: self.current_vars.append("-")
            
        random.shuffle(self.current_vars)
        
        # Încercăm să găsim răspunsul corect din datele extrase
        # NOTĂ: Pentru că extragerea automată a corectitudinii e dificilă din PDF-uri scanate text,
        # aici scriptul va evidenția ce a detectat el (dacă a detectat), sau te va lăsa să verifici vizual.
        # În acest script, logica e: dacă nu știm sigur răspunsul, butonul "Next" îți permite să treci mai departe.
        
        self.correct_ans = q.get('corect_text', None) 

        for i, btn in enumerate(self.buttons):
            btn.config(text=self.current_vars[i], state="normal", bg="white")
            if self.current_vars[i] == "-":
                btn.pack_forget()
            else:
                btn.pack(pady=5, fill="x", padx=50)

        self.lbl_feedback.config(text="")
        self.btn_next.config(state="disabled")

    def check(self, btn_idx):
        chosen = self.current_vars[btn_idx]
        
        # Feedback Vizual
        if self.correct_ans and chosen == self.correct_ans:
            self.buttons[btn_idx].config(bg="#28a745") # Verde
            self.lbl_feedback.config(text="Corect! (Conform detecției automate)", fg="#28a745")
            self.score += 1
        elif self.correct_ans:
            self.buttons[btn_idx].config(bg="#dc3545") # Roșu
            self.lbl_feedback.config(text=f"Greșit. Corect era: {self.correct_ans}", fg="#dc3545")
        else:
            self.buttons[btn_idx].config(bg="orange")
            self.lbl_feedback.config(text="Răspuns înregistrat. (Nu am detectat răspunsul corect în PDF)", fg="orange")

        for btn in self.buttons:
            btn.config(state="disabled")
        self.btn_next.config(state="normal")

    def next_q(self):
        self.idx += 1
        self.load_question()

# ==============================================================================
# MAIN
# ==============================================================================
if __name__ == "__main__":
    # 1. Verificăm datele
    if not os.path.exists(FISIER_INTREBARI):
        data = extrage_date_din_pdf()
    else:
        with open(FISIER_INTREBARI, 'r', encoding='utf-8') as f:
            data = json.load(f)
    
    if not data:
        print("Nu s-au putut încărca întrebările.")
    else:
        # 2. Pornim GUI
        root = tk.Tk()
        app = QuizApp(root, data)
        root.mainloop()