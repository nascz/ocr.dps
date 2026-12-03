"""Fixtures globais de isolamento para impedir que testes poluam o banco e config reais."""
from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _isolar_ambiente_usuario(tmp_path, monkeypatch):
    """Redireciona métricas e config.json para diretório temporário durante todos os testes."""
    metricas_db = str(tmp_path / "test_metricas_isolado.db")
    appdata_cfg = str(tmp_path / "appdata_config.json")
    proj_cfg = str(tmp_path / "proj_config.json")

    monkeypatch.setattr("codigo.db_metricas.get_db_path", lambda: metricas_db)
    monkeypatch.setattr("codigo.config._appdata_config_path", lambda: appdata_cfg)
    monkeypatch.setattr("codigo.config._project_config_path", lambda: proj_cfg)

    try:
        from codigo import llm_router
        llm_router._STATUS_CACHE.clear()
        llm_router._AUTH_BLOQUEADOS.clear()
    except Exception:
        pass

    yield

    try:
        from codigo import llm_router
        llm_router._STATUS_CACHE.clear()
        llm_router._AUTH_BLOQUEADOS.clear()
    except Exception:
        pass
