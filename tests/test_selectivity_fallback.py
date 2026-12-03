"""Testes de seletividade documental, KIE civil/escolar, fallback multi-motor e guardas de loop (M2)."""
from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image

from codigo import document_classifier, kie, llm_router, ocr_engines, ocr_funcoes
from codigo.llm_router import PROVEDORES_REGISTRY, RespostaLLM
from codigo.ocr_engines import MotorOCR, ResultadoMotor

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def _ler_fixture(nome: str) -> str:
    return (FIXTURES_DIR / nome).read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def _isolar_config_e_metricas(tmp_path, monkeypatch):
    """Isola config.json e banco de métricas para não sujar ambiente real."""
    appdata_cfg = tmp_path / "appdata_config.json"
    proj_cfg = tmp_path / "proj_config.json"
    monkeypatch.setattr("codigo.config._appdata_config_path", lambda: str(appdata_cfg))
    monkeypatch.setattr("codigo.config._project_config_path", lambda: str(proj_cfg))
    monkeypatch.setattr("codigo.metricas.registrar", lambda *a, **kw: None)
    yield


# ---------------------------------------------------------------------------
# 1. Seletividade Documental e Tipos Prioritários
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "fixture_name,tipo_esperado",
    [
        ("cpf_comprovante.txt", "cpf / comprovante cadastral"),
        ("rg_identidade.txt", "rg / identidade"),
        ("certidao_nascimento.txt", "certidão de nascimento"),
        ("certidao_casamento.txt", "certidão de casamento"),
        ("certidao_obito.txt", "certidão de óbito"),
        ("historico_escolar.txt", "histórico escolar"),
        ("declaracao_matricula.txt", "declaração de matrícula"),
        ("boletim_notas.txt", "boletim"),
    ],
)
def test_seletividade_fixtures_prioritarios_reconhecidos(fixture_name, tipo_esperado, tmp_path):
    texto = _ler_fixture(fixture_name)
    det = document_classifier.classificar_documento_detalhado(
        texto,
        nome_arquivo=fixture_name,
        usar_ia_local=False,
        db_path=str(tmp_path / "iso.db"),
    )
    assert det["tipo"] == tipo_esperado
    assert det["reconhecido"] is True
    assert det["escopo"] == "prioritario"
    assert det["prioritario"] is True
    assert det["precisa_inspecao_alternativa"] is False


def test_seletividade_fora_escopo_e_ruido_com_nome_enganoso(tmp_path):
    db_iso = str(tmp_path / "iso.db")
    texto_fora = _ler_fixture("fora_escopo.txt")

    det_fora = document_classifier.classificar_documento_detalhado(
        texto_fora,
        nome_arquivo="historico_escolar.pdf",  # pista de nome enganosa
        usar_ia_local=False,
        db_path=db_iso,
    )
    assert det_fora["tipo"] == "documento não reconhecido"
    assert det_fora["reconhecido"] is False
    assert det_fora["escopo"] == "nao_reconhecido"
    assert det_fora["prioritario"] is False
    assert det_fora["precisa_inspecao_alternativa"] is True
    assert det_fora["macro_categoria"] == "Fora de Escopo / Não Reconhecido"
    assert document_classifier.obter_icone_tipo(det_fora["tipo"]) == "[NAO_REC]"

    # Texto curto / ruído (< 10 alfanuméricos) não pode ser promovido pelo nome do arquivo
    for ruido in ("", "   ", "abc 12", "### *** 99"):
        det_ruido = document_classifier.classificar_documento_detalhado(
            ruido,
            nome_arquivo="historico_escolar.pdf",
            usar_ia_local=False,
            db_path=db_iso,
        )
        assert det_ruido["tipo"] == "documento não reconhecido"
        assert det_ruido["reconhecido"] is False
        assert det_ruido["precisa_inspecao_alternativa"] is True


def test_seletividade_estrita_prioritarios_vs_secundarios(tmp_path):
    db_iso = str(tmp_path / "iso.db")
    texto_recibo = "RECIBO DE PAGAMENTO\nRecebi de João Exemplo a importância de R$ 250,00 referente a serviço prestado."

    det_normal = document_classifier.classificar_documento_detalhado(
        texto_recibo,
        usar_ia_local=False,
        apenas_prioritarios=False,
        db_path=db_iso,
    )
    assert det_normal["tipo"] == "recibo"
    assert det_normal["reconhecido"] is True
    assert det_normal["escopo"] == "secundario"
    assert det_normal["prioritario"] is False

    det_estrito = document_classifier.classificar_documento_detalhado(
        texto_recibo,
        usar_ia_local=False,
        apenas_prioritarios=True,
        db_path=db_iso,
    )
    assert det_estrito["tipo"] == "documento não reconhecido"
    assert det_estrito["reconhecido"] is False
    assert det_estrito["motivo_nao_reconhecido"] == "fora_dos_tipos_prioritarios"
    assert det_estrito["precisa_inspecao_alternativa"] is True


