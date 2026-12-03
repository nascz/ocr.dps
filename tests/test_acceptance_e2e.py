"""Testes black-box de aceite E2E (Seletividade, Fallback, Aprendizado Incremental, Privacidade e Documentação Estágio III)."""
from __future__ import annotations

import re
import sqlite3
import zipfile
from pathlib import Path

import cv2
import lxml.etree as ET
import numpy as np
import pytest
from PIL import Image

from codigo import aprendizado_incremental, document_classifier, kie, ocr_engines, ocr_funcoes
from codigo.ocr_engines import MotorOCR, ResultadoMotor

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def ambiente_isolado(tmp_path, monkeypatch):
    """Isola configurações e métricas para não ler/gravar arquivos reais da raiz."""
    appdata_cfg = tmp_path / "appdata_config.json"
    proj_cfg = tmp_path / "proj_config.json"
    monkeypatch.setattr("codigo.config._appdata_config_path", lambda: str(appdata_cfg))
    monkeypatch.setattr("codigo.config._project_config_path", lambda: str(proj_cfg))
    monkeypatch.setattr("codigo.metricas.registrar", lambda *a, **kw: None)
    return tmp_path


def _gerar_imagem_texto_sintetica(destino: Path, linhas: list[str], *, largura: int = 1600, altura: int = 1000) -> Path:
    img = np.full((altura, largura, 3), 255, dtype=np.uint8)
    y = 110
    for linha in linhas:
        cv2.putText(
            img,
            linha,
            (80, y),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.15,
            (15, 15, 15),
            2,
            cv2.LINE_AA,
        )
        y += 85
    cv2.imwrite(str(destino), img)
    return destino


# ---------------------------------------------------------------------------
# 1. Fluxo E2E: Imagem Sintética -> OCR -> Classificador -> KIE -> Aprendizado -> 2ª Execução
# ---------------------------------------------------------------------------

def test_e2e_pipeline_sintetico_com_aprendizado_incremental(ambiente_isolado):
    tmp_path = ambiente_isolado
    db_file = str(tmp_path / "e2e_aprendizado.db")
    img_path = tmp_path / "termo_discente_sintetico.png"

    _gerar_imagem_texto_sintetica(
        img_path,
        [
            "DOCUMENTO FICTICIO PARA TESTE",
            "TERMO DE RESPONSABILIDADE DISCENTE",
            "Estabelecimento de Ensino: Faculdade Ficticia do Cerrado",
            "O estudante abaixo identificado encontra-se matriculado.",
            "Discente: Lucas Gabriel Modelo Teste",
            "CPF: 529.982.247-25",
            "Por ser verdade, firmo o presente nesta data.",
        ],
    )

    # 1a execução: Imagem -> Tesseract OCR -> Classificador -> KIE (sem LLM)
    res1 = ocr_funcoes.processar_imagem_completo(
        str(img_path),
        motor="tesseract",
        colaborar_ia=False,
        inspecao_alternativa=False,
    )
    assert res1 is not None
    assert "DISCENTE" in res1.texto.upper()
    assert "529.982.247-25" in res1.texto

    det1 = document_classifier.classificar_documento_detalhado(
        res1.texto,
        nome_arquivo=img_path.name,
        usar_ia_local=False,
        modo_seletivo=True,
        db_path=db_file,
    )
    assert det1["reconhecido"] is True
    assert det1["tipo"] == "declaração / procuração"

    kie1 = kie.extrair_campos(
        res1.texto,
        tipo="declaração de matrícula",
        db_path=db_file,
        usar_llm=False,
    )
    # Antes do aprendizado, rótulo "Discente:" ainda não é conhecido pelo extrator determinístico
    assert kie1.campos["aluno_nome"]["valor"] is None
    assert kie1.campos["cpf"]["valor"] == "529.982.247-25"
    assert kie1.campos["cpf"]["valido"] is True

    # Operador corrige classe e ensina rótulo/campos ao facilitador incremental LGPD
    aprendizado_incremental.registrar_correcao_classe(
        doc_id=1,
        texto=res1.texto,
        classe_anterior=det1["tipo"],
        classe_corrigida="declaração de matrícula",
        db_path=db_file,
    )
    aprendizado_incremental.registrar_correcao_kie(
        doc_id=1,
        texto=res1.texto,
        tipo="declaração de matrícula",
        campos_corrigidos={
            "aluno_nome": "Lucas Gabriel Modelo Teste",
            "cpf": "529.982.247-25",
            "instituicao": "Faculdade Ficticia do Cerrado",
        },
        rotulos_observados={"aluno_nome": "Discente"},
        db_path=db_file,
    )
    aprendizado_incremental.registrar_validacao_positiva(
        doc_id=2,
        texto=res1.texto,
        tipo="declaração de matrícula",
        db_path=db_file,
    )

    # Verifica que nenhum PII bruto foi gravado na tabela de aprendizado
    conn = sqlite3.connect(db_file)
    ex_rows = conn.execute("SELECT texto_anonimizado, campos_json FROM aprendizado_exemplos").fetchall()
    conn.close()
    assert len(ex_rows) >= 2
    for texto_anon, campos_json in ex_rows:
        assert "Lucas Gabriel Modelo Teste" not in texto_anon
        assert "529.982.247-25" not in texto_anon
        assert "Lucas Gabriel Modelo Teste" not in campos_json
        assert "529.982.247-25" not in campos_json

    # 2a execução sobre a mesma imagem sintética: deve evoluir classificação + KIE
    res2 = ocr_funcoes.processar_imagem_completo(
        str(img_path),
        motor="tesseract",
        colaborar_ia=False,
        inspecao_alternativa=False,
    )
    assert res2 is not None

    det2 = document_classifier.classificar_documento_detalhado(
        res2.texto,
        nome_arquivo=img_path.name,
        usar_ia_local=False,
        modo_seletivo=True,
        db_path=db_file,
    )
    assert det2["reconhecido"] is True
    assert det2["tipo"] == "declaração de matrícula"
    assert det2["prioritario"] is True

    kie2 = kie.extrair_campos(
        res2.texto,
        tipo=det2["tipo"],
        db_path=db_file,
        usar_llm=False,
    )
    assert kie2.campos["aluno_nome"]["valor"] == "Lucas Gabriel Modelo Teste"
    assert kie2.campos["aluno_nome"]["ancorado"] is True
    assert kie2.campos["cpf"]["valor"] == "529.982.247-25"
    assert kie2.campos["cpf"]["valido"] is True


