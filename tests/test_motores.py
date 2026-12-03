"""Testes unitários para motores de OCR (A2) e verificação de confiabilidade (A5)."""
from __future__ import annotations

from codigo import ocr_engines, verificacao


def test_motores_registrados_e_disponibilidade():
    assert "tesseract" in ocr_engines.MOTORES
    assert "ollama_vision" in ocr_engines.MOTORES
    assert "easyocr" in ocr_engines.MOTORES
    assert "paddleocr" in ocr_engines.MOTORES

    disponiveis = ocr_engines.listar_disponiveis()
    assert isinstance(disponiveis, list)
    # Motores ausentes não devem quebrar disponivel()
    for motor in ocr_engines.MOTORES.values():
        assert isinstance(motor.disponivel(), bool)


def test_motor_ollama_vision_disponibilidade_e_reconhecimento(monkeypatch):
    import json
    from unittest.mock import MagicMock
    from PIL import Image
    import httpx

    motor = ocr_engines.MotorOllamaVision()

    # 1) Apenas modelo textual -> disponivel() deve retornar False
    resp_sem_visao = MagicMock()
    resp_sem_visao.status_code = 200
    resp_sem_visao.json.return_value = {"models": [{"name": "qwen2.5:3b"}]}
    monkeypatch.setattr(httpx, "get", lambda *a, **kw: resp_sem_visao)
    assert motor.disponivel() is False

    # 2) Modelo de visao instalado -> disponivel() retorna True
    resp_com_visao = MagicMock()
    resp_com_visao.status_code = 200
    resp_com_visao.json.return_value = {"models": [{"name": "qwen2.5vl:3b"}]}
    monkeypatch.setattr(httpx, "get", lambda *a, **kw: resp_com_visao)
    assert motor.disponivel() is True

    # 2b) Modelo multimodal qwen3.5 instalado -> disponivel() retorna True
    resp_qwen35 = MagicMock()
    resp_qwen35.status_code = 200
    resp_qwen35.json.return_value = {"models": [{"name": "qwen3.5:4b"}]}
    monkeypatch.setattr(httpx, "get", lambda *a, **kw: resp_qwen35)
    assert motor.disponivel() is True

    # 3) Erro de rede -> disponivel() retorna False sem levantar excecao
    def _falha_rede(*a, **kw):
        raise RuntimeError("Conexao recusada")

    monkeypatch.setattr(httpx, "get", _falha_rede)
    assert motor.disponivel() is False

    # 4) Reconhecimento completo com HTTP mockado
    monkeypatch.setattr(httpx, "get", lambda *a, **kw: resp_com_visao)
    captura_post = {}

    def _fake_post(url, json=None, timeout=None, **kw):
        captura_post["url"] = url
        captura_post["payload"] = json
        resp_p = MagicMock()
        resp_p.status_code = 200
        resp_p.raise_for_status.return_value = None
        resp_p.json.return_value = {
            "message": {"content": "DECLARACAO DE MATRICULA\nAluno: Carlos Teste"}
        }
        return resp_p

    monkeypatch.setattr(httpx, "post", _fake_post)
    img = Image.new("RGB", (400, 200), color=(255, 255, 255))
    res = motor.reconhecer(img)

    assert "DECLARACAO DE MATRICULA" in res.texto
    assert res.confianca == 92.0
    assert captura_post["url"].endswith("/api/chat")
    assert captura_post["payload"]["model"] == "qwen2.5vl:3b"
    assert len(captura_post["payload"]["messages"][0]["images"]) == 1


def test_verificacao_texto_limpo_com_palavras_conf():
    texto = (
        "UNIVERSIDADE DO ESTADO DE MATO GROSSO\n"
        "Declaração de Matrícula\n"
        "Aluno: João da Silva\n"
        "Período Letivo: 2024/1"
    )
    palavras = [
        {"texto": "UNIVERSIDADE", "conf": 95.0},
        {"texto": "Declaração", "conf": 92.0},
        {"texto": "Aluno:", "conf": 88.0},
        {"texto": "2024/1", "conf": 90.0},
    ]

    res = verificacao.avaliar(texto, palavras_confianca=palavras)
    assert res["score"] >= 0.85
    assert res["pct_palavras_baixa_conf"] == 0.0
    assert res["linhas_suspeitas"] == []
    assert res["precisa_revisao"] is False


def test_verificacao_detecta_linhas_suspeitas_e_baixa_conf():
    texto = (
        "Histórico Escolar\n"
        "### @@@ *** $$$ %%% ---===\n"
        "xkcdqwert zxcvbnm qqqqqq\n"
        "Nota Final: 8.5"
    )
    palavras = [
        {"texto": "Histórico", "conf": 90.0},
        {"texto": "###", "conf": 20.0},
        {"texto": "xkcdqwert", "conf": 35.0},
        {"texto": "8.5", "conf": 85.0},
    ]

    res = verificacao.avaliar(texto, palavras_confianca=palavras)
    assert res["score"] < 0.75
    assert res["pct_palavras_baixa_conf"] == 50.0
    assert len(res["linhas_suspeitas"]) >= 2
    assert res["precisa_revisao"] is True