def test_padroes_cpf_antigo_e_certidoes_fuzzy(tmp_path):
    db_iso = str(tmp_path / "iso.db")

    cpf_antigo = (
        "CIC - CADASTRO DE PESSOA FISICA\n"
        "SECRETARIA DA RECEITA FEDERAL\n"
        "CPF: 529.982.247-25\n"
        "NOME: CARLOS MODELO TESTE"
    )
    det_cpf = document_classifier.classificar_documento_detalhado(cpf_antigo, usar_ia_local=False, db_path=db_iso)
    assert det_cpf["tipo"] == "cpf / comprovante cadastral"
    assert det_cpf["reconhecido"] is True

    nasc_ruido = "CARTORIO MODELO\nCERTIDAO DE NASCIM3NTO\nDATA DE NASCIMENTO POR EXTENSO"
    det_nasc = document_classifier.classificar_documento_detalhado(nasc_ruido, usar_ia_local=False, db_path=db_iso)
    assert det_nasc["tipo"] == "certidão de nascimento"
    assert det_nasc["reconhecido"] is True

    casam_ruido = "CARTORIO MODELO\nCERTIDAO DE CASAM3NTO\nCOMUNHAO PARCIAL DE BENS"
    det_casam = document_classifier.classificar_documento_detalhado(casam_ruido, usar_ia_local=False, db_path=db_iso)
    assert det_casam["tipo"] == "certidão de casamento"
    assert det_casam["reconhecido"] is True


# ---------------------------------------------------------------------------
# 2. KIE Civil & Escolar
# ---------------------------------------------------------------------------

def test_kie_regex_documentos_civis_completos(tmp_path):
    db_file = str(tmp_path / "kie_civis.db")

    res_cpf = kie.extrair_campos(_ler_fixture("cpf_comprovante.txt"), tipo="cpf / comprovante cadastral", db_path=db_file, usar_llm=False)
    assert res_cpf.campos["cpf"]["valor"] == "111.444.777-35"
    assert res_cpf.campos["cpf"]["valido"] is True
    assert res_cpf.campos["aluno_nome"]["valor"] == "Ana Clara Modelo Fictícia"
    assert res_cpf.precisa_revisao is False

    res_rg = kie.extrair_campos(_ler_fixture("rg_identidade.txt"), tipo="rg / identidade", db_path=db_file, usar_llm=False)
    assert res_rg.campos["aluno_nome"]["valor"] == "Bruno Henrique Exemplo Fictício"
    assert res_rg.extras_civis.get("rg") == "12.345.678-9"
    assert res_rg.extras_civis.get("orgao_emissor") == "SSP/MT"
    assert "Cidade Modelo" in res_rg.extras_civis.get("naturalidade", "")
    assert "Pai:" in res_rg.extras_civis.get("filiacao", "")
    assert "Mãe:" in res_rg.extras_civis.get("filiacao", "")

    res_nasc = kie.extrair_campos(_ler_fixture("certidao_nascimento.txt"), tipo="certidão de nascimento", db_path=db_file, usar_llm=False)
    assert res_nasc.campos["aluno_nome"]["valor"] == "Sofia Helena Modelo Fictícia"
    assert res_nasc.campos["data_nascimento"]["valor"] == "12/03/2010"
    assert "111111 01 55 2010" in res_nasc.extras_civis.get("matricula_cartorio", "")
    assert "Genitor:" in res_nasc.extras_civis.get("filiacao", "")

    res_cas = kie.extrair_campos(_ler_fixture("certidao_casamento.txt"), tipo="certidão de casamento", db_path=db_file, usar_llm=False)
    assert res_cas.campos["aluno_nome"]["valor"] == "Gabriel Augusto Exemplo Fictício"
    assert res_cas.extras_civis.get("regime_bens") == "Comunhão Parcial de Bens"
    assert "Camila Fernanda Modelo Fictícia" in res_cas.extras_civis.get("contraentes", "")

    res_ob = kie.extrair_campos(_ler_fixture("certidao_obito.txt"), tipo="certidão de óbito", db_path=db_file, usar_llm=False)
    assert res_ob.campos["aluno_nome"]["valor"] == "Vicente Alves Exemplo Fictício"
    assert res_ob.extras_civis.get("data_falecimento") == "19/07/2024"
    assert "Hospital Municipal Fictício" in res_ob.extras_civis.get("local_falecimento", "")
    assert "Causa clínica fictícia" in res_ob.extras_civis.get("causa_morte", "")


