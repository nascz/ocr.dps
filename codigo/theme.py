"""
Tema e constantes compartilhadas para a GUI
Paleta com gradientes suaves e cores modernas
"""
PALETA = {
    "fundo_escuro": "#1a1f2e",
    "fundo_claro": "#252d3d",
    "header": "#0f1419",
    "accent": "#9d84e5",
    "texto_principal": "#e8e4f3",
    "texto_secundario": "#a8a0c0",
    "botao_primario": "#7c5ce6",
    "botao_secundario": "#5a3fb0",
    "botao_hover": "#8d7aef",
    "sucesso": "#6ecf7f",
    "atencao": "#f5b866",
    "erro": "#e86a6a",
    "gradiente_start": "#1a1f2e",
    "gradiente_end": "#252d3d",
}

def apply_customtkinter_theme(ctk):
    """Aplica algumas configurações padrão ao customtkinter (chamado pela GUI)."""
    try:
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
    except Exception:
        pass
