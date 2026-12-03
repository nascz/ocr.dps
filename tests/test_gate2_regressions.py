"""Testes de regressão e fronteira adicionados pelo Gate 2 (adversarial/concurrency/LGPD)."""
from __future__ import annotations

import concurrent.futures
import json
import sqlite3
from unittest.mock import patch

import numpy as np
import pytest

from codigo import aprendizado_incremental as ai
from codigo import llm_router, preprocessamento as pp


def test_perspectiva_casos_adversariais_45_graus_colineares_nan():
    bgr = np.full((800, 1000, 3), 240, dtype=np.uint8)

    # Trapézio extremo deve ser rejeitado sem esticar
    trap = np.array([[450, 100], [550, 100], [900, 700], [100, 700]], dtype="float32")
    ok, _ = pp._validar_quadrilatero(trap, img_shape=bgr.shape)
    assert ok is False
    assert np.array_equal(pp.corrigir_perspectiva(bgr, trap), bgr)

    # Pontos colineares e NaN/Inf devem ser rejeitados sem exceção
    for bad in (
        np.array([[100, 100], [200, 100], [300, 100], [400, 100]], dtype="float32"),
        np.array([[np.nan, 0], [500, 0], [500, 500], [0, 500]], dtype="float32"),
        np.array([[np.inf, 0], [500, 0], [500, 500], [0, -np.inf]], dtype="float32"),
    ):
        ok_b, _ = pp._validar_quadrilatero(bad, img_shape=bgr.shape)
        assert ok_b is False
        assert np.array_equal(pp.corrigir_perspectiva(bgr, bad), bgr)


def test_detectar_documento_imagem_estreita_nao_crasha():
    """Regressão: imagem muito estreita (1000x1) não pode causar cv2.error em cv2.resize."""
    estreita = np.full((1000, 1, 3), 255, dtype=np.uint8)
    assert pp.detectar_documento(estreita) is None


def test_llm_router_messages_com_content_none_nao_crasha(tmp_path, monkeypatch):
    """Regressão: mensagem com content=None não deve causar AttributeError em completar()."""
    monkeypatch.setattr("codigo.config._appdata_config_path", lambda: str(tmp_path / "app.json"))
    monkeypatch.setattr("codigo.config._project_config_path", lambda: str(tmp_path / "proj.json"))
    monkeypatch.setattr("codigo.metricas.registrar", lambda *a, **kw: None)

    from codigo.config import save_config
    save_config({"modo_privado": False, "cadeia_llm": ["local_openai"]})

    with patch.object(llm_router.PROVEDORES_REGISTRY["local_openai"], "disponivel", return_value=True), \
         patch.object(llm_router.PROVEDORES_REGISTRY["local_openai"], "chat", return_value=("ok", 1, 1, "mock")):
        res = llm_router.completar(messages=[{"role": "user", "content": None}])
        assert res.status == "ok"


def test_anonimizacao_lgpd_cpfs_com_espaco_e_quebra_linha():
    """Regressão LGPD: CPFs com ruído OCR (espaços/vírgulas) e após quebra de linha devem ser mascarados."""
    casos = [
        ("Numero 529 982 247 25 cadastrado", "529 982 247 25"),
        ("529.982.247 25", "529.982.247 25"),
        ("529,982,247 25", "529,982,247 25"),
        ("CPF:\n529 982 247 25", "529 982 247 25"),
        ("CPF:\n52998224725", "52998224725"),
        ("RG:\n9876543 SSP/MT", "9876543"),
    ]
    for entrada, segredo in casos:
        anon = ai.anonimizar_texto_para_aprendizado(entrada)
        assert segredo not in anon, f"PII vazou para entrada {entrada!r}: {anon!r}"


def test_registrar_correcao_kie_sanitiza_chaves_pii_variantes(tmp_path):
    """Regressão LGPD: chaves variantes ('nome', 'mae') em campos_corrigidos não podem vazar PII em campos_json."""
    db_file = str(tmp_path / "lgpd_variantes.db")
    texto = (
        "DOCUMENTO FICTICIO PARA TESTE\n"
        "Beneficiário Especial: Fulano Modelo Ficticio\n"
        "Genitora Extra: Dona Maria Ficticia\n"
        "CPF: 529.982.247-25\n"
    )
    ai.registrar_correcao_kie(
        doc_id=1,
        texto=texto,
        tipo="certidão de nascimento",
        campos_corrigidos={
            "aluno_nome": "Fulano Modelo Ficticio",
            "cpf": "529.982.247-25",
            "nome": "Fulano Modelo Ficticio",
            "mae": "Dona Maria Ficticia",
        },
        rotulos_observados={"aluno_nome": "Beneficiário Especial"},
        db_path=db_file,
    )
    conn = sqlite3.connect(db_file)
    row = conn.execute("SELECT texto_anonimizado, campos_json FROM aprendizado_exemplos").fetchone()
    conn.close()
    assert row is not None
    for segredo in ("Fulano Modelo Ficticio", "Dona Maria Ficticia", "529.982.247-25"):
        assert segredo not in row[0]
        assert segredo not in row[1]


def test_importar_contribuicoes_rejeita_peso_nan_e_inf(tmp_path):
    """Regressão: pesos NaN/Infinity devem ser rejeitados na importação, não convertidos para 2.0."""
    db_imp = str(tmp_path / "imp_nan.db")
    arq = tmp_path / "poison_nan.json"
    arq.write_text(
        '{"versao_schema": 1, "exemplos": ['
        '{"classe_corrigida": "boletim", "texto_anonimizado": "Boletim escolar valido", "peso": NaN},'
        '{"classe_corrigida": "boletim", "texto_anonimizado": "Boletim escolar valido", "peso": Infinity}'
        '], "termos": ['
        '{"classe": "boletim", "termo": "aproveitamento", "peso": NaN, "ocorrencias": 1},'
        '{"classe": "boletim", "termo": "frequencia", "peso": -Infinity, "ocorrencias": 1}'
        ']}',
        encoding="utf-8",
    )
    res = ai.importar_contribuicoes(str(arq), db_path=db_imp)
    assert res["exemplos_importados"] == 0
    assert res["termos_importados"] == 0
    assert res["rejeitados"] == 4


