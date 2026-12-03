import tempfile
import os
import sqlite3
import pytest

from codigo.history import GerenciadorDocumentos
from codigo.ocr_funcoes import ResultadoOCR
from codigo.document_classifier import classificar_documento, obter_macro_categoria


def test_classificacao_documentos_academicos():
    texto = "UNIVERSIDADE DO ESTADO DE MATO GROSSO\nHISTÓRICO ESCOLAR DE GRADUAÇÃO\nGrade Curricular e Coeficiente de Rendimento"
    tipo, conf = classificar_documento(texto=texto, nome_arquivo="historico.pdf", usar_ia_local=False)
    assert tipo == "histórico escolar"
    assert conf > 0
    assert obter_macro_categoria(tipo) == "Acadêmico / Escolar"

    texto_decl = "ATESTADO DE MATRÍCULA\nCertifico que o aluno está regularmente matriculado no curso."
    tipo_decl, conf_decl = classificar_documento(texto=texto_decl, usar_ia_local=False)
    assert tipo_decl == "declaração de matrícula"
    assert obter_macro_categoria(tipo_decl) == "Acadêmico / Escolar"


def test_classificacao_documentos_civis_sem_falso_diploma():
    texto_rg = (
        "REPÚBLICA FEDERATIVA DO BRASIL\nEstado de Mato Grosso\n"
        "Secretaria de Segurança Pública\nPOLITEC - Instituto de Identificação\n"
        "Registro Geral - CPF\nNome: JOAO EXEMPLO"
    )
    tipo_rg, _ = classificar_documento(texto=texto_rg, usar_ia_local=False)
    assert tipo_rg == "rg / identidade"
    assert obter_macro_categoria(tipo_rg) == "Identificação / Civil"

    texto_cnh = "REPÚBLICA FEDERATIVA DO BRASIL\nCARTEIRA NACIONAL DE HABILITAÇÃO\nSENATRAN - DETRAN"
    tipo_cnh, _ = classificar_documento(texto=texto_cnh, usar_ia_local=False)
    assert tipo_cnh == "cnh"

    texto_obito = "REGISTRO CIVIL DAS PESSOAS NATURAIS\nCERTIDÃO DE ÓBITO\nData do falecimento: 01/01/2025"
    tipo_obito, _ = classificar_documento(texto=texto_obito, usar_ia_local=False)
    assert tipo_obito == "certidão de óbito"

    texto_guia = "PREFEITURA MUNICIPAL DE BARRA DO BUGRES\nSECRETARIA MUNICIPAL\nTAXA DE SEPULTAMENTO"
    tipo_guia, _ = classificar_documento(texto=texto_guia, usar_ia_local=False)
    assert tipo_guia == "guia / taxa municipal"


def test_classificador_fuzzy_verso_rg_e_resgate_180():
    # 1. Verso de RG (sem título 'Carteira de Identidade')
    verso_rg = "NOME: MARIA MODELO FICTICIA\nFILIACAO: JOSE MODELO TESTE\nNATURALIDADE: CIDADE MODELO\nDATA DE NASCIMENTO: 10/05/1980"
    tipo_v, conf_v = classificar_documento(texto=verso_rg, usar_ia_local=False)
    assert tipo_v == "rg / identidade"
    assert conf_v >= 0.6

    # 2. Ruído severo de OCR nas âncoras (fuzzy match)
    ruido_ssp = "RUA DE SEGUR,NC A PUBLICA\nESTADO DE MATO GROSSO"
    tipo_ssp, _ = classificar_documento(texto=ruido_ssp, usar_ia_local=False)
    assert tipo_ssp == "rg / identidade"

    ruido_cart = "MUNICIPIO DE BARRA DO BUGRES\nSEGUNDO SERyie9 NOTARIAL E REGISTRAL"
    tipo_cart, _ = classificar_documento(texto=ruido_cart, usar_ia_local=False)
    assert tipo_cart == "certidão / registro cartorial"

    # 3. Texto legado extraído de cabeça para baixo (180°): 'MINISTERIO DA FAZENDA'
    invertido_180 = "VON3IZV4 VA OIYILSINIHA\nBS Ok Moe: X"
    tipo_inv, _ = classificar_documento(texto=invertido_180, usar_ia_local=False)
    assert tipo_inv == "cpf / comprovante cadastral"


def test_gerenciador_adicionar_documento_com_confianca_e_macro_categoria():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test_doc.db")
        gerenciador = GerenciadorDocumentos(resultados_dir=tmpdir, db_path=db_path)

        ocr_res = ResultadoOCR("BOLETIM ESCOLAR\nQuadro de notas e média final do aluno", confianca_ocr=88.5)

        tipo, conf = gerenciador.adicionar_documento(
            nome_arquivo="boletim_aluno.png",
            texto_conteudo=ocr_res
        )

        assert tipo == "boletim"
        assert conf > 0

        conn = sqlite3.connect(db_path)
        c = conn.cursor()
        c.execute("SELECT nome_arquivo, tipo, categoria_padrao, confianca_ocr, tipo_confianca FROM documentos WHERE nome_arquivo = ?", ("boletim_aluno.png",))
        row = c.fetchone()
        conn.close()

        assert row is not None
        assert row[0] == "boletim_aluno.png"
        assert row[1] == "boletim"
        assert row[2] == "Acadêmico / Escolar"
        assert row[3] == 88.5
        assert row[4] > 0.0

        # Testar limpeza completa do banco de dados
        removidos = gerenciador.db.limpar_banco_dados(limpar_metricas=True, limpar_chat=True, limpar_indice_rag=True)
        assert removidos.get("documentos", 0) >= 1
        assert gerenciador.db.contar_documentos() == 0

