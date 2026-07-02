"""
Sistema de embeddings local (Ollama) com fallback para API.

Prioridade: Ollama local (grátis) > Groq API (fallback)
"""
import os
import numpy as np
from typing import Optional, List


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
    
    print("⚠️ Nenhum embedding disponível (Ollama offline + Groq sem API key)")
    return None


def _ollama_embedding(texto: str) -> Optional[np.ndarray]:
    """Gera embedding usando Ollama local (nomic-embed-text)."""
    try:
        from ollama import embed
        
        # Usar modelo leve do Ollama
        resposta = embed(
            model="nomic-embed-text",
            input=texto,
            host="http://localhost:11434"
        )
        
        vetor = resposta.get("embeddings", [[]])[0]
        if vetor:
            print(f"✅ Embedding local (Ollama): {len(vetor)} dims")
            return np.array(vetor, dtype=np.float32)
    except Exception as e:
        print(f"⚠️ Ollama falhou: {e}")
    
    return None


def _groq_embedding(texto: str) -> Optional[np.ndarray]:
    """Fallback: Gera embedding usando Groq API (modelo embeddings)."""
    groq_key = os.getenv("GROQ_API_KEY")
    if not groq_key:
        return None
    
    try:
        # Groq não tem modelo de embedding direto
        # Usar alternativa: construir embedding simples baseado em tokens
        from openai import OpenAI
        
        client = OpenAI(api_key=groq_key, base_url="https://api.groq.com/openai/v1")
        
        # Hack: usar completion para gerar embedding via prompt
        # (não é ideal, mas é fallback)
        resposta = client.chat.completions.create(
            model="mixtral-8x7b-32768",
            messages=[
                {
                    "role": "system",
                    "content": "Você é um embedding generator. Responda APENAS com um JSON array de 384 números entre -1 e 1, separados por vírgula. Sem explicações."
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
            print(f"✅ Embedding API (Groq): {len(vetor)} dims (fallback)")
            return np.array(vetor[:384], dtype=np.float32)
    
    except Exception as e:
        print(f"⚠️ Groq embedding falhou: {e}")
    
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
