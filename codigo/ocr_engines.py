"""Módulo de interface unificada para motores de OCR.

Define a arquitetura abstrata MotorOCR e provê suporte para:
- Tesseract (padrão local de baixo recurso)
- EasyOCR (visão neural profunda, importação preguiçosa)
- PaddleOCR (suporte a PaddleOCR 2.x e 3.x, importação preguiçosa)

Dependências opcionais devem ser declaradas em requirements-ocr-extra.txt.
"""
from __future__ import annotations

import base64
import io
import logging
import os
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)


@dataclass
class ResultadoMotor:
    """Resultado bruto retornado por um motor de OCR."""
    texto: str
    confianca: float  # 0.0 a 100.0
    tempo_ms: float
    tempo_carga_ms: float
    palavras: List[Dict[str, Any]] = field(default_factory=list)  # [{"texto": ..., "conf": ..., "bbox": ...}]


class MotorOCR(ABC):
    """Interface abstrata base para qualquer motor de OCR."""
    nome: str

    @abstractmethod
    def disponivel(self) -> bool:
        """Indica se as dependências do motor estão instaladas e operacionais."""
        ...

    @abstractmethod
    def reconhecer(self, img: Image.Image) -> ResultadoMotor:
        """Executa o reconhecimento de texto na imagem PIL fornecida."""
        ...


class MotorTesseract(MotorOCR):
    """Motor de OCR baseado no Tesseract."""
    nome = "tesseract"

    def __init__(self, config: str = "--oem 3 --psm 3 -l por+eng", timeout: int = 20) -> None:
        self.config = config
        self.timeout = int(timeout)

    def disponivel(self) -> bool:
        try:
            import pytesseract
            from .tesseract_config import apply_to_environment
            apply_to_environment()
            _ = pytesseract.get_tesseract_version()
            return True
        except Exception as e:
            logger.debug("Tesseract indisponível: %s", e)
            return False

    def reconhecer(self, img: Image.Image) -> ResultadoMotor:
        import pytesseract
        from .tesseract_config import apply_to_environment
        apply_to_environment()

        t0 = time.perf_counter()
        d = pytesseract.image_to_data(
            img, config=self.config, output_type=pytesseract.Output.DICT, timeout=self.timeout
        )

        palavras: List[Dict[str, Any]] = []
        confs: List[float] = []
        linhas_map: Dict[Tuple[int, int, int], List[str]] = {}

        n_items = len(d.get("text", []))
        for i in range(n_items):
            txt = str(d["text"][i]).strip()
            conf_val = float(d["conf"][i])
            if txt and conf_val >= 0:
                confs.append(conf_val)
                palavras.append({
                    "texto": txt,
                    "conf": conf_val,
                    "bbox": [
                        int(d["left"][i]),
                        int(d["top"][i]),
                        int(d["width"][i]),
                        int(d["height"][i]),
                    ],
                })
                b = int(d["block_num"][i])
                p = int(d["par_num"][i])
                l = int(d["line_num"][i])
                linhas_map.setdefault((b, p, l), []).append(txt)

        cur_b, cur_p = None, None
        linhas_finais: List[str] = []
        for (b, p, _), w_list in linhas_map.items():
            if cur_b is not None and b != cur_b:
                linhas_finais.append("")
            elif cur_p is not None and p != cur_p:
                linhas_finais.append("")
            linhas_finais.append(" ".join(w_list))
            cur_b, cur_p = b, p

        texto_reconstruido = "\n".join(linhas_finais).strip()
        conf_media = (sum(confs) / len(confs)) if confs else 0.0
        tempo_ms = round((time.perf_counter() - t0) * 1000, 1)

        return ResultadoMotor(
            texto=texto_reconstruido,
            confianca=round(conf_media, 2),
            tempo_ms=tempo_ms,
            tempo_carga_ms=0.0,
            palavras=palavras,
        )


