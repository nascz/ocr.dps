"""
Camada de integração e compatibilidade para modelos LLM.
Delega chamadas para o roteador unificado local-first (llm_router.py).
Preserva todas as funções públicas legadas.
"""

from __future__ import annotations

import logging
import os
import time
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Cache de checagem para compatibilidade
_PROVIDER_CACHE: Dict[str, Any] = {
    "provedor": None,
    "modelo": None,
    "tipo": None,
    "externo": False,
    "timestamp": 0.0
}
CACHE_TTL = 30.0


def get_ollama_status() -> bool:
    """Verifica se Ollama local está online (com cache de 30s)."""
    try:
        from .llm_router import _checar_ollama
        ollama_url = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")
        return _checar_ollama(ollama_url)
    except Exception:
        return False


def get_active_provider_info() -> Dict[str, Any]:
    """Retorna informações sobre o primeiro provedor ativo na cadeia."""
    now = time.time()
    if _PROVIDER_CACHE["provedor"] and (now - _PROVIDER_CACHE["timestamp"] < CACHE_TTL):
        return _PROVIDER_CACHE

    try:
        from .llm_router import status_provedores
        status_lista = status_provedores()
        for p in status_lista:
            if p.get("disponivel"):
                info = {
                    "provedor": p["nome"],
                    "modelo": "ativo",
                    "tipo": p["tipo"],
                    "externo": p["externo"],
                    "timestamp": now
                }
                _PROVIDER_CACHE.update(info)
                return info
    except Exception as e:
        logger.debug("Erro ao consultar status_provedores: %s", e)

    info = {
        "provedor": "Nenhum",
        "modelo": "-",
        "tipo": "indisponivel",
        "externo": False,
        "timestamp": now
    }
    _PROVIDER_CACHE.update(info)
    return info


def _build_client():
    """Retorna cliente OpenAI-compatible conectado ao provedor ativo sem chamadas espúrias."""
    try:
        from openai import OpenAI
        import httpx
    except ImportError:
        return None

    try:
        from .config import load_config, get_api_key
        cfg = load_config() or {}
    except Exception:
        cfg = {}

    ollama_url = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434/v1")
    if get_ollama_status():
        try:
            http_client = httpx.Client(base_url=ollama_url, timeout=30.0)
            return OpenAI(api_key="ollama", base_url=ollama_url, http_client=http_client)
        except Exception:
            pass

    groq_key = os.getenv("GROQ_API_KEY") or cfg.get("groq_api_key")
    if groq_key and str(groq_key).strip():
        try:
            return OpenAI(api_key=str(groq_key).strip(), base_url="https://api.groq.com/openai/v1")
        except Exception:
            pass

    deepseek_key = os.getenv("DEEPSEEK_API_KEY") or cfg.get("deepseek_api_key")
    if deepseek_key and str(deepseek_key).strip():
        try:
            base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
            http_client = httpx.Client(base_url=base_url, timeout=30.0)
            return OpenAI(api_key=str(deepseek_key).strip(), base_url=base_url, http_client=http_client)
        except Exception:
            pass

    openai_key = os.getenv("OPENAI_API_KEY") or cfg.get("openai_api_key")
    if openai_key and str(openai_key).strip():
        try:
            return OpenAI(api_key=str(openai_key).strip())
        except Exception:
            pass

    return None


def run_completion(
    prompt: str,
    system: Optional[str] = None,
    model: Optional[str] = None
) -> Optional[str]:
    """Executa completion delegando ao llm_router unificado."""
    if not prompt or not prompt.strip():
        return ""

    try:
        from .llm_router import completar
        res = completar(
            prompt=prompt,
            system=system,
            sensivel=False,
            etapa="completion_geral"
        )
        if res and res.status == "ok":
            return res.texto
        return res.texto if res else None
    except Exception as e:
        logger.warning("Erro em run_completion via roteador: %s", e)
        return None


def translate_with_deepseek(text: str, target_lang: str = "en") -> Optional[str]:
    """Tradução com modelo LLM via roteador."""
    if not text or not text.strip():
        return ""

    prompt = (
        "Traduza o texto a seguir para o idioma alvo. Mantenha formatação simples.\n"
        f"Idioma alvo: {target_lang}\n\n{text}"
    )
    return run_completion(prompt, system="You translate text accurately and concisely.")


def translate_text(text: str, target_lang: str = "en") -> Optional[str]:
    """Alias padronizado para translate_with_deepseek."""
    return translate_with_deepseek(text, target_lang=target_lang)


def run_completion_com_historico(
    prompt: str = "",
    sessao_id: Optional[str] = None,
    sistema: Optional[str] = None,
    model: Optional[str] = None,
    max_tokens_resposta: int = 600
) -> Optional[str]:
    """
    Executa completion com histórico recuperado da memória.
    Corrige duplicação: se a última mensagem do histórico já for user com mesmo prompt, não adiciona novamente.
    """
    messages: List[Dict[str, str]] = []

    if sessao_id:
        try:
            from .memory import ConversaAI
            conversa = ConversaAI(sessao_id)
            historico = conversa.obter_historico(ultimas_n=10)
            messages.extend(historico)
        except Exception:
            conversa = None
    else:
        conversa = None

    # Correção do bug de duplicação
    prompt_limpo = (prompt or "").strip()
    if prompt_limpo:
        ja_existe_no_fim = (
            bool(messages)
            and messages[-1].get("role") == "user"
            and messages[-1].get("content", "").strip() == prompt_limpo
        )
        if not ja_existe_no_fim:
            messages.append({"role": "user", "content": prompt_limpo})
            if conversa:
                try:
                    conversa.adicionar_mensagem(prompt_limpo, role="user")
                except Exception:
                    pass
    elif not messages:
        return None

    try:
        from .llm_router import completar
        res = completar(
            messages=messages,
            system=sistema,
            sensivel=True,
            etapa="chat_historico",
            max_tokens=max_tokens_resposta
        )
        if res and res.texto:
            if conversa and res.status == "ok":
                try:
                    conversa.adicionar_mensagem(res.texto, role="assistant")
                except Exception:
                    pass
            return res.texto
        return None
    except Exception as e:
        logger.warning("Erro em run_completion_com_historico: %s", e)
        return None


def run_completion_com_contexto(
    prompt: str = "",
    sessao_id: str = "default",
    sistema: Optional[str] = None,
    db_path: Optional[str] = None,
    max_tokens_resposta: int = 600
) -> Optional[str]:
    """
    Completion com contexto documental via RAG ou busca semântica.
    Garante sensivel=True para proteger dados de alunos.
    """
    if not prompt or not prompt.strip():
        return None

    # 1. Tentar via pipeline RAG estruturado
    try:
        from .rag import responder
        res = responder(pergunta=prompt, db_path=db_path)
        if res and res.texto:
            try:
                from .memory import ConversaAI
                conversa = ConversaAI(sessao_id)
                conversa.adicionar_mensagem(res.texto, role="assistant")
            except Exception:
                pass
            return res.texto
    except Exception as e:
        logger.debug("RAG responder fallback: %s", e)

    # 2. Fallback via histórico contextual
    return run_completion_com_historico(
        prompt=prompt,
        sessao_id=sessao_id,
        sistema=sistema or "Você é um assistente útil e analítico para documentos acadêmicos.",
        max_tokens_resposta=max_tokens_resposta
    )
