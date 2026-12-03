"""Testes unitários e de integração para aprendizado incremental LGPD (M3)."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest

from codigo import aprendizado_incremental as ai
from codigo import document_classifier, kie
from codigo.history import GerenciadorDocumentos


# ---------------------------------------------------------------------------
# 1. Anonimização LGPD e Higiene de Campos / Termos
# ---------------------------------------------------------------------------

def test_anonimizacao_lgpd_multilinha_e_identificadores():
    texto_bruto = (
        "DOCUMENTO FICTÍCIO PARA TESTE\n"
        "CERTIDÃO DE ÓBITO\n"
        "VICENTE ALVES EXEMPLO FICTICIO\n"
        "Nome / Name\n"
        "CARLOS EDUARDO MODELO\n"
        "Nome do Aluno: Maria Eduarda Fictícia\n"
        "Aluno(a): Pedro Henrique Teste\n"
        "Filiação\n"
        "ANTONIO MODELO TESTE\n"
        "ROSA MARIA FICTICIA\n"
        "Contraentes\n"
        "JOAO TESTE MODELO\n"
        "MARIA TESTE FICTICIA\n"
        "Naturalidade\n"
        "CIDADE MODELO / MT\n"
        "CPF: 529,982,247-25\n"
        "CIC 35792468109\n"
        "CNPJ: 12.345.678/0001-95\n"
        "CNS: 708 1234 5678 9012\n"
        "Título de Eleitor: 1234 5678 9012\n"
        "RG: 12.345.678-9 SSP/MT\n"
        "Matrícula: 111111 01 55 2010 1 00001 001 0000001-10\n"
        "Data de Nascimento: 15/03/2000\n"
        "Data do Falecimento: 19 de julho de 2024\n"
        "Email: contato.ficticio@exemplo.edu.br\n"
        "Telefone: (65) 99999-1234\n"
        "CEP: 78390-000\n"
    )

    anon = ai.anonimizar_texto_para_aprendizado(texto_bruto)

    # Zero PII sobrevivente
    segredos_pii = [
        "VICENTE ALVES",
        "CARLOS EDUARDO",
        "Maria Eduarda",
        "Pedro Henrique",
        "ANTONIO MODELO",
        "ROSA MARIA",
        "JOAO TESTE",
        "MARIA TESTE",
        "CIDADE MODELO",
        "529,982,247-25",
        "35792468109",
        "12.345.678/0001-95",
        "708 1234 5678 9012",
        "1234 5678 9012",
        "12.345.678-9",
        "111111 01 55 2010",
        "15/03/2000",
        "19 de julho de 2024",
        "contato.ficticio@exemplo.edu.br",
        "99999-1234",
        "78390-000",
    ]
    for s in segredos_pii:
        assert s not in anon, f"PII vazou na anonimização: {s}"

    for marcador in ("[NOME]", "[CPF]", "[CNPJ]", "[CNS]", "[TITULO_ELEITOR]", "[RG]", "[MATRICULA]", "[DATA]", "[EMAIL]", "[TELEFONE]", "[CEP]", "[NATURALIDADE]"):
        assert marcador in anon

    # Cabeçalho estrutural da certidão deve ser preservado
    assert "CERTIDÃO DE ÓBITO" in anon


def test_zero_pii_em_campos_json_e_exportacao(tmp_path):
    db_file = str(tmp_path / "lgpd_campos.db")
    texto = (
        "REGISTRO CIVIL DAS PESSOAS NATURAIS\n"
        "CERTIDÃO DE NASCIMENTO\n"
        "Matrícula: 111111 01 55 2010 1 00001 001 0000001-10\n"
        "Nome do Registrado: Sofia Helena Modelo Fictícia\n"
        "CPF: 357.924.681-09\n"
        "RG: 12.345.678-9\n"
        "CNS: 708 1234 5678 9012\n"
        "Data de Nascimento: 12/03/2010\n"
        "Filiação:\n"
        "  Genitor: Marcos Aurélio Modelo Teste\n"
        "  Genitora: Patrícia Lúcia Modelo Fictícia\n"
    )
    campos_brutos = {
        "tipo_documento": "certidão de nascimento",
        "aluno_nome": "Sofia Helena Modelo Fictícia",
        "cpf": "357.924.681-09",
        "rg": "12.345.678-9",
        "data_nascimento": "12/03/2010",
        "matricula_cartorio": "111111 01 55 2010 1 00001 001 0000001-10",
        "cns_sus": "708 1234 5678 9012",
        "filiacao": "Marcos Aurélio Modelo Teste | Patrícia Lúcia Modelo Fictícia",
        "contraentes": "Gabriel e Camila Fictícios",
        "instituicao": "Cartório Modelo 1º Ofício",
    }

    ai.registrar_correcao_kie(
        doc_id=10,
        texto=texto,
        tipo="certidão de nascimento",
        campos_corrigidos=campos_brutos,
        db_path=db_file,
    )

    conn = sqlite3.connect(db_file)
    row = conn.execute("SELECT texto_anonimizado, campos_json FROM aprendizado_exemplos").fetchone()
    termos = [r[0] for r in conn.execute("SELECT termo FROM aprendizado_termos").fetchall()]
    conn.close()

    assert row is not None
    texto_salvo, campos_salvos = row[0], row[1]

    # Nenhum valor PII bruto pode existir em texto_anonimizado ou campos_json
    for proibido in (
        "Sofia Helena",
        "357.924.681-09",
        "12.345.678-9",
        "12/03/2010",
        "111111 01 55 2010",
        "708 1234 5678 9012",
        "Marcos Aurélio",
        "Patrícia Lúcia",
        "Gabriel e Camila",
    ):
        assert proibido not in texto_salvo
        assert proibido not in campos_salvos

    campos_obj = json.loads(campos_salvos)
    assert "esquema_anonimizado" in campos_obj
    assert campos_obj["esquema_anonimizado"]["aluno_nome"] == "[NOME]"
    assert campos_obj["esquema_anonimizado"]["cpf"] == "[CPF]"
    assert campos_obj["esquema_anonimizado"]["rg"] == "[RG]"
    assert campos_obj["esquema_anonimizado"]["data_nascimento"] == "[DATA]"
    assert campos_obj["esquema_anonimizado"]["matricula_cartorio"] == "[MATRICULA]"
    assert campos_obj["esquema_anonimizado"]["cns_sus"] == "[CNS]"

    # Exportação JSON também não pode conter PII bruto
    json_out = tmp_path / "export_lgpd.json"
    res_exp = ai.exportar_contribuicoes_anonimizadas(str(json_out), db_path=db_file)
    assert res_exp["total_exemplos"] == 1
    conteudo_exp = json_out.read_text(encoding="utf-8")
    for proibido in ("Sofia Helena", "357.924.681-09", "Marcos Aurélio", "708 1234 5678 9012"):
        assert proibido not in conteudo_exp

    # Higiene de termos: sem placeholders nem stopwords nem <4 letras
    assert "cpf" not in termos
    assert "nome" not in termos
    assert "para" not in termos
    assert all(len(t) >= 4 and not t.isdigit() for t in termos)


def test_scrub_pii_rotulo_inedito_em_correcao_e_validacao(tmp_path):
    db_file = str(tmp_path / "scrub_novel.db")
    texto = (
        "CERTIFICADO DE CONCLUSAO\n"
        "Concluinte Customizado: Mateus Henrique Ficticio\n"
        "Registrado(a): Beatriz Oliveira Modelo\n"
        "Cônjuge: Rafael Augusto Modelo\n"
        "CPF: 529.982.247-25\n"
    )
    campos = {
        "aluno_nome": "Mateus Henrique Ficticio",
        "cpf": "529.982.247-25",
    }

    ai.registrar_correcao_kie(
        doc_id=50,
        texto=texto,
        tipo="certificado de conclusão",
        campos_corrigidos=campos,
        rotulos_observados={"aluno_nome": "Concluinte Customizado"},
        db_path=db_file,
    )
    ai.registrar_validacao_positiva(
        doc_id=51,
        texto=texto,
        tipo="certificado de conclusão",
        campos_corrigidos=campos,
        db_path=db_file,
    )

    conn = sqlite3.connect(db_file)
    exemplos = conn.execute("SELECT texto_anonimizado, campos_json FROM aprendizado_exemplos").fetchall()
    termos = [r[0] for r in conn.execute("SELECT termo FROM aprendizado_termos").fetchall()]
    conn.close()

    assert len(exemplos) == 2
    for txt_anon, campos_j in exemplos:
        for segredo in ("Mateus Henrique", "Beatriz Oliveira", "Rafael Augusto", "529.982.247-25"):
            assert segredo not in txt_anon
            assert segredo not in campos_j

    for tok_proibido in ("mateus", "henrique", "beatriz", "oliveira", "rafael", "augusto"):
        assert tok_proibido not in termos


# ---------------------------------------------------------------------------
# 2. Ciclo Completo de Aprendizado (Classificador + KIE + Few-Shot Caps)
# ---------------------------------------------------------------------------

def test_ciclo_aprendizado_melhora_classificador_e_kie_sem_llm(tmp_path):
    db_file = str(tmp_path / "ciclo_aprendizado.db")

    # Documento escolar redigido como termo padrão ("termo de responsabilidade" + "por ser verdade" + "firmo o presente"):
    # Antes do aprendizado, "declaração / procuração" (0.664) vence "declaração de matrícula" (0.638)
    texto_vinc = (
        "TERMO DE RESPONSABILIDADE DISCENTE\n"
        "Estabelecimento de Ensino: Faculdade Fictícia do Cerrado\n"
        "O estudante abaixo identificado encontra-se regularmente matriculado.\n"
        "Discente: Lucas Gabriel Modelo Teste\n"
        "CPF: 529.982.247-25\n"
        "Por ser verdade, firmo o presente nesta data.\n"
    )

    det_antes = document_classifier.classificar_documento_detalhado(
        texto_vinc,
        usar_ia_local=False,
        modo_seletivo=True,
        db_path=db_file,
    )
    assert det_antes["tipo"] == "declaração / procuração"

    # KIE antes do aprendizado não conhece os rótulos 'Discente' nem 'Estabelecimento de Ensino'
    kie_antes = kie.extrair_campos(
        texto_vinc,
        tipo="declaração de matrícula",
        db_path=db_file,
        usar_llm=False,
    )
    assert kie_antes.campos["aluno_nome"]["valor"] is None

    # Operador corrige classe e ensina rótulos/campos
    ai.registrar_correcao_classe(
        doc_id=1,
        texto=texto_vinc,
        classe_anterior="declaração / procuração",
        classe_corrigida="declaração de matrícula",
        db_path=db_file,
    )
    ai.registrar_correcao_kie(
        doc_id=1,
        texto=texto_vinc,
        tipo="declaração de matrícula",
        campos_corrigidos={
            "aluno_nome": "Lucas Gabriel Modelo Teste",
            "cpf": "529.982.247-25",
            "instituicao": "Faculdade Fictícia do Cerrado",
        },
        rotulos_observados={"aluno_nome": "Discente"},
        db_path=db_file,
    )
    ai.registrar_validacao_positiva(
        doc_id=2,
        texto=texto_vinc,
        tipo="declaração de matrícula",
        db_path=db_file,
    )

    # Bônus calibrado <= 0.35
    bonus = ai.pontuar_aprendizado(document_classifier._normalizar(texto_vinc), db_path=db_file)
    assert "declaração de matrícula" in bonus
    assert 0.0 < bonus["declaração de matrícula"] <= 0.35

    # Nova classificação agora desloca para a classe prioritária aprendida!
    det_depois = document_classifier.classificar_documento_detalhado(
        texto_vinc,
        usar_ia_local=False,
        modo_seletivo=True,
        db_path=db_file,
    )
    assert det_depois["reconhecido"] is True
    assert det_depois["tipo"] == "declaração de matrícula"
    assert det_depois["confianca"] > det_antes["confianca"]

    # Rótulos aprendidos e KIE sem LLM passam a extrair 'Discente' e 'Estabelecimento de Ensino'
    rotulos = ai.obter_rotulos_aprendidos(db_path=db_file)
    assert "Discente" in rotulos.get("aluno_nome", [])
    assert "Estabelecimento de Ensino" in rotulos.get("instituicao", [])

    kie_depois = kie.extrair_campos(
        texto_vinc,
        tipo="declaração de matrícula",
        db_path=db_file,
        usar_llm=False,
    )
    assert kie_depois.campos["aluno_nome"]["valor"] == "Lucas Gabriel Modelo Teste"
    assert kie_depois.campos["instituicao"]["valor"] == "Faculdade Fictícia do Cerrado"
    assert kie_depois.campos["cpf"]["valido"] is True

    # Estatísticas consolidadas
    stats = ai.obter_estatisticas_aprendizado(db_path=db_file)
    assert stats["total_exemplos"] == 3
    assert stats["total_termos"] >= 5
    assert stats["total_classes"] == 1
    assert stats["total_rotulos"] >= 2


def test_obter_exemplos_kie_respeita_limites_num_ctx(tmp_path):
    db_file = str(tmp_path / "limites_kie.db")
    texto_longo = ("HISTÓRICO ESCOLAR GRADUAÇÃO GRADE CURRICULAR " * 40) + "\nNome: Maria Teste\nCPF: 529.982.247-25"

    for i in range(5):
        ai.registrar_correcao_kie(
            doc_id=i + 1,
            texto=texto_longo,
            tipo="histórico escolar",
            campos_corrigidos={"aluno_nome": "Maria Teste", "cpf": "529.982.247-25"},
            db_path=db_file,
        )

    # Mesmo pedindo limite=10 e max_chars=999, deve respeitar teto estrito limite<=2 e <=400 chars
    exemplos = ai.obter_exemplos_kie(tipo="histórico escolar", limite=10, max_chars=999, db_path=db_file)
    assert len(exemplos) == 2
    for ex in exemplos:
        assert len(ex["texto_anonimizado"]) <= 400
        assert "529.982.247-25" not in ex["texto_anonimizado"]
        assert "Maria Teste" not in ex["texto_anonimizado"]
        assert "529.982.247-25" not in ex["campos_json"]
        assert "Maria Teste" not in ex["campos_json"]


# ---------------------------------------------------------------------------
# 3. Exportação, Importação e Rejeição de Payload Envenenado
# ---------------------------------------------------------------------------

def test_exportar_importar_e_rejeitar_payload_invalido(tmp_path):
    db1 = str(tmp_path / "db1.db")
    db2 = str(tmp_path / "db2.db")
    arq_exp = tmp_path / "contribuicoes.json"

    texto_doc = (
        "BOLETIM DE APROVEITAMENTO DISCENTE\n"
        "Rendimento escolar por bimestre e frequência anual na instituição de ensino.\n"
        "Nome: Carlos Fictício\nCPF: 529.982.247-25"
    )
    ai.registrar_correcao_classe(1, texto_doc, "documento não reconhecido", "boletim", db_path=db1)
    res_exp = ai.exportar_contribuicoes_anonimizadas(str(arq_exp), db_path=db1)
    assert res_exp["total_exemplos"] == 1

    # Importar em banco limpo
    res_imp = ai.importar_contribuicoes(str(arq_exp), db_path=db2)
    assert res_imp["exemplos_importados"] == 1
    assert res_imp["rejeitados"] == 0

    stats2 = ai.obter_estatisticas_aprendizado(db_path=db2)
    assert stats2["total_exemplos"] == 1
    assert stats2["total_termos"] >= 3

    # Rejeição de versao_schema inválida
    arq_bad_schema = tmp_path / "bad_schema.json"
    arq_bad_schema.write_text(json.dumps({"versao_schema": 99, "exemplos": []}), encoding="utf-8")
    with pytest.raises(ValueError):
        ai.importar_contribuicoes(str(arq_bad_schema), db_path=db2)

    # Rejeição de payload não-objeto / listas ausentes
    arq_bad_type = tmp_path / "bad_type.json"
    arq_bad_type.write_text(json.dumps(["lista", "invalida"]), encoding="utf-8")
    with pytest.raises(ValueError):
        ai.importar_contribuicoes(str(arq_bad_type), db_path=db2)

    # Payload com peso fora da faixa, item malformado e tentativa de injeção de PII
    arq_poison = tmp_path / "poison.json"
    arq_poison.write_text(
        json.dumps({
            "versao_schema": 1,
            "exemplos": [
                {"classe_corrigida": "", "texto_anonimizado": "invalido"},
                {
                    "classe_corrigida": "boletim",
                    "texto_anonimizado": "Boletim escolar\nNome: Pessoa Injetada\nCPF: 529.982.247-25",
                    "campos_json": {"aluno_nome": "Pessoa Injetada", "cpf": "529.982.247-25"},
                    "peso": 999.0,
                },
            ],
            "termos": [
                {"classe": "boletim", "termo": "x", "peso": -10.0},  # < 4 chars -> rejeitado
                {"classe": "boletim", "termo": "bimestre", "peso": 50.0, "ocorrencias": 2},
            ],
        }),
        encoding="utf-8",
    )
    db3 = str(tmp_path / "db3.db")
    res_poison = ai.importar_contribuicoes(str(arq_poison), db_path=db3)
    assert res_poison["exemplos_importados"] == 1
    assert res_poison["termos_importados"] == 1
    assert res_poison["rejeitados"] == 2

    conn3 = sqlite3.connect(db3)
    ex_row = conn3.execute("SELECT texto_anonimizado, campos_json, peso FROM aprendizado_exemplos").fetchone()
    t_row = conn3.execute("SELECT termo, peso FROM aprendizado_termos WHERE termo = 'bimestre'").fetchone()
    conn3.close()

    assert ex_row is not None
    assert "Pessoa Injetada" not in ex_row[0]
    assert "529.982.247-25" not in ex_row[0]
    assert "Pessoa Injetada" not in ex_row[1]
    assert "529.982.247-25" not in ex_row[1]
    assert 0.1 <= ex_row[2] <= 2.0
    assert t_row is not None and t_row[1] == 2.0


# ---------------------------------------------------------------------------
# 4. Integração HistoryManager & Dashboard
# ---------------------------------------------------------------------------

def test_history_registra_escopo_e_reconhecido_nas_metricas(tmp_path, monkeypatch):
    db_file = str(tmp_path / "hist_m3.db")
    eventos = []
    monkeypatch.setattr("codigo.history.registrar_metrica", lambda *a, **kw: eventos.append(kw))

    ger = GerenciadorDocumentos(resultados_dir=str(tmp_path), db_path=db_file)
    tipo, _ = ger.adicionar_documento(
        nome_arquivo="aleatorio.txt",
        texto_conteudo="Texto generico sem nenhuma relacao com documentos cadastrados no catalogo atual.",
        confianca_ocr=70.0,
    )
    assert tipo == "documento não reconhecido"
    assert any(
        ev.get("etapa") == "classificacao"
        and ev.get("extra", {}).get("escopo") == "nao_reconhecido"
        and ev.get("extra", {}).get("reconhecido") is False
        for ev in eventos
    )

    res_reclass = ger.reclassificar_todos(usar_ia_local=False)
    assert res_reclass["total"] == 1
    assert any(ev.get("etapa") == "reclassificacao" for ev in eventos)


def test_obter_estatisticas_banco_inexistente_seguro(tmp_path):
    stats = ai.obter_estatisticas_aprendizado(db_path=str(tmp_path / "nao_existe.db"))
    assert stats["total_exemplos"] == 0
    assert stats["total_termos"] == 0


def test_dashboard_e_results_viewer_integracao_aprendizado(tmp_path):
    import customtkinter as ctk
    from codigo.database import Database
    from codigo.dashboard import StatsPanel
    from codigo.results_viewer import ResultsViewer

    db_file = str(tmp_path / "gui_aprend.db")
    db = Database(db_file)

    ai.registrar_correcao_classe(
        doc_id=None,
        texto="BOLETIM ESCOLAR\nQuadro de notas e aproveitamento escolar.",
        classe_anterior="documento não reconhecido",
        classe_corrigida="boletim",
        db_path=db_file,
    )

    root = ctk.CTk()
    root.withdraw()
    try:
        sp = StatsPanel(root, db=db)
        dados = sp._coletar_dados_dashboard()
        assert dados["aprendizado"]["total_exemplos"] == 1
        assert dados["aprendizado"]["total_termos"] >= 2

        rv = ResultsViewer(root, str(tmp_path))
        rv._get_db_path = lambda: db_file  # type: ignore[method-assign]
        ficha = rv._computar_ficha_dados(
            {
                "doc_id": None,
                "nome_arquivo": "doc_nao_rec.txt",
                "tipo": "documento não reconhecido",
                "conf_ocr": 85.0,
                "texto": "BOLETIM ESCOLAR\nQuadro de notas e média final do aluno.",
            },
            usar_llm=False,
        )
        assert ficha is not None
        assert ficha["tipo_doc"] == "boletim"
    finally:
        root.destroy()