def test_concorrencia_llm_router_e_aprendizado_sqlite(tmp_path, monkeypatch):
    monkeypatch.setattr("codigo.config._appdata_config_path", lambda: str(tmp_path / "app.json"))
    monkeypatch.setattr("codigo.config._project_config_path", lambda: str(tmp_path / "proj.json"))
    monkeypatch.setattr("codigo.metricas.registrar", lambda *a, **kw: None)

    from codigo.config import save_config
    save_config({"modo_privado": False, "cadeia_llm": ["local_openai", "ollama"]})

    with patch.object(llm_router.PROVEDORES_REGISTRY["local_openai"], "disponivel", return_value=True), \
         patch.object(llm_router.PROVEDORES_REGISTRY["local_openai"], "chat", return_value=("ok", 5, 2, "mock")):
        def _run_llm(idx):
            for j in range(10):
                r = llm_router.completar(f"consulta {idx}-{j}", sensivel=(j % 2 == 0))
                assert r.status == "ok"

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(_run_llm, range(8)))

    db_conc = str(tmp_path / "conc_ai.db")
    ai.inicializar_db_aprendizado(db_conc)

    def _run_db(tid):
        for k in range(6):
            ai.registrar_correcao_classe(
                tid * 10 + k,
                f"BOLETIM ESCOLAR\nAluno: Modelo Ficticio {tid}\nCPF: 529.982.247-25\nBimestre {k}",
                "documento não reconhecido",
                "boletim",
                db_path=db_conc,
            )
            _ = ai.pontuar_aprendizado("boletim escolar bimestre", db_path=db_conc)
            _ = ai.obter_estatisticas_aprendizado(db_path=db_conc)

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(_run_db, range(6)))

    stats = ai.obter_estatisticas_aprendizado(db_path=db_conc)
    assert stats["total_exemplos"] == 36


def test_preprocessar_para_ocr_imagem_estreita_nao_crasha(tmp_path):
    """Regressão: imagens degeneradas 1x1000 e 1000x1 não podem causar cv2.error em preprocessar_para_ocr."""
    import cv2

    for nome, shape in (("1x1000.png", (1, 1000, 3)), ("1000x1.png", (1000, 1, 3))):
        arq = tmp_path / nome
        cv2.imwrite(str(arq), np.full(shape, 200, dtype=np.uint8))
        res = pp.preprocessar_para_ocr(str(arq))
        assert res["binaria"] is not None
        assert res["cinza_normalizada"] is not None


def test_classificador_certidao_nascimento_nao_perde_para_casamento_por_fuzzy():
    """Regressão R1: 'CERTIDAO DE NASCIMENTO' explícita não pode perder para 'certidão de casamento' por partial_ratio."""
    from codigo import document_classifier as dc

    texto = (
        "REPUBLICA FEDERATIVA DO BRASIL\n"
        "REGISTRO CIVIL DAS PESSOAS NATURAIS\n"
        "CERTIDAO DE NASCIMENTO\n"
        "NOME DO REGISTRADO: SOFIA MODELO FICTICIA\n"
        "DATA DE NASCIMENTO: 12/03/2010\n"
    )
    det = dc.classificar_documento_detalhado(texto, usar_ia_local=False)
    assert det["reconhecido"] is True
    assert det["tipo"] == "certidão de nascimento"


def test_aprendizado_lgpd_extras_civis_e_cnpj_cns_quebra_linha(tmp_path):
    """Regressão LGPD: extras_civis aninhado, chaves variantes e CNPJ/CNS após quebra de linha não podem vazar PII."""
    anon_cnpj = ai.anonimizar_texto_para_aprendizado("CNPJ:\n12345678000195")
    assert "12345678000195" not in anon_cnpj

    anon_cns = ai.anonimizar_texto_para_aprendizado("CNS:\n700000000000001")
    assert "700000000000001" not in anon_cns

    db_file = str(tmp_path / "lgpd_extras_civis.db")
    texto = (
        "DOCUMENTO FICTICIO PARA TESTE\n"
        "Nome Completo: Joao Modelo Ficticio\n"
        "Genitora Especial: Maria Modelo Teste\n"
        "RG: 12345678\n"
        "CPF: 529.982.247-25\n"
    )
    ai.registrar_correcao_kie(
        doc_id=99,
        texto=texto,
        tipo="certidão de nascimento",
        campos_corrigidos={
            "aluno_nome": "Joao Modelo Ficticio",
            "nome_mae": "Maria Modelo Teste",
            "extras_civis": {"filiacao": "Maria Modelo Teste", "rg": "12345678"},
        },
        db_path=db_file,
    )
    conn = sqlite3.connect(db_file)
    row = conn.execute("SELECT texto_anonimizado, campos_json FROM aprendizado_exemplos").fetchone()
    conn.close()
    assert row is not None
    for segredo in ("Joao Modelo Ficticio", "Maria Modelo Teste", "12345678", "529.982.247-25"):
        assert segredo not in row[0], f"PII vazou em texto_anonimizado: {row[0]!r}"
        assert segredo not in row[1], f"PII vazou em campos_json: {row[1]!r}"
