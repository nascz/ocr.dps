"""
OCR Documentos - Sistema de Processamento de Documentos com IA

Módulos principais:
- ocr_funcoes: Processamento OCR com Tesseract
- gui_ocr: Interface gráfica CustomTkinter
- history: Gerenciamento de histórico/metadados
- ai_deepseek: Integração DeepSeek (tradução/LLM)
- pdf_tools: Extração e tradução de PDFs
- database: Schema SQLite para armazenamento persistente
"""

__version__ = "1.0.0"
__author__ = "Marcus - Estágio"

# Imports de conveniência
try:
    from codigo.ocr_funcoes import processar_imagem, listar_imagens, criar_imagem_teste
    from cdigo.history import GerenciadorDocumentos, exportar_para_csv
    from cdigo.config import load_config, save_config
    from cdigo.ai_deepseek import run_completion, translate_with_deepseek
    from cdigo.pdf_tools import extract_pdf_text, process_pdf
except ImportError:
    pass

__all__ = [
    'processar_imagem',
    'listar_imagens',
    'GerenciadorDocumentos',
    'load_config',
    'run_completion',
    'translate_with_deepseek',
    'process_pdf',
]
