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


def test_kie_auditoria_data_impossivel_e_campos_civis(tmp_path):
    texto_rg_ruidoso = (
        "GOVERNO FEDERAL\nSecretaria de Segurança Pública\n"
        "Nome / Name\nCARLOS EDUARDO EXEMPLO\n"
        "Data de Nascimento / Date of Birth\n26/63/1985\n"
        "Naturalidade: BARRA DO BUGRES/MT\n"
        "CNS: 708 1234 5678 9012"
    )
    res = kie.extrair_campos(
        texto_rg_ruidoso,
        tipo="rg / identidade",
        db_path=str(tmp_path / "test_civ.db"),
        usar_llm=False,
    )
    assert res.campos["aluno_nome"]["valor"] == "CARLOS EDUARDO EXEMPLO"
    assert res.extras_civis.get("cns_sus") == "708 1234 5678 9012"
    assert any("26/63/1985" in a for a in res.alertas_auditoria)
    assert res.precisa_revisao is True


def test_detector_duplicidade_exata_e_vinculo_cpf(tmp_path):
    from codigo.database import Database
    from codigo.duplicidade import auditar_duplicidades_acervo, verificar_duplicidade

    db_file = str(tmp_path / "test_dup.db")
    db = Database(db_file)

    txt_decl = _ler_fixture("declaracao_matricula.txt")
    id1 = db.adicionar_documento("declaracao_original.jpg", tipo="declaração de matrícula")
    db.adicionar_texto_extraido(id1, txt_decl)

    # 1. Cópia idêntica com outro nome (foto repetida de WhatsApp)
    dup_exata = verificar_duplicidade(txt_decl, nome_arquivo_atual="declaracao_copia(1).jpg", db_path=db_file)
    assert dup_exata["tem_duplicata_exata"] is True
    assert dup_exata["ocorrencias"][0]["doc_id"] == id1

    # 2. Documento completamente diferente mas da mesma aluna (mesmo CPF 714.829.305-79)
    txt_outro_doc = (
        "UNIVERSIDADE ESTADUAL\nREQUERIMENTO ACADÊMICO\n"
        "Solicitante: Maria Eduarda Ribeiro dos Santos\n"
        "CPF: 714.829.305-79\nSolicito aproveitamento de estudos na disciplina de Redes."
    )
    dup_vinc = verificar_duplicidade(txt_outro_doc, nome_arquivo_atual="requerimento.jpg", db_path=db_file)
    assert dup_vinc["tem_vinculo_titular"] is True
    assert dup_vinc["tem_duplicata_exata"] is False

    id2 = db.adicionar_documento("declaracao_copia(1).jpg", tipo="declaração de matrícula")
    db.adicionar_texto_extraido(id2, txt_decl)
    id3 = db.adicionar_documento("requerimento.jpg", tipo="requerimento acadêmico")
    db.adicionar_texto_extraido(id3, txt_outro_doc)

    aud = auditar_duplicidades_acervo(db_path=db_file)
    assert len(aud["duplicatas_exatas"]) == 1
    assert len(aud["vinculos_titular"]) >= 1


def test_exportacao_planilha_kie_e_organizar_por_classe(tmp_path):
    import csv
    from codigo.database import Database
    from codigo.exportacao import exportar_lote_planilha, organizar_por_classe, sanitizar_nome_pasta

    assert sanitizar_nome_pasta("Histórico Escolar") == "historico_escolar"
    assert sanitizar_nome_pasta("RG / Identidade") == "rg_identidade"
    assert sanitizar_nome_pasta("") == "outros"

    db_file = str(tmp_path / "test_export.db")
    db = Database(db_file)

    img_dir = tmp_path / "imagens"
    res_dir = tmp_path / "resultados"
    img_dir.mkdir()
    res_dir.mkdir()

    arq1 = img_dir / "hist_aluno.png"
    arq1.write_bytes(b"PNG_FAKE_1")
    arq2 = img_dir / "rg_aluno.png"
    arq2.write_bytes(b"PNG_FAKE_2")

    txt_hist = _ler_fixture("historico_escolar.txt")
    txt_rg = (
        "REPUBLICA FEDERATIVA DO BRASIL\n"
        "CARTEIRA DE IDENTIDADE\n"
        "Nome / Name\n"
        "PAULO HENRIQUE FICTICIO\n"
        "Data de Nascimento / Date of Birth\n"
        "12/04/1995\n"
        "CPF: 529.982.247-25\n"
    )

    id1 = db.adicionar_documento("hist_aluno.png", tipo="histórico escolar", precisao=94.5, caminho_arquivo=str(arq1))
    db.adicionar_texto_extraido(id1, txt_hist, confianca_ocr=94.5)

    id2 = db.adicionar_documento("rg_aluno.png", tipo="rg / identidade", precisao=91.0, caminho_arquivo=str(arq2))
    db.adicionar_texto_extraido(id2, txt_rg, confianca_ocr=91.0)

    # 1) Planilha KIE (CSV UTF-8-BOM com ;)
    csv_out = res_dir / "planilha_kie.csv"
    res_csv = exportar_lote_planilha(str(csv_out), db_path=db_file)
    assert res_csv["total_linhas"] == 2
    assert csv_out.exists()

    with open(csv_out, "r", encoding="utf-8-sig", newline="") as f:
        linhas = list(csv.reader(f, delimiter=";"))

    assert len(linhas) == 3
    assert linhas[0][:5] == ["ID", "Arquivo", "Classe", "Macro_Categoria", "Confianca_OCR"]
    assert "CPF_Valido" in linhas[0]
    assert linhas[1][1] == "hist_aluno.png"
    assert linhas[2][1] == "rg_aluno.png"
    assert "529.982.247-25" in linhas[2]

    # 2) Organização automática por classe (sem remover originais)
    pasta_org = tmp_path / "organizado"
    res_org = organizar_por_classe(
        str(pasta_org),
        db_path=db_file,
        pasta_origem_imagens=str(img_dir),
        pasta_resultados=str(res_dir),
    )
    assert res_org["documentos_organizados"] == 2
    assert "historico_escolar" in res_org["pastas_criadas"]
    assert "rg_identidade" in res_org["pastas_criadas"]

    assert (pasta_org / "historico_escolar" / "hist_aluno.png").exists()
    assert (pasta_org / "historico_escolar" / "hist_aluno_texto.txt").exists()
    assert (pasta_org / "rg_identidade" / "rg_aluno.png").exists()
    assert (pasta_org / "rg_identidade" / "rg_aluno_texto.txt").exists()
    # Originais permanecem intactos
    assert arq1.exists()
    assert arq2.exists()
