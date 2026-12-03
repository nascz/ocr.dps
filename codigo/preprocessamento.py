"""Pré-processamento de fotos de documentos para OCR (OpenCV).

Transforma uma foto de celular em algo parecido com um scan:
detecta a folha, corrige perspectiva, normaliza iluminação,
corrige rotação e inclinação e binariza.
"""
from __future__ import annotations

import logging
import os
import time
from typing import Any, Dict, Optional, Tuple

import cv2
import numpy as np
from PIL import Image, ImageOps

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------- constantes
# Ajustar conforme necessário para fotos reais de celular.
ALTURA_DETECCAO: int = 800          # altura usada apenas para localizar a folha
LADO_LONGO_ALVO: int = 3000         # ~300 DPI em folha A4
LADO_LONGO_TEXTURIZADO: int = 2200  # evita amplificar artefato JPEG em CNH/RG
LADO_LONGO_MAXIMO: int = 2600       # teto para fotos 12MP+ (velocidade e nitidez)
MIN_CONFIANCA_OSD: float = 3.0      # evita girar documento se OSD estiver em dúvida
LIMITE_DESKEW: float = 10.0         # graus máximos de inclinação a corrigir
PASSO_DESKEW: float = 0.5           # resolução angular da busca de inclinação
FRACAO_AREA_MINIMA: float = 0.20    # fração mínima da área total para aceitar contorno
FRACAO_AREA_MAXIMA: float = 0.88    # ignora contorno que coincide com a borda da foto


# ---------------------------------------------------------------- utilidades
def carregar_bgr(caminho: str) -> np.ndarray:
    """Carrega a imagem respeitando EXIF e devolve em BGR (OpenCV).

    Usa Pillow em vez de ``cv2.imread`` para funcionar corretamente
    com caminhos contendo acentos no Windows.
    """
    pil = ImageOps.exif_transpose(Image.open(caminho)).convert("RGB")
    return cv2.cvtColor(np.array(pil), cv2.COLOR_RGB2BGR)


def _para_pil(img: np.ndarray) -> Image.Image:
    """Converte uma imagem NumPy (cinza ou BGR) para PIL.Image."""
    if img.ndim == 2:
        return Image.fromarray(img)
    return Image.fromarray(cv2.cvtColor(img, cv2.COLOR_BGR2RGB))


def _ordenar_pontos(pts: np.ndarray) -> np.ndarray:
    """Ordena 4 pontos em sentido horário na imagem como [tl, tr, br, bl].

    Usa ordenação angular horária ao redor do centroide (cx, cy) via ``np.arctan2``
    seguida de rotação cíclica para iniciar no vértice topo-esquerdo (menor x+y,
    desempate por y, depois x), garantindo 4 vértices distintos sem auto-interseção
    mesmo perto de 45 graus ou em trapézios assimétricos.
    """
    arr = np.asarray(pts, dtype="float32").reshape(4, 2)
    cx, cy = arr.mean(axis=0)
    angulos = np.arctan2(arr[:, 1] - cy, arr[:, 0] - cx)
    ordenados = arr[np.argsort(angulos, kind="mergesort")]
    idx_tl = min(
        range(4),
        key=lambda i: (
            float(ordenados[i, 0] + ordenados[i, 1]),
            float(ordenados[i, 1]),
            float(ordenados[i, 0]),
        ),
    )
    return np.roll(ordenados, -idx_tl, axis=0).astype("float32")


