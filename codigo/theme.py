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


def apply_customtkinter_theme(ctk):
    """Aplica configurações padrão modernas ao CustomTkinter."""
    try:
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
    except Exception:
        pass
