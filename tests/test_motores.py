"""Testes unitários para motores de OCR (A2) e verificação de confiabilidade (A5)."""
from __future__ import annotations

from codigo import ocr_engines, verificacao


def test_motores_registrados_e_disponibilidade():
    assert "tesseract" in ocr_engines.MOTORES
    assert "easyocr" in ocr_engines.MOTORES
    assert "paddleocr" in ocr_engines.MOTORES

    disponiveis = ocr_engines.listar_disponiveis()
    assert isinstance(disponiveis, list)
    # Motores ausentes não devem quebrar disponivel()
    for motor in ocr_engines.MOTORES.values():
        assert isinstance(motor.disponivel(), bool)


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