def _validar_quadrilatero(
    quad: Any,
    img_shape: Optional[Tuple[int, ...]] = None,
    min_aresta_px: float = 40.0,
) -> Tuple[bool, str]:
    """Valida se o quadrilátero forma um recorte de perspectiva geometricamente seguro."""
    try:
        arr = np.asarray(quad, dtype="float64")
    except Exception:
        return False, "quad_invalido"

    if arr.size != 8:
        return False, "quantidade_vertices_invalida"
    arr = arr.reshape(4, 2)
    if not np.all(np.isfinite(arr)):
        return False, "vertices_nao_finitos"

    # 1. Vértices distintos e aresta mínima
    edges = [arr[(i + 1) % 4] - arr[i] for i in range(4)]
    edge_lens = [float(np.linalg.norm(e)) for e in edges]
    if min(edge_lens) < float(min_aresta_px):
        return False, f"aresta_curta:{min(edge_lens):.1f}<{min_aresta_px:.1f}"
    for i in range(4):
        for j in range(i + 1, 4):
            if float(np.linalg.norm(arr[j] - arr[i])) < float(min_aresta_px):
                return False, "vertices_coincidentes"

    # 2. Convexidade estrita (sem auto-interseção/bowtie) e área positiva (Shoelace)
    crosses = [
        float(edges[i][0] * edges[(i + 1) % 4][1] - edges[i][1] * edges[(i + 1) % 4][0])
        for i in range(4)
    ]
    if not (all(c > 1e-6 for c in crosses) or all(c < -1e-6 for c in crosses)):
        return False, "quadrilatero_nao_convexo_ou_autointersectante"

    x = arr[:, 0]
    y = arr[:, 1]
    area_shoelace = 0.5 * abs(
        sum(float(x[i] * y[(i + 1) % 4] - x[(i + 1) % 4] * y[i]) for i in range(4))
    )
    if area_shoelace <= 1.0:
        return False, "area_nula"

    # 3. Todos os 4 ângulos internos dentro de [40.0, 140.0] graus
    for i in range(4):
        u = arr[(i - 1) % 4] - arr[i]
        v = arr[(i + 1) % 4] - arr[i]
        denom = float(np.linalg.norm(u) * np.linalg.norm(v))
        if denom <= 1e-9:
            return False, "vertice_degenerado"
        cos_ang = float(np.clip(np.dot(u, v) / denom, -1.0, 1.0))
        ang_deg = float(np.degrees(np.arccos(cos_ang)))
        if ang_deg < 40.0 or ang_deg > 140.0:
            return False, f"angulo_extremo:{ang_deg:.1f}"

    # 4. Razão entre arestas opostas <= 2.2
    w_top, h_right, w_bot, h_left = edge_lens
    razao_w = max(w_top, w_bot) / max(min(w_top, w_bot), 1e-6)
    razao_h = max(h_left, h_right) / max(min(h_left, h_right), 1e-6)
    if razao_w > 2.2 or razao_h > 2.2:
        return False, f"arestas_opostas_desproporcionais:{razao_w:.2f}/{razao_h:.2f}"

    # 5. Dimensões alvo equilibradas (evitar esticamento por foreshortening)
    largura = max(w_top, w_bot)
    altura = max(h_left, h_right)
    aspecto = largura / max(altura, 1e-6)
    if aspecto < 0.28 or aspecto > 3.5:
        return False, f"razao_aspecto_extrema:{aspecto:.2f}"
    if img_shape is not None and len(img_shape) >= 2:
        max_img = float(max(int(img_shape[0]), int(img_shape[1]), 1))
        if max(largura, altura) > 2.5 * max_img:
            return False, f"dimensao_alvo_excessiva:{max(largura, altura):.1f}>{2.5 * max_img:.1f}"

    return True, "ok"


