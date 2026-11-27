"""Gerador de dataset sintético de fotos de documentos tiradas com celular.

Gera variações realistas (perspectiva, sombras, mesa de fundo, rotação,
ruído e compressão JPEG) a partir de páginas limpas, preservando o gabarito.
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path
from typing import List, Optional, Tuple

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

# Garantir importações do projeto
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

EXTENSOES_IMAGEM = {".png", ".jpg", ".jpeg", ".bmp", ".tiff"}


# -------------------------------------------------------- Geração de fundo (mesa)
def gerar_fundo_mesa(
    largura: int, altura: int, rng: np.random.Generator
) -> np.ndarray:
    """Gera uma textura de mesa sintética (madeira, fórmica, granito ou tecido)."""
    tipo_mesa = rng.choice(["madeira", "granito", "azul_escuro", "cinza_claro"])

    if tipo_mesa == "madeira":
        # Tons de madeira (marrom / ocre)
        cor_base = np.array(
            [rng.integers(20, 50), rng.integers(50, 90), rng.integers(90, 150)],
            dtype=np.float32,
        )
        fundo = np.full((altura, largura, 3), cor_base, dtype=np.float32)
        # Veios horizontais de madeira
        linhas = rng.normal(0, 15, (altura, 1, 3)).astype(np.float32)
        linhas_suaves = cv2.GaussianBlur(linhas, (1, 31), 0)
        fundo += linhas_suaves

    elif tipo_mesa == "granito":
        # Tons de cinza escuro com granulação
        base = float(rng.integers(40, 80))
        fundo = np.full((altura, largura, 3), base, dtype=np.float32)
        grao = rng.normal(0, 18, (altura, largura, 3)).astype(np.float32)
        fundo += grao

    elif tipo_mesa == "azul_escuro":
        # Toalha ou superfície azulada
        cor_base = np.array([rng.integers(80, 140), rng.integers(30, 60), rng.integers(20, 40)], dtype=np.float32)
        fundo = np.full((altura, largura, 3), cor_base, dtype=np.float32)

    else:
        # Fórmica cinza / bege clara
        base = float(rng.integers(170, 215))
        fundo = np.full((altura, largura, 3), (base, base + 5, base + 2), dtype=np.float32)

    # Gradiente suave de iluminação ambiente sobre a mesa
    grad_x = np.linspace(rng.uniform(0.85, 0.95), rng.uniform(1.05, 1.15), largura)
    grad_y = np.linspace(rng.uniform(0.85, 0.95), rng.uniform(1.05, 1.15), altura)
    mapa_luz = np.outer(grad_y, grad_x)[:, :, np.newaxis]
    fundo = np.clip(fundo * mapa_luz, 0, 255).astype(np.uint8)
    return fundo


# ---------------------------------------------------- Distorções do documento
def aplicar_perspectiva_e_fundo(
    doc_bgr: np.ndarray, rng: np.random.Generator
) -> np.ndarray:
    """Insere a folha sobre a mesa aplicando transformação de perspectiva."""
    dh, dw = doc_bgr.shape[:2]

    # Dimensões da mesa (canvas maior que a folha)
    escala_canvas = rng.uniform(1.25, 1.45)
    cw = int(dw * escala_canvas)
    ch = int(dh * escala_canvas)

    fundo = gerar_fundo_mesa(cw, ch, rng)

    # Margem central
    pad_x = (cw - dw) // 2
    pad_y = (ch - dh) // 2

    # Cantos originais da folha
    pts_orig = np.array(
        [[0, 0], [dw - 1, 0], [dw - 1, dh - 1], [0, dh - 1]],
        dtype=np.float32,
    )

    # Deslocamento aleatório dos cantos de até ~12% (simula perspectiva de foto inclinada)
    disp_max_x = int(dw * 0.12)
    disp_max_y = int(dh * 0.12)

    tl = [pad_x + rng.integers(-disp_max_x // 2, disp_max_x), pad_y + rng.integers(-disp_max_y // 2, disp_max_y)]
    tr = [pad_x + dw + rng.integers(-disp_max_x, disp_max_x // 2), pad_y + rng.integers(-disp_max_y // 2, disp_max_y)]
    br = [pad_x + dw + rng.integers(-disp_max_x, disp_max_x // 2), pad_y + dh + rng.integers(-disp_max_y, disp_max_y // 2)]
    bl = [pad_x + rng.integers(-disp_max_x // 2, disp_max_x), pad_y + dh + rng.integers(-disp_max_y, disp_max_y // 2)]

    pts_dest = np.array([tl, tr, br, bl], dtype=np.float32)

    # Matriz de perspectiva
    m_persp = cv2.getPerspectiveTransform(pts_orig, pts_dest)

    # Projetar a folha
    folha_warp = cv2.warpPerspective(doc_bgr, m_persp, (cw, ch), flags=cv2.INTER_CUBIC)

    # Criar máscara da folha projetada
    mascara = np.zeros((dh, dw), dtype=np.uint8)
    mascara[:] = 255
    mascara_warp = cv2.warpPerspective(mascara, m_persp, (cw, ch), flags=cv2.INTER_NEAREST)

    # Sombra suave sob a folha
    sombra_mask = cv2.dilate(mascara_warp, cv2.getStructuringElement(cv2.MORPH_RECT, (21, 21)), iterations=1)
    sombra_mask = cv2.GaussianBlur(sombra_mask, (31, 31), 0)
    fundo_float = fundo.astype(np.float32)
    fator_sombra = 1.0 - (sombra_mask.astype(np.float32) / 255.0) * 0.35
    fundo_float = fundo_float * fator_sombra[:, :, np.newaxis]
    fundo = np.clip(fundo_float, 0, 255).astype(np.uint8)

    # Combinar folha projetada com a mesa
    mask_3c = (mascara_warp > 0)[:, :, np.newaxis]
    composta = np.where(mask_3c, folha_warp, fundo)

    return composta


def aplicar_rotacao_aleatoria(
    img: np.ndarray, rng: np.random.Generator
) -> np.ndarray:
    """Aplica inclinação de celular (-15° a +15°) e opcionalmente rotação ortogonal."""
    # Inclinação fina de segurar o celular torto (-15 a 15 graus)
    ang_fino = float(rng.uniform(-15.0, 15.0))

    # Chance de rotação de 90°, 180° ou 270° (celular na horizontal ou de cabeça para baixo)
    ang_ortogonal = 0
    if rng.random() < 0.25:
        ang_ortogonal = int(rng.choice([90, 180, 270]))

    ang_total = ang_fino + ang_ortogonal

    h, w = img.shape[:2]
    cx, cy = w / 2.0, h / 2.0
    m = cv2.getRotationMatrix2D((cx, cy), ang_total, 1.0)

    # Calcular nova caixa delimitadora para não cortar cantos
    cos = np.abs(m[0, 0])
    sin = np.abs(m[0, 1])
    novo_w = int((h * sin) + (w * cos))
    novo_h = int((h * cos) + (w * sin))

    m[0, 2] += (novo_w / 2.0) - cx
    m[1, 2] += (novo_h / 2.0) - cy

    # Cor de borda neutra baseada na média das bordas
    cor_borda = [int(img[0, 0, c]) for c in range(3)]

    rotacionada = cv2.warpAffine(
        img,
        m,
        (novo_w, novo_h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=cor_borda,
    )
    return rotacionada


def aplicar_degrade_iluminacao(
    img: np.ndarray, rng: np.random.Generator
) -> np.ndarray:
    """Aplica gradiente de iluminação ou sombra diagonal típica de celular."""
    h, w = img.shape[:2]

    # Escolher direção do gradiente (horizontal, vertical ou diagonal)
    angulo_rad = rng.uniform(0, 2 * np.pi)
    x = np.linspace(-1, 1, w)
    y = np.linspace(-1, 1, h)
    xx, yy = np.meshgrid(x, y)

    projecao = xx * np.cos(angulo_rad) + yy * np.sin(angulo_rad)
    projecao = (projecao - projecao.min()) / (projecao.max() - projecao.min() + 1e-6)

    # Variação de brilho entre 0.50 (sombra) e 1.25 (ponto de luz)
    fator_min = rng.uniform(0.50, 0.70)
    fator_max = rng.uniform(1.10, 1.30)
    mapa = fator_min + projecao * (fator_max - fator_min)

    img_float = img.astype(np.float32) * mapa[:, :, np.newaxis]
    return np.clip(img_float, 0, 255).astype(np.uint8)


def aplicar_ruido_e_desfoque(
    img: np.ndarray, rng: np.random.Generator
) -> np.ndarray:
    """Adiciona ruído gaussiano do sensor da câmera e leve desfoque óptico."""
    resultado = img.copy()

    # Desfoque leve (movimento da mão ou foco imperfeito)
    if rng.random() < 0.70:
        ksize = int(rng.choice([3, 5]))
        resultado = cv2.GaussianBlur(resultado, (ksize, ksize), rng.uniform(0.4, 0.9))

    # Ruído gaussiano do sensor
    sigma = float(rng.uniform(4.0, 12.0))
    ruido = rng.normal(0, sigma, resultado.shape).astype(np.float32)
    resultado = np.clip(resultado.astype(np.float32) + ruido, 0, 255).astype(np.uint8)

    return resultado


def salvar_jpeg_comprimido(
    caminho_saida: Path, img: np.ndarray, rng: np.random.Generator
) -> None:
    """Salva a imagem como JPEG com qualidade comprimida entre 40 e 85."""
    qualidade = int(rng.integers(40, 86))
    sucesso, buffer = cv2.imencode(
        ".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, qualidade]
    )
    if sucesso:
        buffer.tofile(str(caminho_saida))
    else:
        # Fallback
        cv2.imwrite(str(caminho_saida), img)


# -------------------------------------------------- Geração de páginas sintéticas
def criar_pagina_limpa_exemplo(caminho_img: Path, caminho_txt: Path, tipo: str) -> None:
    """Gera uma página impressa limpa sintética sem dados pessoais reais."""
    largura, altura = 1600, 2200
    img = Image.new("RGB", (largura, altura), color="white")
    draw = ImageDraw.Draw(img)

    # Tentar carregar fonte do sistema
    fonte_titulo = None
    fonte_corpo = None
    fontes_candidatas = [
        r"C:\Windows\Fonts\arial.ttf",
        r"C:\Windows\Fonts\calibri.ttf",
        r"C:\Windows\Fonts\segoeui.ttf",
        "arial.ttf",
    ]
    for fc in fontes_candidatas:
        try:
            fonte_titulo = ImageFont.truetype(fc, 44)
            fonte_corpo = ImageFont.truetype(fc, 30)
            break
        except Exception:
            continue

    if fonte_titulo is None:
        fonte_titulo = ImageFont.load_default()
        fonte_corpo = ImageFont.load_default()

    if tipo == "declaracao":
        titulo = "DECLARAÇÃO DE MATRÍCULA ACADÊMICA"
        linhas_corpo = [
            "UNIVERSIDADE NACIONAL DE TECNOLOGIA E CIÊNCIAS",
            "DEPARTAMENTO DE REGISTRO E CONTROLE ACADÊMICO",
            "",
            "Declaramos para os devidos fins que o aluno fictício cadastrado sob",
            "a matrícula número 2026-987654 encontra-se regularmente matriculado",
            "no Curso Superior de Ciência da Computação, cursando o oitavo semestre.",
            "",
            "Esta declaração possui validade de noventa dias a contar da data de sua",
            "emissão pelo sistema institucional de controle acadêmico.",
            "",
            "Código de Autenticação Digital: UNTC-2026-F98A-331B",
            "Data de Emissão: 15 de março de 2026",
            "Cidade: Cuiabá - Estado de Mato Grosso",
        ]
    elif tipo == "recibo":
        titulo = "RECIBO DE PRESTAÇÃO DE SERVIÇOS TÉCNICOS"
        linhas_corpo = [
            "EMPRESA DE SERVIÇOS DIGITAIS E TECNOLOGIA LTDA",
            "CNPJ: 00.123.456/0001-99 | INSCRIÇÃO ESTADUAL: ISENTO",
            "",
            "Recibo Número: 00482/2026",
            "Valor: R$ 1.450,00 (Hum mil e quatrocentos e cinquenta reais)",
            "",
            "Recebemos da Empresa Modelo Comercial SA a quantia acima descrita,",
            "referente à prestação de serviços de digitalização de documentos,",
            "conversão óptica de caracteres (OCR) e indexação de arquivos digitais.",
            "",
            "Forma de Pagamento: Transferência Bancária via Pix",
            "Data do Pagamento: 22 de abril de 2026",
            "Assinatura do Responsável Técnico: Gestão Financeira Integrada",
        ]
    else:
        titulo = "TERMO DE HOMOLOGAÇÃO DE PROJETO TÉCNICO"
        linhas_corpo = [
            "INSTITUTO DE DESENVOLVIMENTO DE SOFTWARE E PROCESSAMENTO DE DADOS",
            "COMITÊ DE AVALIAÇÃO DE SISTEMAS EMBARCADOS",
            "",
            "Fica homologado nesta data o relatório final de testes referente ao",
            "módulo de visão computacional e reconhecimento de texto estruturado.",
            "O projeto atingiu os índices mínimos exigidos de acurácia e tempo.",
            "",
            "Parâmetros Aprovados:",
            "- Tempo médio de inferência inferior a 15000 milissegundos",
            "- Taxa de acurácia de caracteres superior a 85 por cento",
            "- Resiliência a distorções de perspectiva e variações de iluminação",
            "",
            "Comissão Avaliadora Independente - Portaria 104/2026",
        ]

    # Desenhar margem estilizada
    draw.rectangle([(60, 60), (largura - 60, altura - 60)], outline="black", width=4)
    draw.rectangle([(75, 75), (largura - 75, altura - 75)], outline="black", width=1)

    # Desenhar título
    y = 140
    draw.text((100, y), titulo, fill="black", font=fonte_titulo)
    y += 90
    draw.line([(100, y), (largura - 100, y)], fill="black", width=2)
    y += 50

    texto_gabarito = [titulo, ""]
    for l in linhas_corpo:
        draw.text((100, y), l, fill="black", font=fonte_corpo)
        texto_gabarito.append(l)
        y += 54

    caminho_img.parent.mkdir(parents=True, exist_ok=True)
    caminho_txt.parent.mkdir(parents=True, exist_ok=True)

    img.save(str(caminho_img), "PNG")
    caminho_txt.write_text("\n".join(texto_gabarito), encoding="utf-8")


# ------------------------------------------------------- Fluxo Principal
def gerar_dataset(
    limpas_dir: Path,
    imagens_dir: Path,
    gabarito_dir: Path,
    n_variacoes: int = 5,
    seed: int = 42,
) -> int:
    """Gera N variações de foto de celular para cada página limpa do diretório."""
    rng = np.random.default_rng(seed)

    limpas_dir.mkdir(parents=True, exist_ok=True)
    imagens_dir.mkdir(parents=True, exist_ok=True)
    gabarito_dir.mkdir(parents=True, exist_ok=True)

    # Se a pasta limpas estiver vazia, criar amostras de domínio público / sintéticas
    arquivos_limpos = [
        f for f in limpas_dir.iterdir()
        if f.is_file() and f.suffix.lower() in EXTENSOES_IMAGEM
    ]

    if not arquivos_limpos:
        print("ℹ️ Pasta de imagens limpas vazia. Gerando 3 documentos sintéticos de exemplo...")
        amostras = [
            ("doc_01_declaracao", "declaracao"),
            ("doc_02_recibo", "recibo"),
            ("doc_03_termo", "termo"),
        ]
        for nome_base, tipo_doc in amostras:
            criar_pagina_limpa_exemplo(
                limpas_dir / f"{nome_base}.png",
                limpas_dir / f"{nome_base}.txt",
                tipo_doc,
            )
        arquivos_limpos = [
            f for f in limpas_dir.iterdir()
            if f.is_file() and f.suffix.lower() in EXTENSOES_IMAGEM
        ]

    total_gerado = 0
    print("=" * 70)
    print("📸 GERANDO DATASET SINTÉTICO DE FOTOS DE CELULAR")
    print(f"📁 Limpas    : {limpas_dir} ({len(arquivos_limpos)} originais)")
    print(f"🎯 Saída     : {imagens_dir} ({len(arquivos_limpos) * n_variacoes} fotos esperadas)")
    print(f"📝 Gabarito  : {gabarito_dir}")
    print(f"🔢 Variações : {n_variacoes} por página | Seed: {seed}")
    print("=" * 70)

    for doc_idx, arq_limpo in enumerate(sorted(arquivos_limpos), start=1):
        nome_base = arq_limpo.stem
        arq_txt_orig = limpas_dir / f"{nome_base}.txt"

        if not arq_txt_orig.exists():
            print(f"⚠️ Gabarito não encontrado para {arq_limpo.name}, ignorando.")
            continue

        texto_gabarito = arq_txt_orig.read_text(encoding="utf-8")

        # Carregar imagem original respeitando EXIF
        pil_img = Image.open(str(arq_limpo)).convert("RGB")
        bgr_orig = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)

        print(f"[{doc_idx}/{len(arquivos_limpos)}] 📄 Gerando variações de: {arq_limpo.name}")

        for var_idx in range(1, n_variacoes + 1):
            nome_var = f"{nome_base}_var_{var_idx:02d}"

            # 1. Perspectiva + Mesa
            composta = aplicar_perspectiva_e_fundo(bgr_orig, rng)

            # 2. Rotação (inclinação + eventuais 90/180/270)
            rotacionada = aplicar_rotacao_aleatoria(composta, rng)

            # 3. Gradiente de iluminação / sombra
            iluminada = aplicar_degrade_iluminacao(rotacionada, rng)

            # 4. Ruído e leve desfoque
            final = aplicar_ruido_e_desfoque(iluminada, rng)

            # 5. Salvar JPEG com compressão
            caminho_img_saida = imagens_dir / f"{nome_var}.jpg"
            salvar_jpeg_comprimido(caminho_img_saida, final, rng)

            # 6. Copiar gabarito com mesmo nome
            caminho_gab_saida = gabarito_dir / f"{nome_var}.txt"
            caminho_gab_saida.write_text(texto_gabarito, encoding="utf-8")

            total_gerado += 1
            print(f"   ✓ Gerado: {caminho_img_saida.name}")

    print("\n" + "=" * 70)
    print(f"✅ Geração concluída: {total_gerado} imagens e gabaritos criados com sucesso!")
    print("=" * 70)
    return total_gerado


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Gera variações de celular a partir de documentos limpos."
    )
    parser.add_argument(
        "--limpas-dir",
        type=str,
        default=str(_ROOT / "dataset" / "limpas"),
        help="Diretório com páginas limpas (PNG/JPG e .txt).",
    )
    parser.add_argument(
        "--imagens-dir",
        type=str,
        default=str(_ROOT / "dataset" / "imagens"),
        help="Diretório de saída para as imagens distorcidas geradas.",
    )
    parser.add_argument(
        "--gabarito-dir",
        type=str,
        default=str(_ROOT / "dataset" / "gabarito"),
        help="Diretório de saída para os arquivos de gabarito (.txt).",
    )
    parser.add_argument(
        "-n",
        "--variacoes",
        type=int,
        default=5,
        help="Número de variações por página limpa (padrão: 5).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Semente para o gerador pseudo-aleatório (reprodutibilidade).",
    )

    args = parser.parse_args()

    gerar_dataset(
        limpas_dir=Path(args.limpas_dir),
        imagens_dir=Path(args.imagens_dir),
        gabarito_dir=Path(args.gabarito_dir),
        n_variacoes=args.variacoes,
        seed=args.seed,
    )


if __name__ == "__main__":
    main()
