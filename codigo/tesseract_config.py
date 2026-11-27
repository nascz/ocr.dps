"""
Detecção centralizada do motor Tesseract OCR no Windows (Portátil + Sistema).

Ordem de prioridade:
1. Pasta portátil './tesseract/tesseract.exe' ao lado do executável/projeto (zero instalação).
2. Variável PATH do sistema operacional.
3. Diretórios padrão de instalação no Windows (Program Files / AppData).
"""
import os
import shutil
import sys
from typing import Optional, Tuple


def _raiz_aplicacao() -> str:
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def find_tesseract() -> Tuple[Optional[str], Optional[str]]:
    """Retorna (tesseract_cmd, tessdata_dir) priorizando versão portátil embutida."""
    raiz = _raiz_aplicacao()
    candidates = [
        os.path.join(raiz, "tesseract", "tesseract.exe"),
        os.path.join(raiz, "_internal", "tesseract", "tesseract.exe"),
    ]

    path_from_which = shutil.which("tesseract")
    if path_from_which:
        candidates.append(path_from_which)

    candidates += [
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
        os.path.join(os.path.expanduser("~"), r"AppData\Local\Programs\Tesseract-OCR\tesseract.exe"),
    ]

    for candidate in candidates:
        if candidate and os.path.exists(candidate):
            tesseract_dir = os.path.dirname(os.path.abspath(candidate))
            tessdata_dir = os.path.join(tesseract_dir, "tessdata")
            return os.path.abspath(candidate), tessdata_dir

    return None, None


def check_tesseract_installed() -> bool:
    """Verifica se o binário do Tesseract foi localizado (portátil ou instalado)."""
    cmd, _ = find_tesseract()
    return cmd is not None


def get_tesseract_path() -> Optional[str]:
    """Retorna o caminho do executável do Tesseract ou None."""
    cmd, _ = find_tesseract()
    return cmd


def apply_to_environment() -> Tuple[Optional[str], Optional[str]]:
    """Configura pytesseract e TESSDATA_PREFIX automaticamente para o ambiente atual."""
    tesseract_cmd, tessdata_dir = find_tesseract()

    if tesseract_cmd:
        try:
            import pytesseract
            pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
        except Exception:
            pass

    if tessdata_dir and os.path.isdir(tessdata_dir):
        os.environ["TESSDATA_PREFIX"] = tessdata_dir

    return tesseract_cmd, os.environ.get("TESSDATA_PREFIX")