# ---------------------------------------------------------------------------
# 2. Fluxo E2E: Entrada Fora de Escopo -> "documento não reconhecido" -> Fallback Seguro
# ---------------------------------------------------------------------------

class _MotorVisualSimulado(MotorOCR):
    def __init__(self, nome: str, texto: str):
        self.nome = nome
        self._texto = texto
        self.chamadas = 0

    def disponivel(self) -> bool:
        return True

    def reconhecer(self, img: Image.Image) -> ResultadoMotor:
        self.chamadas += 1
        return ResultadoMotor(
            texto=self._texto,
            confianca=88.0,
            tempo_ms=10.0,
            tempo_carga_ms=0.0,
            palavras=[{"texto": p, "conf": 88.0, "bbox": [0, 0, 10, 10]} for p in self._texto.split()],
        )


def test_e2e_entrada_fora_de_escopo_aciona_inspecao_alternativa_sem_loop(ambiente_isolado, monkeypatch):
    tmp_path = ambiente_isolado
    img_path = tmp_path / "anotacao_generica.png"

    _gerar_imagem_texto_sintetica(
        img_path,
        [
            "LISTA DE COMPRAS DA SEMANA",
            "ARROZ FEIJAO CAFE E ACUCAR",
            "LEMBRETE GENERICO SEM VALOR DOCUMENTAL",
        ],
    )

    motor_alt = _MotorVisualSimulado(
        "ollama_vision",
        "LISTA DE COMPRAS DA SEMANA\nARROZ FEIJAO CAFE E ACUCAR\nLEMBRETE GENERICO",
    )
    monkeypatch.setattr(
        "codigo.ocr_engines.MOTORES",
        {
            "tesseract": ocr_engines.MOTORES["tesseract"],
            "ollama_vision": motor_alt,
            "easyocr": ocr_engines.MOTORES["easyocr"],
            "paddleocr": ocr_engines.MOTORES["paddleocr"],
        },
    )

    from codigo.config import load_config, save_config

    cfg = load_config() or {}
    cfg["cadeia_motores_fallback"] = ["ollama_vision", "tesseract", "ollama_vision"]
    save_config(cfg)

    res = ocr_funcoes.processar_imagem_completo(
        str(img_path),
        motor="tesseract",
        colaborar_ia=False,
        inspecao_alternativa=True,
    )
    assert res is not None
    assert res.diagnostico["inspecao_alternativa_acionada"] is True
    assert res.diagnostico["classificacao"]["tipo"] == "documento não reconhecido"
    assert res.diagnostico["classificacao"]["reconhecido"] is False
    # Limite contra loops: cada motor visitado no máximo 1 vez e <= MAX_TENTATIVAS_MOTOR
    tentados = res.diagnostico["motores_tentados"]
    assert len(tentados) == len(set(tentados))
    assert len(tentados) <= ocr_funcoes.MAX_TENTATIVAS_MOTOR
    assert motor_alt.chamadas == 1


