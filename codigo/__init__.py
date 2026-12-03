"""
OCR Documentos - Sistema de Processamento de Documentos com IA Local-First.

Módulos principais:
- preprocessamento / ocr_funcoes / ocr_engines: Pré-análise óptica, OCR multi-motor e auto-rotação
- verificacao: Avaliação determinística de integridade e revisão fiel assistida por IA
- document_classifier / kie / duplicidade: Classificação multiclasse, extração estruturada e auditoria
- rag / chunker / embeddings / vectorstore: Indexação e busca híbrida (vetorial 768d + lexical/fuzzy)
- llm_router / metricas / db_metricas: Roteador local-first com Modo Privado LGPD e telemetria
- gui_ocr: Interface gráfica CustomTkinter
"""

try:
    from .version import __version__
except ImportError:
    __version__ = "1.3.1"
__author__ = "OCR_Documentos"

try:
    from .ocr_funcoes import processar_imagem, listar_imagens, criar_imagem_teste
    from .history import GerenciadorDocumentos, exportar_para_csv
    from .config import load_config, save_config
    from .ai_deepseek import run_completion, translate_with_deepseek
    from .pdf_tools import extract_pdf_text, process_pdf
except ImportError:
    pass

__all__ = [
    "processar_imagem",
    "listar_imagens",
    "GerenciadorDocumentos",
    "load_config",
    "run_completion",
    "translate_with_deepseek",
    "process_pdf",
]