# ------------------------------------------------- 0) pré-análise da imagem
def pre_analisar_imagem(bgr: np.ndarray) -> Dict[str, Any]:
    """Analisa qualidade óptica e perfil do documento antes do pré-processamento OCR.

    Mede nitidez (variância do Laplaciano), brilho médio, contraste (desvio padrão)
    e textura de fundo para evitar que binarizações agressivas destruam documentos
    coloridos/texturizados (como RG, CNH e certidões) ou imagens borradas.
    """
    h, w = bgr.shape[:2]
    escala = min(1.0, 900.0 / float(max(h, w, 1)))
    amostra = (
        cv2.resize(bgr, (max(1, int(w * escala)), max(1, int(h * escala))), interpolation=cv2.INTER_AREA)
        if escala < 1.0 else bgr
    )
    cinza = cv2.cvtColor(amostra, cv2.COLOR_BGR2GRAY)

    nitidez = float(cv2.Laplacian(cinza, cv2.CV_64F).var())
    brilho = float(np.mean(cinza))
    contraste = float(np.std(cinza))

    # Medir saturação de cor para detectar fundo guilhoche/colorido (RG, CNH, Certidão)
    hsv = cv2.cvtColor(amostra, cv2.COLOR_BGR2HSV)
    saturacao_media = float(np.mean(hsv[:, :, 1]))

    # Classificar perfil físico do documento
    if saturacao_media > 28.0 or (contraste < 42.0 and 95.0 <= brilho <= 215.0):
        perfil = "documento_texturizado"
    elif brilho < 115.0 or contraste < 35.0:
        perfil = "foto_sombra"
    elif nitidez < 95.0:
        perfil = "baixa_nitidez"
    else:
        perfil = "scan_limpo"

    return {
        "perfil": perfil,
        "nitidez": round(nitidez, 1),
        "brilho_medio": round(brilho, 1),
        "contraste_std": round(contraste, 1),
        "saturacao_media": round(saturacao_media, 1),
        "resolucao": f"{w}x{h}",
    }


def realcar_nitidez_suave(cinza: np.ndarray) -> np.ndarray:
    """Aplica unsharp mask controlado para recuperar bordas de letras sem criar halo."""
    if cinza is None or cinza.size == 0:
        return cinza
    blur = cv2.GaussianBlur(cinza, (0, 0), sigmaX=1.2)
    return cv2.addWeighted(cinza, 1.45, blur, -0.45, 0)


def binarizar_adaptativo_suave(cinza: np.ndarray) -> np.ndarray:
    """CLAHE + limiarização adaptativa Gaussiana ideal para RG, CNH e fundos com marca d'água."""
    if cinza is None or cinza.size == 0:
        return cinza
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    eq = clahe.apply(cinza)
    suave = cv2.bilateralFilter(eq, 5, 35, 35)
    return cv2.adaptiveThreshold(
        suave, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 12
    )


def extrair_canal_maximo(bgr: np.ndarray) -> np.ndarray:
    """Extrai o máximo entre canais RGB para suprimir fundo colorido/guilhoche (RG/CNH)."""
    if bgr.ndim == 2:
        return bgr
    return np.max(bgr, axis=2)


def suavizar_bilateral_clahe(cinza: np.ndarray) -> np.ndarray:
    """Suaviza microtextura preservando bordas das letras com CLAHE moderado."""
    if cinza is None or cinza.size == 0:
        return cinza
    suave = cv2.bilateralFilter(cinza, 7, 45, 45)
    clahe = cv2.createCLAHE(clipLimit=1.5, tileGridSize=(8, 8))
    return clahe.apply(suave)


# ------------------------------------------------- 1) detectar a folha (cantos)
def _quadrilatero(binaria: np.ndarray, area_total: int) -> Optional[np.ndarray]:
    """Procura o maior quadrilátero convexo geometricamente válido na imagem binária."""
    contornos, _ = cv2.findContours(
        binaria, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE
    )
    for c in sorted(contornos, key=cv2.contourArea, reverse=True)[:8]:
        area_c = cv2.contourArea(c)
        if area_c < FRACAO_AREA_MINIMA * area_total:
            break
        if area_c >= FRACAO_AREA_MAXIMA * area_total:
            continue
        aprox = cv2.approxPolyDP(c, 0.02 * cv2.arcLength(c, True), True)
        if len(aprox) == 4 and cv2.isContourConvex(aprox):
            quad = _ordenar_pontos(aprox)
            valido, motivo = _validar_quadrilatero(
                quad, img_shape=binaria.shape, min_aresta_px=20.0
            )
            if valido:
                return quad
            logger.debug("Quadrilátero rejeitado na detecção (%s)", motivo)
    return None