# ---------------------------------------------------------------------------
# 3. Auditoria de Privacidade (R5) em todo o repositório ativo
# ---------------------------------------------------------------------------

def test_auditoria_privacidade_sem_dados_reais_ou_caminhos_locais():
    padrao_caminho = re.compile(r"C:[/\\]Users[/\\][A-Za-z0-9_.\-]+", re.IGNORECASE)
    pii_tokens = [
        "050" + ".393.461",
        "987" + ".654.321-00",
        "Maria " + "Oliveira Santos",
        "ROSANGELA " + "PEREIRA",
        "DOMINGOS " + "PEREIRA",
        "lud" + "gero",
        "recanto " + "da paz",
    ]
    padrao_pii = re.compile("|".join(re.escape(t) for t in pii_tokens), re.IGNORECASE)

    violacoes: list[str] = []

    alvos = [
        *(ROOT / "codigo").glob("*.py"),
        *(ROOT / "tests" / "fixtures").glob("*.txt"),
        *(ROOT / "tests").glob("*.py"),
    ]
    docs_apresentacao = ROOT / "docs" / "apresentacao_estagio3"
    if docs_apresentacao.exists():
        alvos.extend(docs_apresentacao.glob("*.md"))

    for arq in alvos:
        conteudo = arq.read_text(encoding="utf-8", errors="replace")
        for num_linha, linha in enumerate(conteudo.splitlines(), start=1):
            if padrao_caminho.search(linha):
                # Ignora a própria definição do regex neste arquivo de teste
                if arq.name == "test_acceptance_e2e.py" and "re.compile" in linha:
                    continue
                violacoes.append(f"{arq.relative_to(ROOT)}:{num_linha} caminho local exposto")
            if padrao_pii.search(linha):
                # Permite apenas asserções negativas explícitas de regressão em testes
                if arq.parent == ROOT / "tests" and "not in" in linha:
                    continue
                violacoes.append(f"{arq.relative_to(ROOT)}:{num_linha} dado proibido encontrado")

    assert violacoes == [], f"Violações de privacidade encontradas: {violacoes}"


# ---------------------------------------------------------------------------
# 4. Critérios de Aceite da Apresentação e Guia de Estudo (R4 - local/opcional)
# ---------------------------------------------------------------------------

def test_guia_estudo_e_apresentacao_atendem_requisitos_r4():
    docs_dir = ROOT / "docs" / "apresentacao_estagio3"
    if not docs_dir.exists():
        pytest.skip("Diretório local de apresentação não versionado no repositório público.")
    guia = (docs_dir / "GUIA_ESTUDO_DEFESA_ESTAGIO_III.md").read_text(encoding="utf-8")
    roteiro = (docs_dir / "APRESENTACAO_ESTAGIO_III.md").read_text(encoding="utf-8")

    # >= 15 Q&As no guia
    qas = re.findall(r"^\*\*P\d+\.", guia, flags=re.MULTILINE)
    assert len(qas) >= 15, f"Esperava >= 15 Q&As no guia, encontrou {len(qas)}"

    # Plano de estudo estruturado + esclarecimento web/desktop + sem caminhos pessoais
    assert "Bloco 1" in guia and "Bloco 4" in guia
    assert "CustomTkinter" in guia and ("não há Flask" in guia or "Não existe servidor web" in guia)
    assert not re.search(r"file:///c:/Users/[A-Za-z0-9_.\-]+", roteiro, re.IGNORECASE)

    # Termos técnicos obrigatórios explicados
    for termo in ("PSM", "CLAHE", "Otsu", "OSD", "Homografia", "Strategy", "IDF", "Fuzzy", "FAISS", "768d", "Ancoragem", "Módulo-11", "CEP", "LGPD"):
        assert termo in guia, f"Termo técnico obrigatório ausente no guia: {termo}"


