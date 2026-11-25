"""
Testes unitários para o roteador de LLM (llm_router.py) com foco em privacidade e local-first.
"""

from unittest.mock import patch, MagicMock
import pytest

from codigo.llm_router import (
    completar,
    modo_privado,
    definir_modo_privado,
    RespostaLLM,
    ResultadoLLM,
    PROVEDORES_REGISTRY,
    status_provedores,
)


def test_modo_privado_bloqueia_chamadas_externas_completamente():
    """Garante que dados sensíveis NUNCA vão para provedores de nuvem quando modo privado está ativo."""
    definir_modo_privado(True)
    assert modo_privado() is True

    # Simular provedores locais offline
    with patch("codigo.llm_router._checar_ollama", return_value=False), \
         patch.object(PROVEDORES_REGISTRY["local_openai"], "disponivel", return_value=False), \
         patch("openai.OpenAI") as mock_openai:

        res = completar(
            messages=[{"role": "user", "content": "CPF 123.456.789-00 do aluno"}],
            sensivel=True
        )

        # Prova de zero chamada externa
        assert mock_openai.call_count == 0
        assert res.privado is True
        assert res.status == "bloqueado_privacidade"
        assert "MODO PRIVADO ATIVO" in res.texto


def test_roteador_retorna_objeto_resultado():
    definir_modo_privado(True)
    with patch("codigo.llm_router._checar_ollama", return_value=False), \
         patch.object(PROVEDORES_REGISTRY["local_openai"], "disponivel", return_value=False):
        res = completar([{"role": "user", "content": "teste"}], sensivel=True)
        assert isinstance(res, (ResultadoLLM, RespostaLLM))
        assert hasattr(res, "texto")
        assert hasattr(res, "latencia_ms")
        assert hasattr(res, "provedor")
        assert hasattr(res, "fallback_de")
        assert hasattr(res, "motivo_fallback")


def test_ordem_local_first():
    """Verifica se motor local (local_openai ou ollama) tem prioridade antes de qualquer nuvem."""
    definir_modo_privado(False)

    with patch.object(PROVEDORES_REGISTRY["local_openai"], "disponivel", return_value=True), \
         patch.object(PROVEDORES_REGISTRY["local_openai"], "chat", return_value=("resposta local", 10, 5, "local-vulkan")) as mock_local, \
         patch.object(PROVEDORES_REGISTRY["groq"], "chat") as mock_groq:

        res = completar(prompt="Qual é a capital da França?", sensivel=False)

        assert res.status == "ok"
        assert res.provedor == "local_openai"
        assert res.texto == "resposta local"
        assert mock_local.call_count == 1
        assert mock_groq.call_count == 0


def test_fallback_registra_motivo():
    """Verifica que quando o primeiro provedor falha, o segundo é chamado e fallback_de é preenchido."""
    definir_modo_privado(False)

    with patch.object(PROVEDORES_REGISTRY["local_openai"], "disponivel", return_value=True), \
         patch.object(PROVEDORES_REGISTRY["local_openai"], "chat", side_effect=RuntimeError("conexao recusada")), \
         patch.object(PROVEDORES_REGISTRY["ollama"], "disponivel", return_value=True), \
         patch.object(PROVEDORES_REGISTRY["ollama"], "chat", return_value=("resposta ollama", 12, 6, "llama3.2")) as mock_ollama:

        res = completar(prompt="Olá mundo", sensivel=False)

        assert res.status == "ok"
        assert res.provedor == "ollama"
        assert "local_openai" in res.fallback_de
        assert "local_openai falhou" in res.motivo_fallback
        assert mock_ollama.call_count == 1


def test_modo_privado_com_monkeypatch_rede(monkeypatch):
    """Com httpx e urllib bloqueados, modo privado nunca tenta chamar nuvem."""
    definir_modo_privado(True)

    def fake_request(*args, **kwargs):
        raise AssertionError("Chamada externa de rede indevida em modo privado!")

    # Forçar erro em qualquer biblioteca HTTP se tentar acessar nuvem
    monkeypatch.setattr("httpx.Client.send", fake_request, raising=False)
    monkeypatch.setattr("urllib.request.urlopen", fake_request, raising=False)

    with patch("codigo.llm_router._checar_ollama", return_value=False), \
         patch.object(PROVEDORES_REGISTRY["local_openai"], "disponivel", return_value=False):

        res = completar(prompt="Documento escolar sensível", sensivel=True)
        assert res.status == "bloqueado_privacidade"
        assert res.privado is True


def test_sensivel_nunca_vai_a_nuvem_por_padrao():
    """sensivel=True nunca deve tentar provedor externo, mesmo com modo_privado=False."""
    definir_modo_privado(False)

    with patch("codigo.llm_router._checar_ollama", return_value=False), \
         patch.object(PROVEDORES_REGISTRY["local_openai"], "disponivel", return_value=False), \
         patch.object(PROVEDORES_REGISTRY["groq"], "disponivel", return_value=True), \
         patch.object(PROVEDORES_REGISTRY["groq"], "chat") as mock_groq:

        res = completar(prompt="Histórico escolar notas do aluno", sensivel=True)

        # Provedor em nuvem Groq não pode ser chamado para dado sensível
        assert mock_groq.call_count == 0
        assert res.status == "bloqueado_privacidade"


def test_status_provedores():
    status = status_provedores()
    assert isinstance(status, list)
    assert len(status) >= 3
    nomes = [p["nome"] for p in status]
    assert "ollama" in nomes
    assert "groq" in nomes