def test_kie_llm_civil_schema_ancoragem_extras_e_campos_criticos(tmp_path):
    texto_obito = _ler_fixture("certidao_obito.txt")
    db_file = str(tmp_path / "kie_llm_civil.db")

    prompt_civil = kie._montar_prompt_kie(texto_obito, tipo="certidão de óbito")
    assert "extras_civis" in prompt_civil
    assert "documento civil" in prompt_civil.lower()

    prompt_escolar = kie._montar_prompt_kie(_ler_fixture("historico_escolar.txt"), tipo="histórico escolar")
    assert "documento escolar" in prompt_escolar.lower()

    # 1) LLM retorna extras_civis ancorados e sem CPF em certidão antiga -> não penaliza ausência de CPF
    payload_ok = {
        "tipo_documento": "CERTIDÃO DE ÓBITO",
        "aluno_nome": "Vicente Alves Exemplo Fictício",
        "cpf": None,
        "data_nascimento": "03/02/1945",
        "instituicao": "CARTÓRIO FICTÍCIO DO 1º OFÍCIO DE REGISTRO CIVIL",
        "curso": None,
        "periodo_letivo": None,
        "data_emissao": "20/07/2024",
        "disciplinas": [],
        "extras_civis": {
            "data_falecimento": "19/07/2024",
            "causa_morte": "Causa clínica fictícia para teste automatizado",
        },
    }
    resp_ok = RespostaLLM(texto=json.dumps(payload_ok, ensure_ascii=False), provedor="ollama", modelo="qwen", status="ok")
    with patch("codigo.llm_router.completar", return_value=resp_ok):
        res_ok = kie.extrair_campos(texto_obito, tipo="certidão de óbito", doc_id=101, db_path=db_file)
    assert res_ok.precisa_revisao is False
    assert res_ok.score_confiabilidade >= 0.9

    # 2) LLM alucina um campo em extras_civis -> auditoria marca precisa_revisao=True
    payload_aluc = dict(payload_ok)
    payload_aluc["extras_civis"] = {
        "causa_morte": "Causa inventada que não está no texto",
    }
    resp_aluc = RespostaLLM(texto=json.dumps(payload_aluc, ensure_ascii=False), provedor="ollama", modelo="qwen", status="ok")
    with patch("codigo.llm_router.completar", return_value=resp_aluc):
        res_aluc = kie.extrair_campos(texto_obito, tipo="certidão de óbito", doc_id=102, db_path=db_file)
    assert res_aluc.precisa_revisao is True
    assert any("não ancorado" in a for a in res_aluc.alertas_auditoria)


# ---------------------------------------------------------------------------
# 3. Fallback Multi-Motor Blindado contra Loops, Orçamento e Crashes
# ---------------------------------------------------------------------------

class _MotorMock(MotorOCR):
    def __init__(self, nome: str, disponivel_flag: bool = True, texto: str = "", conf: float = 90.0, erro: Exception | None = None):
        self.nome = nome
        self._disponivel = disponivel_flag
        self._texto = texto
        self._conf = conf
        self._erro = erro
        self.chamadas_reconhecer = 0

    def disponivel(self) -> bool:
        return self._disponivel

    def reconhecer(self, img: Image.Image) -> ResultadoMotor:
        self.chamadas_reconhecer += 1
        if self._erro is not None:
            raise self._erro
        return ResultadoMotor(
            texto=self._texto,
            confianca=self._conf,
            tempo_ms=15.0,
            tempo_carga_ms=0.0,
            palavras=[{"texto": p, "conf": self._conf, "bbox": [0, 0, 10, 10]} for p in self._texto.split()],
        )