def detectar_documento(bgr: np.ndarray) -> Optional[np.ndarray]:
    """Acha os 4 cantos da folha na foto. Retorna None se não encontrar.

    Usa duas estratégias:
      A. Detecção de bordas (Canny + dilatação).
      B. Folha clara sobre fundo escuro (Otsu + fechamento morfológico).
    """
    if bgr is None or not hasattr(bgr, "shape") or bgr.size == 0 or len(bgr.shape) < 2:
        return None
    h, w = bgr.shape[:2]
    if h < 20 or w < 20:
        return None
    escala = ALTURA_DETECCAO / float(h)
    larg_det = int(round(w * escala))
    if larg_det < 20 or ALTURA_DETECCAO < 20:
        return None
    peq = cv2.resize(
        bgr, (larg_det, ALTURA_DETECCAO), interpolation=cv2.INTER_AREA
    )
    cinza = cv2.GaussianBlur(
        cv2.cvtColor(peq, cv2.COLOR_BGR2GRAY), (5, 5), 0
    )
    area = peq.shape[0] * peq.shape[1]

    # Estratégia A: bordas
    bordas = cv2.Canny(cinza, 50, 150)
    bordas = cv2.dilate(
        bordas,
        cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5)),
        iterations=2,
    )
    quad = _quadrilatero(bordas, area)

    # Estratégia B: folha clara sobre fundo escuro (Otsu + fechamento)
    if quad is None:
        _, mascara = cv2.threshold(
            cinza, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
        )
        mascara = cv2.morphologyEx(
            mascara,
            cv2.MORPH_CLOSE,
            cv2.getStructuringElement(cv2.MORPH_RECT, (15, 15)),
        )
        quad = _quadrilatero(mascara, area)

    return None if quad is None else (quad / escala).astype("float32")


# ------------------------------------------------------ 2) corrigir perspectiva
def corrigir_perspectiva(bgr: np.ndarray, quad: np.ndarray) -> np.ndarray:
    """Aplica transformação de perspectiva para 'escanear' o documento."""
    valido, motivo = _validar_quadrilatero(
        quad, img_shape=bgr.shape, min_aresta_px=40.0
    )
    if not valido:
        logger.debug("Perspectiva rejeitada (%s); mantendo imagem original", motivo)
        return bgr

    quad_f = np.asarray(quad, dtype="float32").reshape(4, 2)
    tl, tr, br, bl = quad_f
    largura = int(max(np.linalg.norm(br - bl), np.linalg.norm(tr - tl)))
    altura = int(max(np.linalg.norm(tr - br), np.linalg.norm(tl - bl)))
    if largura < 200 or altura < 200:  # recorte suspeito: ignora
        return bgr
    destino = np.array(
        [[0, 0], [largura - 1, 0], [largura - 1, altura - 1], [0, altura - 1]],
        dtype="float32",
    )
    m = cv2.getPerspectiveTransform(quad_f, destino)
    return cv2.warpPerspective(bgr, m, (largura, altura), flags=cv2.INTER_CUBIC)


# --------------------------------------------------------------- 3) escala
def escalar_para_ocr(
    img: np.ndarray,
    lado_longo: int = LADO_LONGO_ALVO,
    max_lado: int = LADO_LONGO_MAXIMO,
) -> np.ndarray:
    """Ajusta resolução da imagem para OCR (~2200-2600px em fotos gigantes ou ~3000px A4)."""
    if img is None or not hasattr(img, "shape") or img.size == 0 or len(img.shape) < 2:
        return img
    h, w = img.shape[:2]
    if min(h, w) < 1:
        return img
    atual = max(h, w)
    if max_lado and atual > max_lado:
        f = max_lado / float(atual)
        dsize = (max(1, int(round(w * f))), max(1, int(round(h * f))))
        return cv2.resize(img, dsize, interpolation=cv2.INTER_AREA)
    if atual >= lado_longo * 0.8:
        return img
    f = lado_longo / float(atual)
    dsize = (max(1, int(round(w * f))), max(1, int(round(h * f))))
    return cv2.resize(img, dsize, interpolation=cv2.INTER_CUBIC)


