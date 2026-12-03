import tkinter as tk
from tkinter import scrolledtext
import pytest
import customtkinter as ctk

from codigo.gui_ocr import OCRguiModerna
from codigo.theme import DarkScrolledText


def test_gui_smoke_navegacao_abas():
    """Teste de fumaça da interface gráfica: inicializa janela, valida UI escura/escala/abas e fecha sem erros."""
    root = ctk.CTk()
    root.withdraw()  # Não abrir janela visual durante CI/testes

    app = OCRguiModerna(root)
    root.update()

    # Escala até 150% e sparkline/toast de Fase 1
    valores_escala = app.escala_menu.cget("values")
    assert "150%" in valores_escala
    assert isinstance(app.spark_canvas, tk.Canvas)
    app.mostrar_toast("Teste Toast", "Subtitulo teste")
    root.update()
    assert app._toast_frame is not None
    app._fechar_toast()

    abas_esperadas = ["processar", "resultados", "historico", "chat", "stats"]
    for aba in abas_esperadas:
        app.mudar_aba(aba)
        root.update()
        assert app.aba_atual == aba

    # Garantir remoção das faixas brancas nativas (ScrolledText / tk.Scrollbar) nos visualizadores
    pp = app.processing_panel
    assert isinstance(pp.texto_resultado, DarkScrolledText)
    assert hasattr(pp, "lbl_pipeline_status")
    rv = app.results_viewer
    assert not isinstance(rv.scrollbar, tk.Scrollbar)
    assert isinstance(rv.preview, DarkScrolledText)
    assert isinstance(rv.ficha_box, DarkScrolledText)
    assert not isinstance(rv.preview, scrolledtext.ScrolledText)

    cp = app.chat_panel
    assert isinstance(cp.texto_historico, DarkScrolledText)

    # Dashboard em Estatísticas deve possuir gráficos em Canvas
    stats_panel = app.stats_panel
    canvases = []

    def _coletar_canvas(widget):
        for ch in widget.winfo_children():
            if isinstance(ch, tk.Canvas):
                canvases.append(ch)
            _coletar_canvas(ch)

    _coletar_canvas(stats_panel)
    assert len(canvases) >= 2

    root.destroy()


def test_results_viewer_atualizar_e_modal_csv(tmp_path):
    """Garante que o botão Atualizar recarrega arquivos removidos e que a prévia CSV abre sem erro."""
    from codigo.results_viewer import ResultsViewer

    root = ctk.CTk()
    root.withdraw()

    txt_teste = tmp_path / "doc_avulso_teste.txt"
    txt_teste.write_text("Documento de teste para atualizar pasta", encoding="utf-8")

    rv = ResultsViewer(root, str(tmp_path))
    rv.pack()
    root.update()
    assert any(it["nome_arquivo"] == "doc_avulso_teste.txt" for it in rv._itens_visiveis)

    txt_teste.unlink()
    # Simula clique no botão Atualizar (force=True)
    rv.refresh(force=True)
    root.update()
    assert not any(it["nome_arquivo"] == "doc_avulso_teste.txt" for it in rv._itens_visiveis)

    csv_teste = tmp_path / "planilha_teste.csv"
    csv_teste.write_text("ID;Arquivo;Classe\n1;doc.jpg;boletim\n", encoding="utf-8-sig")

    app = OCRguiModerna(root)
    app._exibir_previa_csv_modal(str(csv_teste), "Prévia Teste")
    root.update()

    root.destroy()