def test_arquivos_pptx_revisados_validos_em_ooxml():
    import importlib.util
    import posixpath

    docs_dir = ROOT / "docs" / "apresentacao_estagio3"
    if not docs_dir.exists():
        pytest.skip("Diretório local de apresentação não versionado no repositório público.")
    candidatos = sorted(
        p for p in docs_dir.glob("*.revisado.pptx") if not p.name.startswith("~$")
    ) or sorted(
        p for p in docs_dir.glob("*.pptx") if not p.name.startswith("~$")
    )
    assert len(candidatos) >= 2

    ns_p = "http://schemas.openxmlformats.org/presentationml/2006/main"
    ns_r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    ns_rel = "http://schemas.openxmlformats.org/package/2006/relationships"

    for pptx_path in candidatos:
        with zipfile.ZipFile(pptx_path, "r") as zf:
            assert zf.testzip() is None, f"ZIP corrompido em {pptx_path.name}"
            nomes = zf.namelist()
            nomes_set = set(nomes)
            assert "ppt/presentation.xml" in nomes_set
            assert "ppt/_rels/presentation.xml.rels" in nomes_set
            slides_xml = [n for n in nomes if re.match(r"^ppt/slides/slide\d+\.xml$", n)]
            assert len(slides_xml) >= 10
            for nome_xml in nomes:
                if nome_xml.endswith((".xml", ".rels")):
                    raw = zf.read(nome_xml)
                    ET.fromstring(raw)  # garante XML bem formado
                    if nome_xml.endswith(".xml"):
                        txt = raw.decode("utf-8", errors="replace")
                        assert not re.search(r"C:[/\\]Users[/\\][A-Za-z0-9_.\-]+", txt, re.IGNORECASE)

            pres_root = ET.fromstring(zf.read("ppt/presentation.xml"))
            rels_root = ET.fromstring(zf.read("ppt/_rels/presentation.xml.rels"))
            rel_map = {
                el.get("Id"): el.get("Target")
                for el in rels_root.findall(f"{{{ns_rel}}}Relationship")
            }
            sld_ids = pres_root.findall(f".//{{{ns_p}}}sldIdLst/{{{ns_p}}}sldId")
            assert len(sld_ids) >= 10, f"Poucos slides referenciados em {pptx_path.name}"
            for sld in sld_ids:
                rid = sld.get(f"{{{ns_r}}}id")
                assert rid in rel_map, f"r:id '{rid}' ausente em ppt/_rels/presentation.xml.rels ({pptx_path.name})"
                target = posixpath.normpath(posixpath.join("ppt", rel_map[rid]))
                assert target in nomes_set, f"Alvo '{target}' ausente no ZIP ({pptx_path.name})"

            for rel_file in [n for n in nomes if n.endswith(".rels")]:
                base_dir = posixpath.dirname(posixpath.dirname(rel_file)) if rel_file != "_rels/.rels" else ""
                rroot = ET.fromstring(zf.read(rel_file))
                for rel in rroot.findall(f"{{{ns_rel}}}Relationship"):
                    if rel.get("TargetMode") == "External":
                        continue
                    tgt = rel.get("Target") or ""
                    resolved = (
                        tgt.lstrip("/")
                        if tgt.startswith("/")
                        else posixpath.normpath(posixpath.join(base_dir, tgt))
                    )
                    assert resolved in nomes_set, f"Relacionamento quebrado em {pptx_path.name} ({rel_file}): {tgt} -> {resolved}"

    if importlib.util.find_spec("pptx") is not None:
        from pptx import Presentation
        for c in candidatos:
            Presentation(str(c))