# ------------------------------------------------ 4) normalizar iluminação
def normalizar_iluminacao(cinza: np.ndarray) -> np.ndarray:
    """Estima o fundo (papel + sombra) e divide a imagem por ele.

    Isso remove sombras e gradientes de iluminação desiguais,
    deixando o texto com contraste uniforme sobre fundo branco.
    """
    if cinza is None:
        return cinza
    if not hasattr(cinza, "shape") or cinza.size == 0 or len(cinza.shape) < 2 or min(cinza.shape[:2]) < 4:
        return cinza.copy()
    h, w = cinza.shape[:2]
    dsize = (max(1, int(round(w * 0.25))), max(1, int(round(h * 0.25))))
    peq = cv2.resize(cinza, dsize, interpolation=cv2.INTER_AREA)
    # kernel ímpar, maior que o traço das letras
    k = max(15, (min(peq.shape) // 10) | 1)
    fundo = cv2.morphologyEx(
        peq,
        cv2.MORPH_CLOSE,
        cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k)),
    )
    fundo = cv2.medianBlur(fundo, 5)
    fundo = cv2.resize(
        fundo,
        (w, h),
        interpolation=cv2.INTER_LINEAR,
    )
    return cv2.divide(cinza, fundo, scale=255)


# -------------------------------------------------------- 5) rotação 90/180/270
_VOCAB_ANCORA_PT = {
    "de", "da", "do", "das", "dos", "em", "no", "na", "para", "por", "com", "sem",
    "lei", "estado", "federal", "republica", "federativa", "brasil", "governo",
    "secretaria", "ministerio", "prefeitura", "municipio", "registro", "geral",
    "carteira", "identidade", "habilitacao", "nacional", "nome", "filiacao",
    "naturalidade", "data", "nascimento", "expedicao", "validade", "assinatura",
    "titular", "diretor", "cpf", "sexo", "certidao", "declaracao", "obito",
    "casamento", "falecimento", "falecido", "cartorio", "oficio", "livro",
    "folha", "termo", "matricula", "curso", "aluno", "escola", "universidade",
    "historico", "notas", "media", "aprovado", "disciplina", "periodo", "valor",
    "total", "recibo", "pagamento", "contrato", "endereco", "rua", "avenida",
    "bairro", "cidade", "mato", "grosso", "saude", "medico", "instituto",
    "seguranca", "publica", "transito", "eleitoral", "fazenda", "civil",
}


def avaliar_plausibilidade_orientacao(texto: str, conf_media: float = 0.0) -> Dict[str, Any]:
    """Avalia se o texto extraído está na orientação correta usando vocabulário âncora PT-BR.

    Documentos fotografados de cabeça para baixo (180°) ou de lado (90°/270°) onde o OSD
    do Tesseract falha produzem sequências invertidas sem palavras reais em português
    (ex.: 'VON3IZV4 VA OIYILSINIHA' em vez de 'MINISTERIO DA FAZENDA').
    """
    import re
    import unicodedata

    if not texto or not texto.strip():
        return {
            "score": 0.0,
            "hits_ancora": 0,
            "total_palavras": 0,
            "orientacao_confiavel": False,
        }

    nfkd = unicodedata.normalize("NFKD", texto)
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c)).lower()
    palavras = re.findall(r"[a-z]{2,}", sem_acento)
    if not palavras:
        return {
            "score": 0.0,
            "hits_ancora": 0,
            "total_palavras": 0,
            "orientacao_confiavel": False,
        }

    hits_ancora = sum(1 for p in palavras if p in _VOCAB_ANCORA_PT)
    ancoras_unicas = len({p for p in palavras if p in _VOCAB_ANCORA_PT})
    com_vogal = sum(1 for p in palavras if re.search(r"[aeiou]", p))
    prop_vogal = com_vogal / float(len(palavras))

    # Score composto (0 a ~100+)
    score = (ancoras_unicas * 9.0) + (hits_ancora * 3.0) + (prop_vogal * 20.0) + (max(0.0, conf_media) * 0.35)
    orientacao_confiavel = bool(
        (ancoras_unicas >= 3 and conf_media >= 68.0)
        or (ancoras_unicas >= 5)
        or (len(palavras) >= 6 and prop_vogal >= 0.85 and conf_media >= 80.0)
    )

    return {
        "score": round(score, 2),
        "hits_ancora": ancoras_unicas,
        "total_palavras": len(palavras),
        "orientacao_confiavel": orientacao_confiavel,
    }


