import pytest
import customtkinter as ctk

from codigo.gui_ocr import OCRguiModerna


def test_gui_smoke_navegacao_abas():
    """Teste de fumaça da interface gráfica: inicializa janela, testa abas e fecha sem erros."""
    root = ctk.CTk()
    root.withdraw()  # Não abrir janela visual durante CI/testes
    
    app = OCRguiModerna(root)
    root.update()

    abas_esperadas = ["processar", "resultados", "historico", "chat", "stats"]
    
    for aba in abas_esperadas:
        app.mudar_aba(aba)
        root.update()
        assert app.aba_atual == aba

    root.destroy()