def test_fallback_multimotor_aciona_visao_e_previne_loops(tmp_path, monkeypatch):
    img_path = tmp_path / "doc_dificil.png"
    Image.new("RGB", (600, 400), color="white").save(img_path)

    # Tesseract primário devolve texto curto e não reconhecido -> aciona inspeção alternativa
    res_tess_ruim = ocr_funcoes.ResultadoOCR(
        texto="xx yy 123 texto ilegivel sem classe",
        confianca_ocr=42.0,
        tempos_ms={"ocr": 20.0},
        diagnostico={"motor": "tesseract"},
    )
    monkeypatch.setattr(ocr_funcoes, "_executar_tesseract", lambda *a, **kw: (res_tess_ruim, []))

    motor_visao = _MotorMock(
        "ollama_vision",
        disponivel_flag=True,
        texto=_ler_fixture("certidao_obito.txt"),
        conf=92.0,
    )
    motor_easy = _MotorMock("easyocr", disponivel_flag=True, texto="IGNORADO APOS CONVERGENCIA", conf=85.0)
    motor_tess_mock = _MotorMock("tesseract", disponivel_flag=True)

    motores_fake = {
        "tesseract": motor_tess_mock,
        "ollama_vision": motor_visao,
        "easyocr": motor_easy,
        "paddleocr": _MotorMock("paddleocr", disponivel_flag=False),
    }
    monkeypatch.setattr("codigo.ocr_engines.MOTORES", motores_fake)

    # Cadeia configurada com duplicatas propositais para testar guarda contra ciclo A->B->A
    from codigo.config import load_config, save_config
    cfg = load_config() or {}
    cfg["cadeia_motores_fallback"] = ["tesseract", "ollama_vision", "tesseract", "ollama_vision", "easyocr"]
    save_config(cfg)

    res = ocr_funcoes.processar_imagem_completo(str(img_path), motor="tesseract", colaborar_ia=False)
    assert res is not None
    assert "CERTIDÃO DE ÓBITO" in res.texto
    assert res.diagnostico["motor"] == "ollama_vision"
    assert res.diagnostico["inspecao_alternativa_acionada"] is True
    assert res.diagnostico["classificacao"]["reconhecido"] is True
    assert motor_visao.chamadas_reconhecer == 1
    assert motor_easy.chamadas_reconhecer == 0  # convergiu antes
    assert res.diagnostico["motores_tentados"] == ["tesseract", "ollama_vision"]


def test_fallback_multimotor_respeita_max_tentativas_e_isolar_crashes(tmp_path, monkeypatch):
    img_path = tmp_path / "doc_crash.png"
    Image.new("RGB", (500, 300), color="white").save(img_path)

    # Motor primário (tesseract) crasha com exceção
    def _tess_crash(*a, **kw):
        raise RuntimeError("Falha simulada no Tesseract")

    monkeypatch.setattr(ocr_funcoes, "_executar_tesseract", _tess_crash)

    motor_v = _MotorMock("ollama_vision", disponivel_flag=True, erro=TimeoutError("Timeout Ollama"))
    motor_e = _MotorMock("easyocr", disponivel_flag=True, texto="texto curto ruim", conf=40.0)
    motor_p = _MotorMock("paddleocr", disponivel_flag=True, texto=_ler_fixture("rg_identidade.txt"), conf=90.0)
    motor_t = _MotorMock("tesseract", disponivel_flag=True)

    motores_fake = {
        "tesseract": motor_t,
        "ollama_vision": motor_v,
        "easyocr": motor_e,
        "paddleocr": motor_p,
    }
    monkeypatch.setattr("codigo.ocr_engines.MOTORES", motores_fake)

    from codigo.config import load_config, save_config
    cfg = load_config() or {}
    cfg["cadeia_motores_fallback"] = ["ollama_vision", "easyocr", "paddleocr", "tesseract"]
    save_config(cfg)

    # MAX_TENTATIVAS_MOTOR = 3 -> tesseract (1, crash), ollama_vision (2, crash), easyocr (3, texto curto)
    # paddleocr (4ª tentativa) deve ser barrado pelo MAX_TENTATIVAS_MOTOR=3
    res = ocr_funcoes.processar_imagem_completo(str(img_path), motor="tesseract", colaborar_ia=False)
    assert res is not None
    assert res.texto == "texto curto ruim"
    assert motor_v.chamadas_reconhecer == 1
    assert motor_e.chamadas_reconhecer == 1
    assert motor_p.chamadas_reconhecer == 0
    assert any(t.get("status") == "interrompido_limite_tentativas" for t in res.diagnostico["fallback_motores"]["tentativas"])