def rotacionar_90_multiplo(img: np.ndarray, rot: int) -> np.ndarray:
    """Rotaciona imagem NumPy em múltiplos horários de 90 graus."""
    mapa = {
        90: cv2.ROTATE_90_CLOCKWISE,
        180: cv2.ROTATE_180,
        270: cv2.ROTATE_90_COUNTERCLOCKWISE,
    }
    if rot in mapa:
        return cv2.rotate(img, mapa[rot])
    return img


def corrigir_rotacao_osd(
    cinza: np.ndarray,
    min_confianca: float = MIN_CONFIANCA_OSD,
) -> Tuple[np.ndarray, int]:
    """Usa o OSD do Tesseract para detectar rotação de 90/180/270° apenas quando confiável."""
    if cinza is None or not hasattr(cinza, "shape") or cinza.size == 0 or len(cinza.shape) < 2:
        return cinza, 0
    h, w = cinza.shape[:2]
    if min(h, w) < 2:
        return cinza, 0
    try:
        import pytesseract
        max_dim = max(h, w)
        if max_dim > 1800:
            escala = 1800.0 / max_dim
            dsize = (max(1, int(round(w * escala))), max(1, int(round(h * escala))))
            amostra = cv2.resize(cinza, dsize, interpolation=cv2.INTER_AREA)
        else:
            amostra = cinza

        osd = pytesseract.image_to_osd(
            amostra, output_type=pytesseract.Output.DICT, timeout=8
        )
        rot = int(osd.get("rotate", 0) or 0)
        ori_conf = float(osd.get("orientation_conf", 0.0) or 0.0)
        if rot in (90, 180, 270) and ori_conf >= float(min_confianca):
            return rotacionar_90_multiplo(cinza, rot), rot
    except Exception:
        pass  # pouco texto, osd.traineddata ausente ou baixa confiança OSD
    return cinza, 0


# ------------------------------------------------------------ 6) deskew fino
def binarizar(cinza: np.ndarray) -> np.ndarray:
    """Binariza a imagem em cinza usando limiar de Otsu."""
    if cinza is None or cinza.size == 0:
        return cinza
    suave = cv2.GaussianBlur(cinza, (3, 3), 0)
    return cv2.threshold(
        suave, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU
    )[1]


def estimar_inclinacao(
    binaria: np.ndarray,
    limite: float = LIMITE_DESKEW,
    passo: float = PASSO_DESKEW,
) -> float:
    """Estima o ângulo de inclinação por perfil de projeção.

    Procura o ângulo que maximiza a variância da soma de pixels
    por linha (linhas de texto alinhadas geram picos nítidos).
    Independente de versão do OpenCV.
    """
    if binaria is None or not hasattr(binaria, "shape") or binaria.size == 0 or len(binaria.shape) < 2:
        return 0.0
    if min(binaria.shape[:2]) < 2:
        return 0.0
    invertida = 255 - binaria
    h0, w0 = invertida.shape[:2]
    f = 800.0 / max(h0, w0)
    if f < 1:
        dsize = (max(1, int(round(w0 * f))), max(1, int(round(h0 * f))))
        invertida = cv2.resize(
            invertida, dsize, interpolation=cv2.INTER_AREA
        )
    h, w = invertida.shape
    melhor: float = 0.0
    melhor_score: float = -1.0
    for ang in np.arange(-limite, limite + passo, passo):
        m = cv2.getRotationMatrix2D((w / 2, h / 2), float(ang), 1.0)
        rot = cv2.warpAffine(
            invertida, m, (w, h), flags=cv2.INTER_NEAREST
        )
        score = float(np.var(rot.sum(axis=1, dtype=np.float64)))
        if score > melhor_score:
            melhor, melhor_score = float(ang), score
    return melhor