def test_verificacao_texto_vazio():
    res = verificacao.avaliar("")
    assert res["score"] == 0.0
    assert res["precisa_revisao"] is True


def test_guardiao_fidelidade_rejeita_alteracao_de_numeros_ou_reescrita():
    # Correção óptica legítima de caractere deve ser aceita
    assert verificacao._linha_fiel_ao_original(
        "Diretora do Instituto de kdentificacho",
        "Diretora do Instituto de Identificação",
    ) is True

    # Qualquer alteração em dígitos de CPF/data deve ser bloqueada
    assert verificacao._linha_fiel_ao_original(
        "CPF: 050.393.461-58",
        "CPF: 050.393.461-99",
    ) is False

    # Reescrita/invenção longa deve ser bloqueada
    assert verificacao._linha_fiel_ao_original(
        "Secretaria Municipal",
        "Secretaria Municipal de Administração e Finanças do Estado",
    ) is False


def test_pre_analise_imagem_perfis():
    import numpy as np
    from codigo.preprocessamento import pre_analisar_imagem

    # Imagem limpa branca com texto escuro simulado
    limpa = np.full((600, 800, 3), 245, dtype=np.uint8)
    limpa[100:110, 100:700] = 15
    limpa[150:160, 100:650] = 15
    info_limpa = pre_analisar_imagem(limpa)
    assert "perfil" in info_limpa
    assert "nitidez" in info_limpa

    # Imagem colorida saturada (simulando documento plástico verde/colorido)
    colorida = np.zeros((400, 600, 3), dtype=np.uint8)
    colorida[:, :] = (120, 185, 110)
    info_col = pre_analisar_imagem(colorida)
    assert info_col["perfil"] == "documento_texturizado"