class MotorEasyOCR(MotorOCR):
    """Motor de OCR baseado em PyTorch / EasyOCR (visão neural)."""
    nome = "easyocr"
    _reader: Any = None
    _tempo_carga_ms: float = 0.0

    def disponivel(self) -> bool:
        try:
            import easyocr  # noqa: F401
            return True
        except (ImportError, Exception):
            return False

    def _obter_reader(self) -> Any:
        if self._reader is None:
            t0 = time.perf_counter()
            import easyocr
            # Instância única reutilizada com CPU (gpu=False para segurança)
            self._reader = easyocr.Reader(["pt", "en"], gpu=False)
            self._tempo_carga_ms = round((time.perf_counter() - t0) * 1000, 1)
        return self._reader

    def reconhecer(self, img: Image.Image) -> ResultadoMotor:
        if not self.disponivel():
            raise RuntimeError("EasyOCR não está instalado no ambiente.")

        tempo_carga = 0.0
        if self._reader is None:
            reader = self._obter_reader()
            tempo_carga = self._tempo_carga_ms
        else:
            reader = self._reader

        t0 = time.perf_counter()
        img_np = np.array(img.convert("RGB"))
        deteccoes = reader.readtext(img_np)

        palavras: List[Dict[str, Any]] = []
        linhas_texto: List[str] = []
        confs: List[float] = []

        for item in deteccoes:
            # item formato: (bbox, texto, confiança 0-1)
            bbox, texto, conf = item
            conf_100 = float(conf) * 100.0
            texto_limpo = str(texto).strip()
            if texto_limpo:
                confs.append(conf_100)
                linhas_texto.append(texto_limpo)
                palavras.append({
                    "texto": texto_limpo,
                    "conf": round(conf_100, 2),
                    "bbox": bbox,
                })

        conf_media = (sum(confs) / len(confs)) if confs else 0.0
        tempo_ms = round((time.perf_counter() - t0) * 1000, 1)

        return ResultadoMotor(
            texto="\n".join(linhas_texto),
            confianca=round(conf_media, 2),
            tempo_ms=tempo_ms,
            tempo_carga_ms=tempo_carga,
            palavras=palavras,
        )


class MotorPaddleOCR(MotorOCR):
    """Motor de OCR baseado em PaddlePaddle / PaddleOCR.

    Nota de compatibilidade de API:
    - PaddleOCR 2.x: PaddleOCR(use_angle_cls=True, lang='pt'), ocr.ocr(img, cls=True)
      retorna [[ [bbox, (texto, conf)], ... ]]
    - PaddleOCR 3.x: suporte a novos schemas e modelos PP-OCRv4 / PP-Structure.
      O método ocr.ocr(img) preserva o formato de lista de detecções.
    """
    nome = "paddleocr"
    _ocr: Any = None
    _tempo_carga_ms: float = 0.0

    def disponivel(self) -> bool:
        try:
            import paddleocr  # noqa: F401
            return True
        except (ImportError, Exception):
            return False

    def _obter_ocr(self) -> Any:
        if self._ocr is None:
            t0 = time.perf_counter()
            from paddleocr import PaddleOCR
            try:
                self._ocr = PaddleOCR(use_angle_cls=True, lang="pt", show_log=False)
            except Exception:
                # Fallback para inglês caso modelos em pt não estejam baixados
                self._ocr = PaddleOCR(use_angle_cls=True, lang="en", show_log=False)
            self._tempo_carga_ms = round((time.perf_counter() - t0) * 1000, 1)
        return self._ocr

    def reconhecer(self, img: Image.Image) -> ResultadoMotor:
        if not self.disponivel():
            raise RuntimeError("PaddleOCR não está instalado no ambiente.")

        tempo_carga = 0.0
        if self._ocr is None:
            ocr = self._obter_ocr()
            tempo_carga = self._tempo_carga_ms
        else:
            ocr = self._ocr

        t0 = time.perf_counter()
        img_np = np.array(img.convert("RGB"))
        try:
            resultado = ocr.ocr(img_np, cls=True)
        except TypeError:
            # Compatibilidade com variações de argumentos entre versões
            resultado = ocr.ocr(img_np)

        palavras: List[Dict[str, Any]] = []
        linhas_texto: List[str] = []
        confs: List[float] = []

        if resultado and len(resultado) > 0 and resultado[0] is not None:
            linhas = resultado[0] if isinstance(resultado[0], list) else resultado
            for linha in linhas:
                try:
                    bbox = linha[0]
                    conteudo = linha[1]
                    texto, conf = conteudo[0], conteudo[1]
                    conf_100 = float(conf) * 100.0 if float(conf) <= 1.0 else float(conf)
                    texto_limpo = str(texto).strip()
                    if texto_limpo:
                        confs.append(conf_100)
                        linhas_texto.append(texto_limpo)
                        palavras.append({
                            "texto": texto_limpo,
                            "conf": round(conf_100, 2),
                            "bbox": bbox,
                        })
                except Exception:
                    continue

        conf_media = (sum(confs) / len(confs)) if confs else 0.0
        tempo_ms = round((time.perf_counter() - t0) * 1000, 1)

        return ResultadoMotor(
            texto="\n".join(linhas_texto),
            confianca=round(conf_media, 2),
            tempo_ms=tempo_ms,
            tempo_carga_ms=tempo_carga,
            palavras=palavras,
        )


