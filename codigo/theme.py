"""
Tema e constantes compartilhadas para a GUI.
Estética: Dark Tech-Punk Organizado (Cores Vivas, Alto Contraste, Alta Densidade e Elegância Moderna).
"""

PALETA = {
    # Superfícies & Backgrounds
    "fundo_escuro": "#0d0f14",        # Fundo base (Obsidian Carbon)
    "fundo_claro": "#131722",         # Superfície de cards e abas (Titanium Dark)
    "fundo_container": "#181e2b",     # Painéis internos elevados
    "header": "#090b0f",              # Barra superior ultra-dark
    "console_bg": "#080a0f",          # Background dos terminais e áreas de código
    "card_bg": "#121622",             # Fundo dos cards de status

    # Cores de Acento Punk (Vibrantes & Rigorosas)
    "accent": "#06b6d4",              # Cyber Cyan (foco, precisão técnica)
    "accent_violet": "#a855f7",       # Neon Violet (identidade principal)
    "accent_secondary": "#8b5cf6",    # Electric Purple
    "neon_green": "#10b981",          # Acid Lime / Emerald (sucesso verificado)
    "nature_green": "#10b981",        # Compatibilidade
    "neon_amber": "#f59e0b",          # Hazard Amber (alertas e pendências)
    "neon_rose": "#f43f5e",           # Hot Crimson (falhas e erros críticos)

    # Tipografia & Hierarquia
    "texto_principal": "#f1f5f9",     # Branco gelo nítido de alta legibilidade
    "texto_secundario": "#94a3b8",    # Slate blue atenuado
    "texto_terciario": "#64748b",     # Cinza aço
    "texto_branco": "#ffffff",
    "texto_destaque": "#38bdf8",      # Azul elétrico

    # Botões & Estados
    "botao_primario": "#7c3aed",      # Roxo Cyber principal
    "botao_hover": "#9333ea",         # Roxo vivo ao passar o mouse
    "botao_secundario": "#1e293b",    # Botão neutro escuro com alto contraste
    "botao_cyan": "#0891b2",          # Botão ciano de ação especial
    "botao_cyan_hover": "#06b6d4",
    "botao_danger": "#be123c",
    "botao_danger_hover": "#e11d48",

    # Status Semânticos
    "sucesso": "#10b981",
    "atencao": "#f59e0b",
    "erro": "#f43f5e",

    # Bordas e Linhas Tecnológicas (1px nítido)
    "borda_aero": "#222a3d",          # Borda discreta de corte limpo
    "borda_ativa": "#06b6d4",         # Borda de seleção / foco ciano
    "borda_violet": "#a855f7",        # Borda de acento roxo

    # Gradientes
    "gradiente_start": "#0d0f14",
    "gradiente_end": "#131722",
}


import tkinter as tk


def apply_customtkinter_theme(ctk):
    """Aplica configurações padrão modernas ao CustomTkinter."""
    try:
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
    except Exception:
        pass


class DarkScrolledText:
    """Widget Text escuro com CTkScrollbar integrada (sem barra branca nativa do Windows)."""

    _FRAME_KEYS = {
        "fg_color", "border_color", "border_width", "corner_radius"
    }

    def __init__(
        self,
        parent,
        font=("Consolas", 10),
        bg=None,
        fg=None,
        insertbackground=None,
        wrap="word",
        height=12,
        padx=8,
        pady=8,
        state="normal",
        highlightthickness=1,
        highlightbackground=None,
        highlightcolor=None,
        relief="flat",
        borderwidth=0,
        **extra_text_kw,
    ):
        import customtkinter as ctk

        bg_cor = bg or PALETA["console_bg"]
        fg_cor = fg or PALETA["texto_principal"]
        cursor_cor = insertbackground or PALETA["accent"]
        borda_cor = highlightbackground or PALETA["borda_aero"]
        espessura_borda = 1 if highlightthickness else 0

        self.frame = ctk.CTkFrame(
            parent,
            fg_color=bg_cor,
            corner_radius=5,
            border_width=espessura_borda,
            border_color=borda_cor,
        )
        self.frame.grid_rowconfigure(0, weight=1)
        self.frame.grid_columnconfigure(0, weight=1)

        self._text = tk.Text(
            self.frame,
            font=font,
            bg=bg_cor,
            fg=fg_cor,
            insertbackground=cursor_cor,
            relief=relief,
            borderwidth=0,
            highlightthickness=0,
            wrap=wrap,
            height=height,
            padx=padx,
            pady=pady,
            selectbackground=PALETA["botao_primario"],
            selectforeground=PALETA["texto_branco"],
            **extra_text_kw,
        )
        self._text.grid(row=0, column=0, sticky="nsew", padx=(2, 0), pady=2)

        self._scrollbar = ctk.CTkScrollbar(
            self.frame,
            orientation="vertical",
            command=self._text.yview,
            fg_color="transparent",
            button_color=PALETA["borda_aero"],
            button_hover_color=PALETA["botao_primario"],
            width=12,
        )
        self._scrollbar.grid(row=0, column=1, sticky="ns", padx=(2, 2), pady=3)
        self._text.configure(yscrollcommand=self._scrollbar.set)

        if state != "normal":
            self._text.configure(state=state)

    def pack(self, **kwargs):
        return self.frame.pack(**kwargs)

    def grid(self, **kwargs):
        return self.frame.grid(**kwargs)

    def place(self, **kwargs):
        return self.frame.place(**kwargs)

    def pack_forget(self):
        return self.frame.pack_forget()

    def grid_forget(self):
        return self.frame.grid_forget()

    def config(self, **kwargs):
        return self.configure(**kwargs)

    def configure(self, **kwargs):
        frame_kw = {k: kwargs.pop(k) for k in list(kwargs) if k in self._FRAME_KEYS}
        if frame_kw:
            self.frame.configure(**frame_kw)
        if kwargs:
            self._text.configure(**kwargs)

    def __getattr__(self, nome):
        return getattr(self._text, nome)
