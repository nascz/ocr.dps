"""
Adaptador de LLM e Registro de Métricas para RAG.
Fornece interface desacoplada para o roteador de LLM e sistema de métricas,
permitindo execução transparente antes ou depois da entrega do Agente A.
"""

from typing import Any, Dict, List, Optional, Tuple


def chamar_llm(
    messages: List[Dict[str, str]],
    *,
    doc_id: Optional[int] = None,
    max_tokens: int = 600
) -> Tuple[Optional[str], Any]:
    """
    Chama o LLM disponível utilizando o roteador seguro se existir,
    ou ai_deepseek como fallback de compatibilidade temporária.
    """
    try:
        from .llm_router import completar
        r = completar(
            messages=messages,
            sensivel=True,
            etapa="rag",
            doc_id=doc_id,
            max_tokens=max_tokens
        )
        return r.texto, r
    except ImportError:
        try:
            from .ai_deepseek import run_completion
            prompt = "\n\n".join(m["content"] for m in messages if m.get("role") != "system")
            system = next((m["content"] for m in messages if m.get("role") == "system"), None)
            texto = run_completion(prompt, system=system)
            return texto, None
        except Exception:
            return None, None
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
    """Obtém valor de configuração de forma resiliente."""
    try:
        from .config import get_config_value
        return get_config_value(chave, default)
    except (ImportError, AttributeError):
        pass

    try:
        import os
        from .config import load_config
        cfg = load_config()
        if chave in cfg and cfg[chave] is not None:
            return cfg[chave]
        env_val = os.getenv(chave.upper()) or os.getenv(chave)
        if env_val is not None:
            return env_val
    except Exception:
        pass

    return default


def obter_chave_api(servico: str) -> Optional[str]:
    """Obtém chave de API para o serviço indicado."""
    try:
        from .config import get_api_key
        return get_api_key(servico)
    except (ImportError, AttributeError):
        pass

    nome = f"{servico.lower()}_api_key"
    val = obter_config_valor(nome)
    if val and str(val).strip():
        return str(val).strip()
    return None