def girar(
    img: np.ndarray, angulo: float, preenchimento: int = 255
) -> np.ndarray:
    """Gira a imagem pelo ângulo dado (em graus). Preenche bordas com branco."""
    if abs(angulo) < 0.1:
        return img
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angulo, 1.0)
    return cv2.warpAffine(
        img, m, (w, h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=preenchimento,
    )


# ------------------------------------------------------------------ principal
def preprocessar_para_ocr(
    caminho: str,
    salvar_etapas_dir: Optional[str] = None,
    usar_perspectiva: bool = True,
) -> Dict[str, Any]:
    """Pipeline completo de pré-processamento para OCR.

    Etapas (nesta ordem):
      1. Carrega respeitando EXIF.
      2. Detecta o documento (4 cantos) e corrige perspectiva.
      3. Escala para ~300 DPI.
      4. Converte para cinza e normaliza iluminação.
      5. Corrige rotação de 90/180/270 via OSD do Tesseract.
      6. Corrige inclinação fina (deskew) por perfil de projeção.
      7. Binariza (Otsu).
      8. Retorna cinza normalizada + binária + diagnóstico.

    Args:
        caminho: Caminho do arquivo de imagem.
        salvar_etapas_dir: Se fornecido, salva cada etapa intermediária
            como JPEG nesse diretório (útil para depuração).
        usar_perspectiva: Se True (padrão), tenta detectar a folha e
            corrigir a perspectiva. Se False, pula essa etapa.

    Returns:
        Dicionário com as chaves:
          - ``cinza_normalizada``: PIL.Image em escala de cinza normalizada
            (melhor para motores de visão como EasyOCR/PaddleOCR).
          - ``binaria``: PIL.Image binarizada (melhor para Tesseract).
          - ``info``: Dicionário com informações de diagnóstico:
            dimensoes_originais, documento_detectado, rotacao_osd,
            angulo_deskew, tempo_ms.
    """
    t0 = time.perf_counter()
    info: Dict[str, Any] = {}
    tempos_etapas: Dict[str, float] = {}

    # 1. Carregar respeitando EXIF + Pré-Análise Óptica
    t_passo = time.perf_counter()
    bgr = carregar_bgr(caminho)
    info["dimensoes_originais"] = (bgr.shape[1], bgr.shape[0])
    pre_analise = pre_analisar_imagem(bgr)
    info["pre_analise"] = pre_analise
    etapas: Dict[str, np.ndarray] = {"01_original": bgr}
    tempos_etapas["carregamento"] = round((time.perf_counter() - t_passo) * 1000, 1)

    # 2. Detectar documento e corrigir perspectiva
    t_passo = time.perf_counter()
    quad = detectar_documento(bgr) if usar_perspectiva else None
    perspectiva_aplicada = False
    motivo_rejeicao: Optional[str] = None
    if quad is not None:
        valido, motivo = _validar_quadrilatero(
            quad, img_shape=bgr.shape, min_aresta_px=40.0
        )
        if not valido:
            motivo_rejeicao = motivo
        else:
            quad_f = np.asarray(quad, dtype="float32").reshape(4, 2)
            tl, tr, br, bl = quad_f
            larg = int(max(np.linalg.norm(br - bl), np.linalg.norm(tr - tl)))
            alt = int(max(np.linalg.norm(tr - br), np.linalg.norm(tl - bl)))
            if larg < 200 or alt < 200:
                motivo_rejeicao = "dimensoes_abaixo_200px"
            else:
                marcada = bgr.copy()
                cv2.polylines(marcada, [quad_f.astype(int)], True, (0, 255, 0), 8)
                etapas["02_documento_detectado"] = marcada
                bgr = corrigir_perspectiva(bgr, quad_f)
                perspectiva_aplicada = True
    elif usar_perspectiva:
        motivo_rejeicao = "nenhum_quadrilatero_valido"

    info["documento_detectado"] = perspectiva_aplicada
    if not perspectiva_aplicada and motivo_rejeicao:
        info["perspectiva_rejeitada_motivo"] = motivo_rejeicao
    etapas["03_perspectiva"] = bgr
    tempos_etapas["perspectiva"] = round((time.perf_counter() - t_passo) * 1000, 1)

    # 3. Escalar de forma adaptativa ao perfil
    t_passo = time.perf_counter()
    alvo_escala = LADO_LONGO_TEXTURIZADO if pre_analise.get("perfil") == "documento_texturizado" else LADO_LONGO_ALVO
    bgr = escalar_para_ocr(bgr, lado_longo=alvo_escala, max_lado=LADO_LONGO_MAXIMO)
    tempos_etapas["escala"] = round((time.perf_counter() - t_passo) * 1000, 1)

    # 4. Converter para cinza e normalizar iluminação conforme pré-análise
    t_passo = time.perf_counter()
    cinza = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    if pre_analise.get("perfil") == "baixa_nitidez" or float(pre_analise.get("nitidez", 999.0)) < 95.0:
        cinza = realcar_nitidez_suave(cinza)
    norm = normalizar_iluminacao(cinza)
    tempos_etapas["iluminacao"] = round((time.perf_counter() - t_passo) * 1000, 1)

    # 5. Corrigir rotação de 90/180/270 somente quando OSD tiver confiança suficiente
    t_passo = time.perf_counter()
    norm, rot = corrigir_rotacao_osd(norm)
    if rot in (90, 180, 270):
        bgr = rotacionar_90_multiplo(bgr, rot)
        cinza = rotacionar_90_multiplo(cinza, rot)
    info["rotacao_osd"] = rot
    tempo_osd = round((time.perf_counter() - t_passo) * 1000, 1)
    tempos_etapas["osd"] = tempo_osd
    info["tempo_osd_ms"] = tempo_osd

    # 6. Corrigir inclinação fina (deskew)
    t_passo = time.perf_counter()
    angulo = estimar_inclinacao(binarizar(norm))
    info["angulo_deskew"] = angulo
    norm = girar(norm, angulo)
    if abs(angulo) >= 0.1:
        cinza = girar(cinza, angulo)
        bgr = girar(bgr, angulo, preenchimento=(255, 255, 255))
    etapas["04_normalizada"] = norm
    tempos_etapas["deskew"] = round((time.perf_counter() - t_passo) * 1000, 1)

    # 7. Binarizar e gerar candidatos alternativos sem lavagem cv2.divide para fundos texturizados
    t_passo = time.perf_counter()
    binaria = binarizar(norm)
    etapas["05_binaria"] = binaria
    adaptativa_pil = None
    max_rgb_pil = None
    bilateral_clahe_pil = None
    if pre_analise.get("perfil") in ("documento_texturizado", "foto_sombra"):
        adapt_np = binarizar_adaptativo_suave(norm)
        etapas["06_adaptativa"] = adapt_np
        adaptativa_pil = _para_pil(adapt_np)
        max_rgb_pil = _para_pil(extrair_canal_maximo(bgr))
        bilateral_clahe_pil = _para_pil(suavizar_bilateral_clahe(cinza))
    else:
        max_rgb_pil = _para_pil(extrair_canal_maximo(bgr))
    tempos_etapas["binarizacao"] = round((time.perf_counter() - t_passo) * 1000, 1)

    info["tempo_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    tempos_etapas["total_preprocessamento"] = info["tempo_ms"]
    info["tempos_ms"] = tempos_etapas

    # Salvar etapas intermediárias se solicitado
    if salvar_etapas_dir:
        os.makedirs(salvar_etapas_dir, exist_ok=True)
        base = os.path.splitext(os.path.basename(caminho))[0]
        for nome, img in etapas.items():
            cv2.imencode(".jpg", img)[1].tofile(
                os.path.join(salvar_etapas_dir, f"{base}_{nome}.jpg")
            )

    return {
        "cinza_normalizada": _para_pil(norm),
        "binaria": _para_pil(binaria),
        "adaptativa": adaptativa_pil,
        "max_rgb": max_rgb_pil,
        "bilateral_clahe": bilateral_clahe_pil,
        "rgb_original": _para_pil(bgr),
        "info": info,
    }
