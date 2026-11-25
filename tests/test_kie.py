"""Testes unitários para extração estruturada KIE (codigo/kie.py)."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import patch

import pytest

from codigo import db_metricas, kie
from codigo.llm_router import RespostaLLM

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def _ler_fixture(nome: str) -> str:
    return (FIXTURES_DIR / nome).read_text(encoding="utf-8")


def test_validadores_deterministicos():
    # CPFs sintéticos válidos presentes nos fixtures
    assert kie.validar_cpf("384.917.206-69") is True
    assert kie.validar_cpf("714.829.305-79") is True
    assert kie.validar_cpf("529.982.247-25") is True
    # CPFs inválidos
    assert kie.validar_cpf("111.111.111-11") is False
    assert kie.validar_cpf("123.456.789-00") is False
    assert kie.validar_cpf(None) is None

    # Datas
    assert kie.validar_data("15/03/2000") is True
    assert kie.validar_data("31/02/2024") is False
    assert kie.validar_data("2024-08-12") is True

    # Notas
    assert kie.validar_nota(8.5) is True
    assert kie.validar_nota("9,0") is True
    assert kie.validar_nota(11.5) is False
    assert kie.validar_nota(-1.0) is False


def test_extracao_kie_com_llm_falso_e_ancoragem(tmp_path):
    texto = _ler_fixture("historico_escolar.txt")
    db_file = str(tmp_path / "test_kie.db")

    payload_llm = {
        "tipo_documento": "Histórico Escolar",
        "aluno_nome": "João Carlos da Silva Neto",
        "cpf": "529.982.247-25",
        "data_nascimento": "15/03/2000",
        "instituicao": "UNEMAT - Campus Barra do Bugres",
        "curso": "Ciência da Computação",
        "periodo_letivo": "2024/1",
        "data_emissao": "20/06/2024",
        "disciplinas": [
            {"nome": "Cálculo I", "nota": 8.5, "carga_horaria": "60h", "frequencia": "100%"},
            {"nome": "Algoritmos e Programação", "nota": 9.0, "carga_horaria": "80h", "frequencia": "95%"},
        ],
    }

    resp_fake = RespostaLLM(
        texto=f"Aqui está o JSON:\n```json\n{json.dumps(payload_llm, ensure_ascii=False)}\n```",
        provedor="ollama",
        modelo="qwen-fake",
        latencia_ms=120.0,
        status="ok",
    )

    with patch("codigo.llm_router.completar", return_value=resp_fake) as mock_comp:
        res = kie.extrair_campos(texto, tipo="histórico escolar", doc_id=42, db_path=db_file)

    assert mock_comp.called
    assert mock_comp.call_args.kwargs["sensivel"] is True
    assert res.provedor == "ollama"
    assert res.campos["aluno_nome"]["ancorado"] is True
    assert res.campos["cpf"]["ancorado"] is True
    assert res.campos["cpf"]["valido"] is True
    assert res.score_confiabilidade >= 0.9
    assert res.precisa_revisao is False
    assert len(res.disciplinas) == 2
    assert res.disciplinas[0]["nota"]["valido"] is True

    # Verifica persistência na tabela extracoes_kie
    salvo = db_metricas.obter_extracao_kie(42, db_path=db_file)
    assert salvo is not None
    assert salvo["provedor"] == "ollama"
    assert salvo["precisa_revisao"] == 0


def test_kie_detecta_alucinacao_nao_ancorada(tmp_path):
    texto = _ler_fixture("declaracao_matricula.txt")
    db_file = str(tmp_path / "test_aluc.db")

    payload_alucinado = {
        "tipo_documento": "Declaração de Matrícula",
        "aluno_nome": "Fulano Inventado da Silva",  # não está no texto!
        "cpf": "714.829.305-79",
        "data_nascimento": "22/08/2002",
        "instituicao": "Instituto Federal",
        "curso": "Engenharia de Software",
        "periodo_letivo": "2024/2",
        "data_emissao": "12/08/2024",
        "disciplinas": [],
    }

    resp_fake = RespostaLLM(
        texto=json.dumps(payload_alucinado, ensure_ascii=False),
        provedor="ollama",
        modelo="qwen-fake",
        status="ok",
    )

    with patch("codigo.llm_router.completar", return_value=resp_fake):
        res = kie.extrair_campos(texto, doc_id=7, db_path=db_file)

    assert res.campos["aluno_nome"]["ancorado"] is False
    assert res.precisa_revisao is True


def test_kie_reparo_json_invalido(tmp_path):
    texto = _ler_fixture("boletim_notas.txt")
    db_file = str(tmp_path / "test_reparo.db")

    json_valido = json.dumps({
        "tipo_documento": "Boletim de Notas",
        "aluno_nome": "Lucas Gabriel Pereira",
        "cpf": "384.917.206-69",
        "data_nascimento": "10/11/2006",
        "instituicao": "Colégio Estadual Tiradentes",
        "curso": "Ensino Médio Integrado",
        "periodo_letivo": "2024/1",
        "data_emissao": "05/07/2024",
        "disciplinas": [],
    }, ensure_ascii=False)

    respostas = [
        RespostaLLM(texto="{json quebrado sem fechar", provedor="ollama", modelo="qwen", status="ok"),
        RespostaLLM(texto=json_valido, provedor="ollama", modelo="qwen", status="ok"),
    ]

    with patch("codigo.llm_router.completar", side_effect=respostas) as mock_comp:
        res = kie.extrair_campos(texto, doc_id=9, db_path=db_file)

    assert mock_comp.call_count == 2
    assert res.campos["aluno_nome"]["valor"] == "Lucas Gabriel Pereira"
    assert res.campos["cpf"]["valido"] is True


def test_kie_fallback_regex_sem_llm(tmp_path):
    texto = _ler_fixture("declaracao_matricula.txt")
    db_file = str(tmp_path / "test_regex.db")

    resp_falha = RespostaLLM(texto=None, provedor="nenhum", modelo="indisponivel", status="falha")

    with patch("codigo.llm_router.completar", return_value=resp_falha):
        res = kie.extrair_campos(texto, tipo="declaração de matrícula", doc_id=10, db_path=db_file)

    assert res.provedor == "regex"
    assert res.campos["cpf"]["valor"] == "714.829.305-79"
    assert res.campos["cpf"]["ancorado"] is True
    assert res.campos["cpf"]["valido"] is True
    assert res.campos["aluno_nome"]["valor"] == "Maria Eduarda Ribeiro dos Santos"
    assert res.campos["data_nascimento"]["valor"] == "22/08/2002"
    assert res.campos["data_emissao"]["valor"] == "12/08/2024"
