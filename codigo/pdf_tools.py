"""
Utilidades para extrair texto de PDFs e opcionalmente traduzir usando DeepSeek.

Dependências:
- pypdf
- deep-translator (fallback de tradução)
- opcional: DEEPSEEK_API_KEY para tradução via LLM
"""
import os
from typing import Optional, Tuple

try:
    from pypdf import PdfReader
except (ImportError, ModuleNotFoundError) as e:
    PdfReader = None
    _pdf_err = e


def _fallback_translate(text: str, target_lang: str) -> Optional[str]:
    try:
        from deep_translator import GoogleTranslator
        return GoogleTranslator(source="auto", target=target_lang).translate(text)
    except (ImportError, ModuleNotFoundError, AttributeError):
        return None


def _try_deepseek_translate(text: str, target_lang: str) -> Optional[str]:
    try:
        from .ai_deepseek import translate_with_deepseek
    except (ImportError, ModuleNotFoundError):
        try:
            from ai_deepseek import translate_with_deepseek
        except (ImportError, ModuleNotFoundError):
            return None
    return translate_with_deepseek(text, target_lang)


def extract_pdf_text(pdf_path: str) -> str:
    if PdfReader is None:
        raise RuntimeError(f"pypdf não disponível: {_pdf_err}")

    reader = PdfReader(pdf_path)
    partes = []
    for idx, page in enumerate(reader.pages, start=1):
        try:
            txt = page.extract_text() or ""
        except (ValueError, AttributeError):
            txt = ""
        if txt.strip():
            partes.append(f"[p.{idx}]\n{txt.strip()}\n")
    return "\n".join(partes).strip()


def save_text(content: str, dest_dir: str, base_name: str) -> str:
    os.makedirs(dest_dir, exist_ok=True)
    out_path = os.path.join(dest_dir, base_name)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(content)
    return out_path


def process_pdf(pdf_path: str, resultados_dir: str, target_lang: Optional[str] = None) -> Tuple[str, Optional[str]]:
    """Extrai texto do PDF e, se target_lang for informado, traduz.

    Retorna (texto_path, traducao_path|None).
    """
    if not os.path.isfile(pdf_path):
        raise FileNotFoundError(pdf_path)

    texto = extract_pdf_text(pdf_path)
    nome = os.path.splitext(os.path.basename(pdf_path))[0]

    texto_path = save_text(texto, resultados_dir, f"{nome}_texto.txt")

    traducao_path = None
    if target_lang:
        traduzido = _try_deepseek_translate(texto, target_lang)
        if not traduzido:
            traduzido = _fallback_translate(texto, target_lang)

        if traduzido:
            traducao_path = save_text(traduzido, resultados_dir, f"{nome}_traduzido_{target_lang}.txt")

    return texto_path, traducao_path