def test_auto_rotacao_180_documento_curto_onde_osd_falha(tmp_path):
    from PIL import Image, ImageDraw, ImageFont
    from codigo.ocr_funcoes import processar_imagem_completo

    # Cria imagem curta tipo cartão (poucas palavras: OSD falha, mas plausibilidade detecta 180°)
    img = Image.new("RGB", (900, 360), color=(248, 248, 248))
    draw = ImageDraw.Draw(img)
    fonte = None
    for fp in (r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\calibri.ttf"):
        try:
            fonte = ImageFont.truetype(fp, 34)
            break
        except Exception:
            pass
    if fonte is None:
        fonte = ImageFont.load_default()

    draw.text((50, 60), "SECRETARIA DE SEGURANCA PUBLICA", fill="black", font=fonte)
    draw.text((50, 130), "CARTEIRA DE IDENTIDADE", fill="black", font=fonte)
    draw.text((50, 200), "DATA DE NASCIMENTO: 15/04/1992", fill="black", font=fonte)

    # Salva DE CABEÇA PARA BAIXO (180 graus)
    caminho_180 = tmp_path / "cartao_rg_invertido_180.png"
    img.rotate(180, expand=True).save(caminho_180, "PNG")

    res = processar_imagem_completo(str(caminho_180))
    assert res is not None
    texto_up = res.texto.upper()
    assert "SEGURANCA" in texto_up or "IDENTIDADE" in texto_up
    assert "15/04/1992" in texto_up


def test_verificacao_detecta_corrupcao_alfanumerica_e_revisao_contextual(monkeypatch):
    texto_corrompido = (
        "CARTEIRA NACIONAL DE HABILITACAO\n"
        "1UDUGERTO VAUdA C4RTEIRA"
    )
    av = verificacao.avaliar(texto_corrompido, registrar_metrica=False)
    assert av["precisa_revisao"] is True
    assert av["integridade_status"] in ("MEDIA", "BAIXA")
    assert len(av["linhas_suspeitas"]) >= 1

    # Simular LLM local corrigindo apenas a linha suspeita preservando contexto
    from unittest.mock import MagicMock
    import json

    fake_resp = MagicMock()
    fake_resp.status = "ok"
    fake_resp.provedor = "ollama"
    fake_resp.texto = json.dumps({"2": "LUDGERO VALIDA CARTEIRA"})

    # Testar tambem bloqueio quando o Guardiao detecta alteracao de digitos
    fake_resp_bad = MagicMock()
    fake_resp_bad.status = "ok"
    fake_resp_bad.provedor = "ollama"
    fake_resp_bad.texto = json.dumps({"2": "9UDUGERTO VALIDA CARTEIRA"})

    monkeypatch.setattr("codigo.llm_router.completar", lambda *a, **kw: fake_resp_bad)
    txt_prot, info_prot = verificacao.revisar_linhas_com_ia(texto_corrompido, av["linhas_suspeitas"])
    assert info_prot["rejeitadas_guardiao"] >= 1
    assert "1UDUGERTO" in txt_prot


def test_pdf_escaneado_aciona_fallback_ocr(tmp_path, monkeypatch):
    import fitz
    from PIL import Image, ImageDraw
    from codigo import pdf_tools

    # Cria PDF contendo apenas imagem (sem camada de texto digital)
    img = Image.new("RGB", (900, 260), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((40, 80), "DECLARACAO DE MATRICULA ESCOLAR TESTE 2026", fill=(0, 0, 0))
    img_path = tmp_path / "pagina_scan.png"
    img.save(img_path)

    pdf_path = tmp_path / "scan_sem_texto.pdf"
    doc = fitz.open()
    page = doc.new_page(width=900, height=260)
    page.insert_image(page.rect, filename=str(img_path))
    doc.save(str(pdf_path))
    doc.close()

    # Garante que fallback OCR foi acionado via _ocr_pagina_fitz
    chamado = {"ok": False}

    def _fake_ocr_pagina(fitz_page, dpi=200):
        chamado["ok"] = True
        return "DECLARACAO DE MATRICULA ESCOLAR TESTE 2026"

    monkeypatch.setattr(pdf_tools, "_ocr_pagina_fitz", _fake_ocr_pagina)
    extraido = pdf_tools.extract_pdf_text(str(pdf_path))
    assert chamado["ok"] is True
    assert "[p.1]" in extraido
    assert "DECLARACAO DE MATRICULA" in extraido


def test_osd_ignora_rotacao_baixa_confianca(monkeypatch):
    import numpy as np
    from codigo import preprocessamento

    img = np.full((200, 200), 255, dtype=np.uint8)
    monkeypatch.setattr(
        "pytesseract.image_to_osd",
        lambda *a, **kw: {"rotate": 180, "orientation_conf": 0.45},
    )
    out, rot = preprocessamento.corrigir_rotacao_osd(img)
    assert rot == 0
    assert out.shape == img.shape


def test_timeout_em_canal_continuo_salta_para_binaria(tmp_path, monkeypatch):
    from PIL import Image
    from codigo import ocr_funcoes

    img = Image.new("RGB", (600, 400), color=(200, 220, 200))
    caminho = tmp_path / "textura_lenta.jpg"
    img.save(caminho)

    monkeypatch.setattr(
        "codigo.preprocessamento.preprocessar_para_ocr",
        lambda *a, **kw: {
            "binaria": img.convert("L"),
            "cinza_normalizada": img.convert("L"),
            "adaptativa": img.convert("L"),
            "max_rgb": img.convert("L"),
            "bilateral_clahe": img.convert("L"),
            "rgb_original": img,
            "info": {"pre_analise": {"perfil": "documento_texturizado"}, "tempos_ms": {}},
        },
    )

    chamadas = []

    def _fake_ocr(im, cfg="--oem 3 --psm 3 -l por+eng", timeout=15):
        chamadas.append(len(chamadas))
        if len(chamadas) == 1:
            raise RuntimeError("Tesseract process timeout")
        return "SECRETARIA DE SEGURANCA PUBLICA\nCARTEIRA DE IDENTIDADE\nNOME: TESTE SILVA", 88.0, []

    monkeypatch.setattr(ocr_funcoes, "_ocr_com_dados", _fake_ocr)
    res = ocr_funcoes.processar_imagem_completo(str(caminho), colaborar_ia=False)
    assert res is not None
    assert "binaria" in res.diagnostico["candidato_escolhido"]
    assert "CARTEIRA DE IDENTIDADE" in res.texto
    # Garante que nao tentou outros canais continuos apos timeout no primeiro (max_rgb -> binaria = 2 chamadas)
    assert len(chamadas) == 2


def test_resgate_multi_psm_em_leitura_curta_ou_baixa_confianca(tmp_path, monkeypatch):
    from PIL import Image
    from codigo import ocr_funcoes

    img = Image.new("RGB", (600, 400), color=(240, 240, 240))
    caminho = tmp_path / "certidao_esparsa.jpg"
    img.save(caminho)

    monkeypatch.setattr(
        "codigo.preprocessamento.preprocessar_para_ocr",
        lambda *a, **kw: {
            "binaria": img.convert("L"),
            "cinza_normalizada": img.convert("L"),
            "adaptativa": None,
            "max_rgb": None,
            "bilateral_clahe": None,
            "rgb_original": None,
            "info": {"pre_analise": {"perfil": "scan_limpo"}, "tempos_ms": {}},
        },
    )

    def _fake_ocr(im, cfg="--oem 3 --psm 3 -l por+eng", timeout=15):
        if "--psm 11" in cfg:
            return (
                "CERTIDAO DE OBITO\nCARTORIO DO REGISTRO CIVIL\nLIVRO 10 FOLHA 22 TERMO 999 MATO GROSSO",
                55.0,
                [],
            )
        return "CERTIDAO", 38.0, []

    monkeypatch.setattr(ocr_funcoes, "_ocr_com_dados", _fake_ocr)
    res = ocr_funcoes.processar_imagem_completo(str(caminho), colaborar_ia=False)
    assert res is not None
    assert "psm11" in res.diagnostico["candidato_escolhido"]
    assert "CARTORIO DO REGISTRO CIVIL" in res.texto
