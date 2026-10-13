"""Módulo de registro e consulta de métricas de execução para OCR, LLM e KIE.

Contrato de interface público:
- registrar(...) : nunca levanta exceção. Se falhar, loga em DEBUG e prossegue.
- resumo_por_provedor() : métricas agregadas por provedor.
- exportar_csv(caminho) : exportação das execuções em CSV.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Dict, Optional

logger = logging.getLogger(__name__)


def registrar(
    etapa: str,
    provedor: str,
    *,
    modelo: str = "",
    doc_id: Optional[int] = None,
    latencia_ms: float = 0.0,
    tokens_in: int = 0,
    tokens_out: int = 0,
    status: str = "ok",
    motivo_fallback: str = "",
    externo: bool = False,
    extra: Optional[Dict[str, Any]] = None,
) -> None:
    """Registra uma execução de OCR, LLM ou outra etapa no banco de métricas.

    Garantia de contrato: nunca levanta exceção. Se falhar ao gravar, loga em DEBUG e segue.
    """
    try:
        from . import db_metricas
        from .config import get_config_value

        try:
            modo_privado_val = int(bool(get_config_value("modo_privado", False)))
        except Exception:
            modo_privado_val = 0

        extra_json = json.dumps(extra, ensure_ascii=False) if extra is not None else None

        db_metricas.inserir_execucao(
            etapa=etapa,
            provedor=provedor,
            modelo=modelo,
            doc_id=doc_id,
            externo=externo,
            latencia_ms=latencia_ms,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            status=status,
            motivo_fallback=motivo_fallback,
            modo_privado=modo_privado_val,
            extra_json=extra_json,
        )
    except Exception as e:
        logger.debug("Falha ao registrar métrica no banco (ignorado silenciosamente): %s", e)


def resumo_por_provedor() -> Dict[str, Dict[str, Any]]:
    """Retorna resumo estatístico por provedor (latência, falhas, tokens)."""
    try:
        from . import db_metricas

        return db_metricas.resumo_por_provedor()
    except Exception as e:
        logger.debug("Falha ao obter resumo de provedores: %s", e)
        return {}


def exportar_csv(caminho: str) -> str:
    """Exporta o histórico de execuções para o caminho CSV especificado."""
    try:
        from . import db_metricas

        return db_metricas.exportar_csv(caminho)
    except Exception as e:
        logger.debug("Falha ao exportar CSV de métricas: %s", e)
        return caminho