def test_fallback_multimotor_respeita_orcamento_tempo(tmp_path, monkeypatch):
    img_path = tmp_path / "doc_lento.png"
    Image.new("RGB", (500, 300), color="white").save(img_path)

    res_tess_fraco = ocr_funcoes.ResultadoOCR(texto="ruido curto", confianca_ocr=30.0, tempos_ms={"ocr": 10.0}, diagnostico={})
    monkeypatch.setattr(ocr_funcoes, "_executar_tesseract", lambda *a, **kw: (res_tess_fraco, []))

    motor_v = _MotorMock("ollama_vision", disponivel_flag=True, texto="RG\nCARTEIRA DE IDENTIDADE", conf=92.0)
    monkeypatch.setattr("codigo.ocr_engines.MOTORES", {"tesseract": _MotorMock("tesseract"), "ollama_vision": motor_v})

    from codigo.config import load_config, save_config
    cfg = load_config() or {}
    cfg["ocr_multi_motor_max_s"] = 1.0
    cfg["cadeia_motores_fallback"] = ["ollama_vision"]
    save_config(cfg)

    # Simular avanço de relógio de parede acima do orçamento (1.0s) após o motor primário
    valores_tempo = iter([100.0, 102.5, 102.6, 102.7])
    monkeypatch.setattr(ocr_funcoes.time, "perf_counter", lambda: next(valores_tempo, 103.0))

    res = ocr_funcoes.processar_imagem_completo(str(img_path), motor="tesseract", colaborar_ia=False)
    assert res is not None
    assert motor_v.chamadas_reconhecer == 0
    assert any(t.get("status") == "interrompido_orcamento_tempo" for t in res.diagnostico["fallback_motores"]["tentativas"])


def test_motor_ollama_vision_cache_modelo_entre_disponivel_e_reconhecer(monkeypatch):
    import httpx

    motor = ocr_engines.MotorOllamaVision()
    chamadas_tags = {"n": 0}

    def _fake_get(url, timeout=None, **kw):
        chamadas_tags["n"] += 1
        r = MagicMock()
        r.status_code = 200
        r.json.return_value = {"models": [{"name": "qwen2.5vl:3b"}]}
        return r

    def _fake_post(url, json=None, timeout=None, **kw):
        r = MagicMock()
        r.status_code = 200
        r.raise_for_status.return_value = None
        r.json.return_value = {"message": {"content": "CARTEIRA DE IDENTIDADE\nNOME: TESTE"}}
        return r

    monkeypatch.setattr(httpx, "get", _fake_get)
    monkeypatch.setattr(httpx, "post", _fake_post)

    assert motor.disponivel() is True
    res = motor.reconhecer(Image.new("RGB", (200, 100), color="white"))
    assert "CARTEIRA DE IDENTIDADE" in res.texto
    # Reutilizou cache de 30s -> /api/tags consultado apenas 1 vez!
    assert chamadas_tags["n"] == 1


# ---------------------------------------------------------------------------
# 4. LLM Router: Guarda contra Provedor Duplicado & Privacidade R5
# ---------------------------------------------------------------------------

def test_llm_router_nao_repete_provedor_duplicado_na_cadeia(monkeypatch):
    from codigo.config import load_config, save_config

    cfg = load_config() or {}
    cfg["modo_privado"] = True
    cfg["cadeia_llm"] = ["ollama", "ollama", "ollama"]
    save_config(cfg)

    chamadas = {"disp": 0, "chat": 0}

    def _fake_disp():
        chamadas["disp"] += 1
        return True

    def _fake_chat(*a, **kw):
        chamadas["chat"] += 1
        raise RuntimeError("falha simulada")

    with patch.object(PROVEDORES_REGISTRY["ollama"], "disponivel", side_effect=_fake_disp), \
         patch.object(PROVEDORES_REGISTRY["ollama"], "chat", side_effect=_fake_chat):
        res = llm_router.completar("teste", sensivel=True)

    assert res.status == "bloqueado_privacidade"
    assert chamadas["disp"] == 1
    assert chamadas["chat"] == 1
    assert res.fallback_de == ["ollama"]


def test_criar_imagem_teste_sem_dados_reais(tmp_path, monkeypatch):
    monkeypatch.setattr("codigo.ocr_funcoes.os.path.abspath", lambda p: str(tmp_path / "codigo" / "ocr_funcoes.py"))
    # Verificar diretamente no texto gerado pela função sem sujar pasta imagens/ da raiz
    import inspect
    src = inspect.getsource(ocr_funcoes.criar_imagem_teste)
    assert "529.982.247-25" in src
    assert "DOCUMENTO FICTICIO PARA TESTE" in src
    assert "987.654.321-00" not in src
    assert "Maria Oliveira Santos" not in src
