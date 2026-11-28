"""
Tela de Carregamento Estilizada (Splash Screen) com logo, efeito de scanner animado
e fade-in/fade-out suave para abertura do Sistema OCR.
"""
from __future__ import annotations

import os
import tkinter as tk
from typing import Callable, Optional

from PIL import Image, ImageTk

from .config import obter_raiz_projeto
from .theme import PALETA


class SplashScreen(tk.Toplevel):
    """Splash screen leve sem bordas com logo, scanner ciano animado e status de carga."""

    def __init__(self, parent: tk.Misc, logo_path: Optional[str] = None):
        super().__init__(parent)
        self.overrideredirect(True)
        self.configure(bg=PALETA["header"])
        self.attributes("-topmost", True)

        self.width = 520
        self.height = 360
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = (sw - self.width) // 2
        y = (sh - self.height) // 2
        self.geometry(f"{self.width}x{self.height}+{x}+{y}")

        self._alpha = 0.0
        try:
            self.attributes("-alpha", 0.0)
        except Exception:
            pass

        self._animando = True
        self._scan_x = 0
        self._progresso = 0.0
        self._logo_tk = None

        # Canvas principal com borda sutil 1px e fundo escuro
        self.canvas = tk.Canvas(
            self,
            width=self.width,
            height=self.height,
            bg=PALETA["header"],
            highlightthickness=1,
            highlightbackground=PALETA["borda_aero"],
        )
        self.canvas.pack(fill="both", expand=True)

        # Grade de fundo tecnológica muito sutil
        for gx in range(24, self.width, 32):
            self.canvas.create_line(gx, 0, gx, self.height, fill="#0e131d", width=1)
        for gy in range(24, self.height, 32):
            self.canvas.create_line(0, gy, self.width, gy, fill="#0e131d", width=1)

        # Barra de acento superior ciano/roxo
        self.canvas.create_rectangle(0, 0, self.width // 2, 3, fill=PALETA["accent"], outline="")
        self.canvas.create_rectangle(self.width // 2, 0, self.width, 3, fill=PALETA["botao_primario"], outline="")

        # Carregar logo se existir
        caminho_logo = logo_path or self._localizar_logo()
        if caminho_logo and os.path.exists(caminho_logo):
            try:
                img = Image.open(caminho_logo).convert("RGBA")
                img.thumbnail((230, 185), Image.Resampling.LANCZOS)
                self._logo_tk = ImageTk.PhotoImage(img)
                self.canvas.create_image(self.width // 2, 132, image=self._logo_tk)
            except Exception:
                self._desenhar_titulo_fallback()
        else:
            self._desenhar_titulo_fallback()

        # Subtítulo
        self.canvas.create_text(
            self.width // 2,
            245,
            text="Extração Óptica, Classificação Multiclasse & RAG Local",
            fill=PALETA["texto_secundario"],
            font=("Segoe UI", 10),
        )

        # Texto de status dinâmico
        self._status_id = self.canvas.create_text(
            self.width // 2,
            280,
            text="Inicializando módulos do sistema...",
            fill=PALETA["accent"],
            font=("Consolas", 9),
        )

        # Trilha da barra de progresso
        self._bar_x0 = 60
        self._bar_x1 = self.width - 60
        self._bar_y0 = 304
        self._bar_y1 = 312
        self.canvas.create_rectangle(
            self._bar_x0, self._bar_y0, self._bar_x1, self._bar_y1,
            fill=PALETA["fundo_container"], outline=PALETA["borda_aero"], width=1
        )
        self._bar_fill = self.canvas.create_rectangle(
            self._bar_x0, self._bar_y0, self._bar_x0, self._bar_y1,
            fill=PALETA["accent"], outline=""
        )

        # Linha de scanner animada (pulso ciano que percorre o topo)
        self._scan_line = self.canvas.create_rectangle(0, 3, 90, 5, fill=PALETA["accent_violet"], outline="")

        self.canvas.create_text(
            self.width // 2,
            336,
            text="v1.2  •  Arquitetura Local-First",
            fill=PALETA["texto_terciario"],
            font=("Consolas", 8),
        )

        self._animar_entrada()
        self._animar_scanner()

    def _localizar_logo(self) -> Optional[str]:
        raiz = obter_raiz_projeto()
        for rel in ("assets/logo_ocr.png", "logo_ocr.png", "icone_documento.png"):
            p = os.path.join(raiz, rel)
            if os.path.exists(p):
                return p
        return None

    def _desenhar_titulo_fallback(self) -> None:
        self.canvas.create_text(
            self.width // 2,
            125,
            text="SISTEMA OCR",
            fill=PALETA["accent"],
            font=("Segoe UI", 28, "bold"),
        )
        self.canvas.create_text(
            self.width // 2,
            165,
            text="Processamento Inteligente de Documentos",
            fill=PALETA["texto_principal"],
            font=("Segoe UI", 11),
        )

    def _animar_entrada(self) -> None:
        if not self._animando:
            return
        if self._alpha < 1.0:
            self._alpha = min(1.0, self._alpha + 0.12)
            try:
                self.attributes("-alpha", self._alpha)
            except Exception:
                return
            self.after(22, self._animar_entrada)

    def _animar_scanner(self) -> None:
        if not self._animando:
            return
        try:
            self._scan_x = (self._scan_x + 14) % (self.width + 90)
            x0 = self._scan_x - 90
            x1 = self._scan_x
            self.canvas.coords(self._scan_line, x0, 3, x1, 5)
            self.after(28, self._animar_scanner)
        except Exception:
            pass

    def atualizar_progresso(self, fracao: float, mensagem: str) -> None:
        """Atualiza barra (0.0 a 1.0) e texto de status."""
        try:
            self._progresso = max(0.0, min(1.0, float(fracao)))
            larg = self._bar_x1 - self._bar_x0
            x_fim = self._bar_x0 + int(larg * self._progresso)
            self.canvas.coords(self._bar_fill, self._bar_x0, self._bar_y0, x_fim, self._bar_y1)
            self.canvas.itemconfig(self._status_id, text=mensagem)
            self.update_idletasks()
        except Exception:
            pass

    def fechar_suave(self, on_done: Optional[Callable[[], None]] = None) -> None:
        """Executa fade-out suave e destrói a splash screen."""
        self._animando = False

        def _fade():
            if self._alpha > 0.08:
                self._alpha = max(0.0, self._alpha - 0.14)
                try:
                    self.attributes("-alpha", self._alpha)
                    self.after(20, _fade)
                    return
                except Exception:
                    pass
            try:
                self.destroy()
            except Exception:
                pass
            if callable(on_done):
                on_done()

        _fade()