class MotorOllamaVision(MotorOCR):
    """Motor de OCR multimodal local via Ollama (/api/chat com imagens)."""

    nome = "ollama_vision"
    MODELOS_VISAO = (
        "qwen3.5",
        "qwen3-vl",
        "qwen3vl",
        "qwen2.5vl",
        "qwen2-vl",
        "llama3.2-vision",
        "llava",
        "minicpm-v",
        "moondream",
        "gemma3",
        "bakllava",
    )

    def _obter_host(self) -> str:
        host = None
        try:
            from .config import get_config_value
            host = get_config_value("ollama_host")
        except Exception:
            host = None
        if not host:
            host = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")
        return str(host).strip().rstrip("/")

    def _detectar_modelo_visao(self) -> Optional[str]:
        modelo_cfg: Optional[str] = None
        try:
            from .config import get_config_value
            modelo_cfg = get_config_value("ollama_vision_model")
        except Exception:
            modelo_cfg = None
        if not modelo_cfg:
            modelo_cfg = os.getenv("OLLAMA_VISION_MODEL")

        host = self._obter_host()
        try:
            import httpx
            resp = httpx.get(f"{host}/api/tags", timeout=2.0)
            if resp.status_code != 200:
                return None
            dados = resp.json() if hasattr(resp, "json") else {}
            modelos = [str(m.get("name") or "") for m in dados.get("models", []) if isinstance(m, dict)]
        except Exception as e:
            logger.debug("Ollama Vision indisponível ao consultar /api/tags: %s", e)
            return None

        if modelo_cfg and str(modelo_cfg).strip():
            alvo = str(modelo_cfg).strip()
            return alvo

        for nome_modelo in modelos:
            low = nome_modelo.lower()
            if any(low.startswith(pref) for pref in self.MODELOS_VISAO):
                return nome_modelo
        return None

    def disponivel(self) -> bool:
        return bool(self._detectar_modelo_visao())

    def reconhecer(self, img: Image.Image) -> ResultadoMotor:
        modelo = self._detectar_modelo_visao()
        if not modelo:
            raise RuntimeError(
                "Nenhum modelo de visao instalado no Ollama. Rode: ollama pull qwen2.5vl:3b"
            )

        t0 = time.perf_counter()
        img_rgb = img.convert("RGB")
        w, h = img_rgb.size
        lado_max = max(w, h, 1)
        if lado_max > 1600:
            escala = 1600.0 / float(lado_max)
            img_rgb = img_rgb.resize(
                (max(1, int(w * escala)), max(1, int(h * escala))),
                Image.Resampling.LANCZOS,
            )

        buf = io.BytesIO()
        img_rgb.save(buf, format="JPEG", quality=90)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")

        payload: Dict[str, Any] = {
            "model": modelo,
            "stream": False,
            "keep_alive": "10m",
            "options": {"temperature": 0.0, "num_predict": 1800},
            "messages": [
                {
                    "role": "user",
                    "content": (
                        "Transcreva FIELMENTE todo o texto visivel nesta imagem de documento em portugues, "
                        "mantendo a ordem das linhas, numeros, CPFs, datas e nomes exatamente como aparecem. "
                        "Nao invente, nao resuma e nao adicione comentarios extras. "
                        "Retorne apenas o texto transcrito."
                    ),
                    "images": [b64],
                }
            ],
        }
        if "qwen3" in modelo.lower():
            payload["think"] = False

        import httpx
        host = self._obter_host()
        resp = httpx.post(f"{host}/api/chat", json=payload, timeout=90.0)
        resp.raise_for_status()
        data = resp.json() if hasattr(resp, "json") else {}
        texto = str((data.get("message") or {}).get("content") or "").strip()

        confianca = 92.0 if texto else 0.0
        tempo_ms = round((time.perf_counter() - t0) * 1000, 1)
        palavras = [
            {"texto": p, "conf": confianca, "bbox": [0, 0, 0, 0]}
            for p in texto.split()
        ]

        return ResultadoMotor(
            texto=texto,
            confianca=confianca,
            tempo_ms=tempo_ms,
            tempo_carga_ms=0.0,
            palavras=palavras,
        )


MOTORES: Dict[str, MotorOCR] = {
    "tesseract": MotorTesseract(),
    "ollama_vision": MotorOllamaVision(),
    "easyocr": MotorEasyOCR(),
    "paddleocr": MotorPaddleOCR(),
}


def listar_disponiveis() -> List[str]:
    """Retorna lista com nomes dos motores de OCR disponíveis no ambiente atual."""
    return [nome for nome, motor in MOTORES.items() if motor.disponivel()]
