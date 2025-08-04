import os
import threading
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import whisper
import yt_dlp
import warnings
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
import textwrap
import datetime
from transformers import pipeline

warnings.filterwarnings("ignore")

class YouTubeTranscriberPro:
    def __init__(self, root):
        self.root = root
        self.root.title("YouTube Transcriber Pro v2.0")
        self.root.geometry("1000x700")
        
        # Değişkenler
        self.model = None
        self.current_file = None
        self.summarizer = None
        
        # UI Elementleri
        self.transcribe_btn = None
        self.save_btn = None
        self.summarize_btn = None
        self.url_entry = None
        self.result_text = None
        self.summary_text = None
        self.progress = None
        self.status_var = None
        
        self.setup_ui()
        threading.Thread(target=self.initialize_models, daemon=True).start()

    def initialize_models(self):
        """Modelleri yükle"""
        try:
            self.model = whisper.load_model("base")
            self.summarizer = pipeline("summarization", model="t5-small")
            print("Modeller başarıyla yüklendi")
        except Exception as e:
            messagebox.showerror("Model Hatası", str(e))

    def setup_ui(self):
        """Arayüzü oluştur"""
        style = ttk.Style()
        style.theme_use('clam')
        
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.pack(fill=tk.BOTH, expand=True)

        # URL Giriş
        control_frame = ttk.Frame(main_frame)
        control_frame.pack(fill=tk.X, pady=5)
        
        ttk.Label(control_frame, text="YouTube URL:").pack(side=tk.LEFT)
        self.url_entry = ttk.Entry(control_frame, width=60)
        self.url_entry.pack(side=tk.LEFT, expand=True, padx=5)

        # Butonlar
        btn_frame = ttk.Frame(main_frame)
        btn_frame.pack(pady=10)
        
        self.transcribe_btn = ttk.Button(
            btn_frame, 
            text="Transcribe", 
            command=self.start_transcription
        )
        self.transcribe_btn.pack(side=tk.LEFT, padx=5)

        self.save_btn = ttk.Button(
            btn_frame, 
            text="Save as PDF", 
            state=tk.DISABLED,
            command=lambda: self.save_to_file("pdf")
        )
        self.save_btn.pack(side=tk.LEFT, padx=5)

        self.summarize_btn = ttk.Button(
            btn_frame,
            text="Summarize",
            state=tk.DISABLED,
            command=self.generate_summary
        )
        self.summarize_btn.pack(side=tk.LEFT, padx=5)

        # İlerleme çubuğu
        self.progress = ttk.Progressbar(main_frame, orient=tk.HORIZONTAL, mode='determinate')
        
        # Sekmeler
        self.notebook = ttk.Notebook(main_frame)
        
        # Transkript sekmesi
        transcribe_tab = ttk.Frame(self.notebook)
        self.result_text = tk.Text(
            transcribe_tab, 
            wrap=tk.WORD, 
            font=('Consolas', 10),
            padx=10, 
            pady=10
        )
        scrollbar = ttk.Scrollbar(transcribe_tab, command=self.result_text.yview)
        self.result_text.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.result_text.pack(fill=tk.BOTH, expand=True)
        
        # Özet sekmesi
        summary_tab = ttk.Frame(self.notebook)
        self.summary_text = tk.Text(
            summary_tab,
            wrap=tk.WORD,
            font=('Consolas', 10),
            padx=10,
            pady=10
        )
        self.summary_text.pack(fill=tk.BOTH, expand=True)
        
        self.notebook.add(transcribe_tab, text="Transcription")
        self.notebook.add(summary_tab, text="Summary")
        self.notebook.pack(fill=tk.BOTH, expand=True)

        # Durum çubuğu
        self.status_var = tk.StringVar(value="Ready")
        ttk.Label(main_frame, textvariable=self.status_var, relief=tk.SUNKEN).pack(fill=tk.X)

    def start_transcription(self):
        """Transkripsiyonu başlat"""
        url = self.url_entry.get().strip()
        if not url:
            messagebox.showerror("Error", "Please enter a valid YouTube URL")
            return
            
        self.transcribe_btn.config(state=tk.DISABLED)
        self.save_btn.config(state=tk.DISABLED)
        self.summarize_btn.config(state=tk.DISABLED)
        self.progress["value"] = 0
        self.result_text.delete(1.0, tk.END)
        self.status_var.set("Processing...")
        
        threading.Thread(target=self.run_transcription, args=(url,), daemon=True).start()

    def run_transcription(self, url):
        """Transkripsiyon işlemini yürüt"""
        try:
            # 1. Ses indirme
            self.status_var.set("Downloading audio...")
            audio_path = self.download_audio(url)
            self.current_file = audio_path
            
            # 2. Transkripsiyon
            self.status_var.set("Transcribing...")
            transcript = self.transcribe_audio(audio_path)
            
            # 3. Sonuçları göster
            self.result_text.insert(tk.END, transcript)
            self.save_btn.config(state=tk.NORMAL)
            self.summarize_btn.config(state=tk.NORMAL)
            self.status_var.set("Done")
            
        except Exception as e:
            messagebox.showerror("Error", str(e))
        finally:
            if hasattr(self, 'current_file') and os.path.exists(self.current_file):
                os.remove(self.current_file)
            self.transcribe_btn.config(state=tk.NORMAL)

    def download_audio(self, url):
        """YouTube'dan ses indir"""
        try:
            ydl_opts = {
                'format': 'bestaudio/best',
                'outtmpl': 'temp_audio.%(ext)s',
                'quiet': True,
                'postprocessors': [{
                    'key': 'FFmpegExtractAudio',
                    'preferredcodec': 'mp3',
                }]
            }
            
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                return ydl.prepare_filename(info).replace('.webm', '.mp3')
                
        except Exception as e:
            raise Exception(f"Download error: {str(e)}")

    def transcribe_audio(self, audio_path):
        """Sesi metne çevir"""
        try:
            if not self.model:
                self.model = whisper.load_model("base")
                
            result = self.model.transcribe(audio_path)
            return result["text"]
        except Exception as e:
            raise Exception(f"Transcription error: {str(e)}")

    def generate_summary(self):
        """Özet oluştur"""
        text = self.result_text.get(1.0, tk.END)
        if len(text) < 100:
            messagebox.showwarning("Warning", "Text too short for summarization")
            return
            
        try:
            summary = self.summarizer(text, max_length=150, min_length=30)[0]['summary_text']
            self.summary_text.delete(1.0, tk.END)
            self.summary_text.insert(tk.END, summary)
            self.notebook.select(1)  # Özet sekmesine geç
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def save_to_file(self, file_type):
        """Dosyaya kaydet"""
        text = self.result_text.get(1.0, tk.END)
        if not text.strip():
            return
            
        file_path = filedialog.asksaveasfilename(
            defaultextension=f".{file_type}",
            filetypes=[
                ("PDF Files", "*.pdf"), 
                ("Text Files", "*.txt"),
                ("All Files", "*.*")
            ],
            title=f"Save as {file_type.upper()}"
        )
        
        if file_path:
            try:
                if file_type == "pdf":
                    self.save_to_pdf(text, file_path)
                else:
                    with open(file_path, "w", encoding="utf-8") as f:
                        f.write(text)
                
                messagebox.showinfo("Success", f"Saved to {file_path}")
            except Exception as e:
                messagebox.showerror("Error", str(e))

    def save_to_pdf(self, text, filename):
        """PDF olarak kaydet"""
        c = canvas.Canvas(filename, pagesize=letter)
        width, height = letter
        y = height - 50
        margin = 50
        
        for line in textwrap.wrap(text, width=100):
            c.drawString(margin, y, line)
            y -= 15
            if y < 50:
                c.showPage()
                y = height - 50
        c.save()

def main():
    root = tk.Tk()
    app = YouTubeTranscriberPro(root)
    root.mainloop()

if __name__ == "__main__":
    main()