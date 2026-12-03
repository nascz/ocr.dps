"""Extração de texto de PDFs digitais e escaneados (PyPDF + PyMuPDF/OCR fallback) e tradução."""
from __future__ import annotations

import logging
import os
import re
import tempfile
from typing import Callable, Optional, Tuple

logger = logging.getLogger(__name__)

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


def _tem_texto_util(texto: str, minimo_alfanum: int = 20) -> bool:
    """Verifica se a página possui texto extraível suficiente ou se parece ser página escaneada."""
    if not texto:
        return False
    return len(re.findall(r"[a-zA-Z0-9áéíóúâêîôûãõçÁÉÍÓÚÂÊÎÔÛÃÕÇ]", texto)) >= minimo_alfanum


def _ocr_pagina_fitz(fitz_page, dpi: int = 200) -> str:
    """Renderiza página PDF em PNG temporário via PyMuPDF e executa pipeline OCR completo."""
    from .ocr_funcoes import processar_imagem_completo

    pix = fitz_page.get_pixmap(dpi=dpi)
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
            tmp_path = tf.name
        pix.save(tmp_path)
        res = processar_imagem_completo(tmp_path, colaborar_ia=False)
        return (res.texto or "").strip() if res else ""
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def extract_pdf_text(
    pdf_path: str,
    callback_progresso: Optional[Callable[[int, int, str], None]] = None,
) -> str:
    """Extrai texto de PDF página a página, aplicando fallback OCR via PyMuPDF em páginas escaneadas."""
    if PdfReader is None:
        raise RuntimeError(f"pypdf não disponível: {_pdf_err}")

    reader = PdfReader(pdf_path)
    total_pags = len(reader.pages)

    fitz_doc = None
    try:
        import fitz  # PyMuPDF
        fitz_doc = fitz.open(pdf_path)
    except Exception:
        fitz_doc = None

    partes = []
    try:
        for idx, page in enumerate(reader.pages, start=1):
            if callable(callback_progresso):
                try:
                    callback_progresso(total_pags, idx, f"Página {idx}/{total_pags}")
                except Exception:
                    pass

            try:
                txt = page.extract_text() or ""
            except (ValueError, AttributeError):
                txt = ""

            # Fallback 1: PyMuPDF texto nativo (alguns PDFs têm fontes mal decodificadas no pypdf)
            if not _tem_texto_util(txt) and fitz_doc is not None and (idx - 1) < len(fitz_doc):
                try:
                    txt_fitz = fitz_doc[idx - 1].get_text("text") or ""
                    if _tem_texto_util(txt_fitz):
                        txt = txt_fitz
                except Exception:
                    pass

            # Fallback 2: PDF escaneado (imagem pura) -> renderiza página e roda OCR
            if not _tem_texto_util(txt) and fitz_doc is not None and (idx - 1) < len(fitz_doc):
                try:
                    txt_ocr = _ocr_pagina_fitz(fitz_doc[idx - 1])
                    if txt_ocr.strip():
                        txt = txt_ocr
                        logger.info("PDF '%s' p.%d processada via OCR (página escaneada).", os.path.basename(pdf_path), idx)
                except Exception as e_ocr:
                    logger.debug("Fallback OCR falhou na página %d de %s: %s", idx, pdf_path, e_ocr)

            if txt.strip():
                partes.append(f"[p.{idx}]\n{txt.strip()}\n")
    finally:
        if fitz_doc is not None:
            try:
                fitz_doc.close()
            except Exception:
                pass

    return "\n".join(partes).strip()


def save_text(content: str, dest_dir: str, base_name: str) -> str:
    os.makedirs(dest_dir, exist_ok=True)
    out_path = os.path.join(dest_dir, base_name)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(content)
    return out_path


def process_pdf(pdf_path: str, resultados_dir: str, target_lang: Optional[str] = None) -> Tuple[str, Optional[str]]:
    """Extrai texto do PDF (nativo ou escaneado) e, se target_lang for informado, traduz."""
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
