"""
Sistema de embeddings local (Ollama) com fallback para API.

Prioridade: Ollama local (grátis) > Groq API (fallback)
"""
import os
import numpy as np
from typing import Optional, List, Dict, Any


def gerar_embedding(texto: str) -> Optional[np.ndarray]:
    """
    Gera embedding para um texto.

    Tenta Ollama local primeiro, depois Groq API como fallback.

    Args:
        texto: Texto para gerar embedding

    Returns:
        Array numpy com embedding (384 dims) ou None se falhar
    """
    if not texto or not texto.strip():
        return None

    # 1. Tentar Ollama local
    embedding = _ollama_embedding(texto)
    if embedding is not None:
        return embedding

    # 2. Fallback: Groq API
    embedding = _groq_embedding(texto)
    if embedding is not None:
        return embedding

    print("Nenhum embedding disponível (Ollama offline + Groq sem API key)")
    return None


def _ollama_embed_batch(textos: List[str], modelo: str = "nomic-embed-text") -> Optional[List[np.ndarray]]:
    """Gera embeddings em lote usando Ollama local (/api/embed) em dimensão nativa (768d)."""
    if not textos:
        return None
    try:
        import httpx
        host = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/v1").rstrip("/")
        vetores: List[np.ndarray] = []
        batch_size = 64
        for i in range(0, len(textos), batch_size):
            lote = textos[i: i + batch_size]
            resp = httpx.post(
                f"{host}/api/embed",
                json={"model": modelo, "input": lote},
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
        print(f"Ollama falhou: {e}")
        return None


def _ollama_embedding(texto: str) -> Optional[np.ndarray]:
    """Gera embedding unitário usando Ollama local (nomic-embed-text) via HTTP."""
    res = _ollama_embed_batch([texto])
    if res and len(res) == 1:
        v = res[0]
        if len(v) != 384:
            v = v[:384] if len(v) >= 384 else np.pad(v, (0, 384 - len(v)))
        return v
    return None


def _groq_embedding(texto: str) -> Optional[np.ndarray]:
    """Fallback: Gera embedding usando Groq API (modelo embeddings)."""
    groq_key = os.getenv("GROQ_API_KEY")
    if not groq_key:
        return None

    try:
        # Groq nao tem modelo de embedding direto
        # Usar alternativa: construir embedding simples baseado em tokens
        from openai import OpenAI

        client = OpenAI(api_key=groq_key, base_url="https://api.groq.com/openai/v1")

        # Hack: usar completion para gerar embedding via prompt
        # (nao e ideal, mas e fallback)
        resposta = client.chat.completions.create(
            model="mixtral-8x7b-32768",
            messages=[
                {
                    "role": "system",
                    "content": "Voce e um embedding generator. Responda APENAS com um JSON array de 384 numeros entre -1 e 1, separados por virgula. Sem explicacoes."
                },
                {
                    "role": "user",
                    "content": f"Gere embedding para: {texto[:200]}"
                }
            ],
            max_tokens=1000
        )

        # Parse response (risky, not recommended for production)
        resposta_texto = resposta.choices[0].message.content
        vetor = eval(resposta_texto)  # Dangerous but fallback only

        if isinstance(vetor, list) and len(vetor) > 0:
            print(f"Embedding API (Groq): {len(vetor)} dims (fallback)")
            return np.array(vetor[:384], dtype=np.float32)

    except Exception as e:
        print(f"Groq embedding falhou: {e}")

    return None


def similaridade_cosseno(v1: np.ndarray, v2: np.ndarray) -> float:
    """Calcula similaridade cosseno entre dois vetores (-1 a 1)."""
    if len(v1) == 0 or len(v2) == 0:
        return 0.0

    dot = np.dot(v1, v2)
    norm1 = np.linalg.norm(v1)
    norm2 = np.linalg.norm(v2)

    if norm1 == 0 or norm2 == 0:
        return 0.0

    return dot / (norm1 * norm2)


# Resultados e utilitarios para multi-embedding

import dataclasses


@dataclasses.dataclass
class EmbeddingResult:
    """Resultado do embedding de multiplos textos."""
    vetores: List[np.ndarray]
    modelo: str
    dim: int
    degradado: bool = False


def _embedding_local(texto: str) -> Optional[np.ndarray]:
    """
    Gera embedding local deterministico usando hash.

    Na depende de Ollama, Groq ou quaisquer APIs externas.
    Util quando nenhum modelo de embedding esta disponivel.
    Os vetores nao sao semanticos mas permitem que o RAG funcione
    para busca basica e indexacao.
    """
    import hashlib

    # Hash deterministico do texto
    hash_obj = hashlib.sha256(texto.encode('utf-8')).digest()

    # Converter hash em vetor de 384 floats entre -1 e 1
    vetor = np.frombuffer(hash_obj, dtype=np.uint8).astype(np.float32)

    # Normalizar para aproximadamente [-1, 1]
    # First 128 bytes -> first 128 dims, remaining -> remaining dims
    vetor = vetor[:384] if len(vetor) >= 384 else np.pad(vetor, (0, max(0, 384 - len(vetor))))

    # Mapear para [-1, 1] range
    vetor = (vetor / 255.0 - 0.5) * 2.0

    # Se ainda nao tem 384 dims, preencha com zeros
    if len(vetor) < 384:
        vetor = np.pad(vetor, (0, 384 - len(vetor)))

    return vetor


def embed_textos(textos: List[str]) -> Optional[EmbeddingResult]:
    """
    Gera embeddings em lote para uma lista de textos.
    Prioriza Ollama local (nomic-embed-text em 768d reais) e usa fallback determinístico se offline.
    """
    if not textos or all(not t.strip() for t in textos):
        return None

    try:
        from .config import load_config
        cfg = load_config() or {}
        modelo_cfg = cfg.get("embed_model", "nomic-embed-text")
    except Exception:
        modelo_cfg = "nomic-embed-text"

    # 1. Tentar batch real no Ollama (rápido e sem truncar dimensão)
    vetores_ollama = _ollama_embed_batch(textos, modelo=modelo_cfg)
    if vetores_ollama and len(vetores_ollama) == len(textos):
        dim = len(vetores_ollama[0])
        return EmbeddingResult(
            vetores=vetores_ollama,
            modelo=modelo_cfg,
            dim=dim,
            degradado=False,
        )

    # 2. Fallback local determinístico (offline)
    vetores = []
    for texto in textos:
        emb_local = _embedding_local(texto)
        if emb_local is not None:
            vetores.append(emb_local)

    if not vetores:
        return None

    dim = len(vetores[0])
    return EmbeddingResult(
        vetores=vetores,
        modelo="nomic-embed-text-local",
        dim=dim,
        degradado=True,
    )


def obter_status_embedding() -> Dict[str, Any]:
    """Retorna status do sistema de embeddings (disponibilidade, modelo configurado)."""
    try:
        from .config import load_config
        cfg = load_config() or {}
        modelo = cfg.get("embed_model", "nomic-embed-text")

        # Verificar Ollama
        ollama_status = False
        try:
            from ollama import embed
            ollama_status = True
        except Exception:
            pass

        return {
            "disponivel": True,
            "modelo": modelo,
            "ollama_ativo": ollama_status,
            "fallback": "groq" if not ollama_status else None
        }
    except Exception as e:
        return {
            "disponivel": False,
            "erro": str(e),
            "modelo": None
        }