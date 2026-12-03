"""Sistema de embeddings densos locais via Ollama (nomic-embed-text, 768d nativo)."""
from __future__ import annotations

import dataclasses
import logging
import os
from typing import Any, Dict, List, Optional

import numpy as np

logger = logging.getLogger(__name__)


@dataclasses.dataclass
class EmbeddingResult:
    """Resultado da vetorização em lote."""
    vetores: List[np.ndarray]
    modelo: str
    dim: int
    degradado: bool = False


def _obter_host_e_modelo() -> tuple[str, str]:
    """Resolve URL do Ollama e modelo de embedding configurado (padrão: nomic-embed-text)."""
    modelo_cfg = "nomic-embed-text"
    host_cfg = None
    try:
        from .config import get_config_value
        modelo_cfg = str(get_config_value("embed_model", "nomic-embed-text") or "nomic-embed-text").strip()
        host_cfg = get_config_value("ollama_host")
    except Exception:
        pass

    host = str(host_cfg or os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")).strip()
    host = host.rstrip("/")
    if host.endswith("/v1"):
        host = host[:-3].rstrip("/")
    return host, modelo_cfg


def _ollama_embed_batch(textos: List[str], modelo: Optional[str] = None) -> Optional[List[np.ndarray]]:
    """Gera embeddings em lote usando Ollama local (/api/embed) na dimensão nativa do modelo (768d)."""
    if not textos:
        return None
    host, modelo_padrao = _obter_host_e_modelo()
    modelo_alvo = modelo or modelo_padrao
    try:
        import httpx
        vetores: List[np.ndarray] = []
        batch_size = 64
        for i in range(0, len(textos), batch_size):
            lote = textos[i: i + batch_size]
            resp = httpx.post(
                f"{host}/api/embed",
                json={"model": modelo_alvo, "input": lote, "keep_alive": "10m"},
                timeout=30.0,
            )
            resp.raise_for_status()
            data = resp.json()
            embs = data.get("embeddings") or []
            if len(embs) != len(lote):
                return None
            for v in embs:
                vetores.append(np.array(v, dtype=np.float32))
        return vetores if vetores else None
    except Exception as e:
        logger.debug("Ollama embed indisponível (%s): %s", modelo_alvo, e)
        return None


def gerar_embedding(texto: str) -> Optional[np.ndarray]:
    """Gera embedding denso real (768d) via Ollama local para um texto único."""
    if not texto or not texto.strip():
        return None
    res = embed_textos([texto])
    if res and res.vetores:
        return res.vetores[0]
    return None


def similaridade_cosseno(v1: np.ndarray, v2: np.ndarray) -> float:
    """Calcula similaridade de cosseno entre dois vetores (-1 a 1)."""
    if len(v1) == 0 or len(v2) == 0 or len(v1) != len(v2):
        return 0.0

    norm1 = float(np.linalg.norm(v1))
    norm2 = float(np.linalg.norm(v2))
    if norm1 == 0.0 or norm2 == 0.0:
        return 0.0

    return float(np.dot(v1, v2) / (norm1 * norm2))


def embed_textos(textos: List[str]) -> Optional[EmbeddingResult]:
    """Gera embeddings em lote exclusivamente via Ollama local (nomic-embed-text, 768d).

    Retorna None se o Ollama estiver offline, evitando gravar vetores artificiais
    ou incompatíveis no índice vetorial (a busca segue operando via camada lexical).
    """
    if not textos or all(not str(t).strip() for t in textos):
        return None

    _, modelo_cfg = _obter_host_e_modelo()
    vetores_ollama = _ollama_embed_batch(textos, modelo=modelo_cfg)
    if vetores_ollama and len(vetores_ollama) == len(textos):
        dim = len(vetores_ollama[0])
        return EmbeddingResult(
            vetores=vetores_ollama,
            modelo=modelo_cfg,
            dim=dim,
            degradado=False,
        )

    return None


def obter_status_embedding() -> Dict[str, Any]:
    """Retorna status real do serviço local de embeddings no Ollama."""
    host, modelo = _obter_host_e_modelo()
    ollama_ativo = False
    modelo_instalado = False

    try:
        import httpx
        resp = httpx.get(f"{host}/api/tags", timeout=2.0)
        if resp.status_code == 200:
            ollama_ativo = True
            modelos = [str(m.get("name") or "").lower() for m in resp.json().get("models", [])]
            base = modelo.lower().split(":")[0]
            modelo_instalado = any(m == modelo.lower() or m.startswith(f"{base}:") or m == base for m in modelos)
    except Exception:
        pass

    return {
        "disponivel": ollama_ativo and modelo_instalado,
        "modelo": modelo,
        "ollama_ativo": ollama_ativo,
        "modelo_instalado": modelo_instalado,
        "fallback": "busca_lexical" if not (ollama_ativo and modelo_instalado) else None,
    }
