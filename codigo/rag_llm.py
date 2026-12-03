"""Adaptador unificado de LLM, métricas e configuração para o módulo RAG."""

from typing import Any, Dict, List, Optional, Tuple


def chamar_llm(
    messages: List[Dict[str, str]],
    *,
    doc_id: Optional[int] = None,
    max_tokens: int = 800,
    temperatura: float = 0.0,
) -> Tuple[Optional[str], Any]:
    """Chama o roteador local-first com proteção rigorosa de dados sensíveis."""
    try:
        from .llm_router import completar
        resp = completar(
            messages=messages,
            sensivel=True,
            etapa="rag",
            doc_id=doc_id,
            max_tokens=max_tokens,
            temperatura=temperatura,
        )
        return resp.texto, resp
    except Exception:
        return None, None


def registrar_seguro(*args: Any, **kwargs: Any) -> None:
    """Registra métrica de forma segura sem lançar exceções."""
    try:
        from .metricas import registrar
        registrar(*args, **kwargs)
    except Exception:
        pass


def obter_config_valor(chave: str, default: Any = None) -> Any:
    """Obtém valor de configuração via módulo central config."""
    try:
        from .config import get_config_value
        return get_config_value(chave, default)
    except Exception:
        return default


def obter_chave_api(servico: str) -> Optional[str]:
    """Obtém chave de API configurada para o serviço indicado."""
    try:
        from .config import get_api_key
        return get_api_key(servico)
    except Exception:
        return None
