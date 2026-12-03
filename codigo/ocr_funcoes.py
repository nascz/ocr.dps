"""
Módulo principal de processamento OCR e pré-processamento avançado de imagens e documentos.

Utiliza:
  - Tesseract OCR (configurado para Português + Inglês)
  - OpenCV para pré-processamento avançado (CLAHE, Otsu, Redução de Ruído)
  - Pillow para manipulação e desenho de imagens
  - PyMuPDF para processamento unificado de PDFs
"""

import os
import time
import cv2
import numpy as np
import pytesseract
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageFilter
from typing import Optional, Tuple, List, Dict, Callable, NamedTuple
import logging

logger = logging.getLogger(__name__)


class ResultadoOCR(NamedTuple):
    """Resultado do processamento OCR com confiança, tempos e diagnóstico."""
    texto: str
    confianca_ocr: float = 0.0
    tempos_ms: Dict[str, float] = {}
    diagnostico: Dict[str, object] = {}


from .tesseract_config import apply_to_environment

# Garantir que variáveis de ambiente e executável do Tesseract estejam configurados
apply_to_environment()



def corrigir_orientacao(pil_img: Image.Image) -> Image.Image:
    """
    Detecta e corrige automaticamente a orientação da imagem (0°, 90°, 180°, 270°)
    usando metadados EXIF e o módulo OSD do Tesseract.
    """
    try:
        # 1. Honrar metadados de orientação do sensor da câmera do celular
        img_corrigida = ImageOps.exif_transpose(pil_img)
    except Exception:
        img_corrigida = pil_img

    # 2. Detecção automática de orientação via OSD do Tesseract
    try:
        osd = pytesseract.image_to_osd(img_corrigida, timeout=8)
        import re
        rot_match = re.search(r'Rotate:\s*(\d+)', osd)
        if rot_match:
            rot = int(rot_match.group(1))
            if rot in [90, 180, 270]:
                img_corrigida = img_corrigida.rotate(-rot, expand=True)
    except Exception:
        # Se o OSD falhar (por exemplo, imagem sem texto suficiente ou muito ruído), mantém original
        pass

    return img_corrigida


def limpar_texto_ocr(texto: str) -> str:
    """
    Filtra linhas de lixo e artefatos de fotos de celular (sombras, molduras, carimbos).
    Preserva parágrafos, dados estruturados, tabelas e escrita natural.
    """
    if not texto:
        return ""

    import re
    linhas = texto.splitlines()
    linhas_limpas = []

    for linha in linhas:
        l_strip = linha.strip()
        if not l_strip:
            linhas_limpas.append("")
            continue

        # 1. Descartar linhas com apenas caracteres de símbolos e ruído de borda
        # Exemplo: "* X A * ~ wn JUD)" ou "* * * *" ou "---====---"
        letras_digitos = re.findall(r'[a-zA-Z0-9áéíóúâêîôûãõçÁÉÍÓÚÂÊÎÔÛÃÕÇ]', l_strip)
        if len(letras_digitos) == 0 and len(l_strip) > 0:
            continue

        # Se a linha for curta (< 12 caracteres) e tiver mais de 60% de pontuação/símbolos soltos
        if len(l_strip) < 12:
            ratio_letras = len(letras_digitos) / len(l_strip)
            if ratio_letras < 0.45:
                continue

        # 2. Limpar repetições absurdas de asteriscos, underlines ou pontos
        l_strip = re.sub(r'[\*]{4,}', '****', l_strip)
        l_strip = re.sub(r'[\.]{4,}', '....', l_strip)
        l_strip = re.sub(r'[\-]{4,}', '----', l_strip)

        linhas_limpas.append(l_strip)

    # Remover linhas vazias excessivas no topo e no final
    texto_final = "\n".join(linhas_limpas).strip()
    return texto_final


def preprocessar_imagem_pil(pil_img: Image.Image) -> Image.Image:
    """
    Pré-processa uma imagem PIL aplicando correção de orientação, contraste e nitidez.
    """
    try:
        pil_img = corrigir_orientacao(pil_img)
        img_gray = pil_img.convert('L')
        img_contrast = ImageOps.autocontrast(img_gray, cutoff=2)
        img_sharp = img_contrast.filter(ImageFilter.SHARPEN)
        return img_sharp
    except Exception:
        return pil_img


def preprocessar_imagem(caminho_imagem: str) -> Optional[Image.Image]:
    """
    Melhora a qualidade da imagem para maximizar a precisão do OCR.
    Aplica correção de orientação, escala de cinza e equalização adaptativa limpa.
    """
    try:
        if not os.path.exists(caminho_imagem) or os.path.getsize(caminho_imagem) == 0:
            return None

        # 1. Carregar via Pillow primeiro para garantir orientação correta via EXIF + OSD
        pil_base = Image.open(caminho_imagem)
        pil_base = corrigir_orientacao(pil_base)

        # 2. Conversão para escala de cinza e autocontraste
        img_gray = pil_base.convert('L')
        img_contrast = ImageOps.autocontrast(img_gray, cutoff=1)
        
        # 3. Nitidez suave
        img_sharp = img_contrast.filter(ImageFilter.SHARPEN)
        return img_sharp

    except Exception as e:
        try:
            pil = Image.open(caminho_imagem)
            return corrigir_orientacao(pil)
        except Exception:
            return None


def _ocr_com_dados(
    img: Image.Image,
    config: str = '--oem 3 --psm 3 -l por+eng',
    timeout: int = 15,
) -> Tuple[str, float, List[Dict[str, object]]]:
    """Executa OCR em passada única via image_to_data com timeout de segurança.

    Captura texto, confiança média e confiança/bbox por palavra numa única execução
    do Tesseract, impedindo travamentos infinitos em imagens com texturas densas.
    """
    palavras: List[Dict[str, object]] = []
    d = pytesseract.image_to_data(
        img,
        config=config,
        output_type=pytesseract.Output.DICT,
        timeout=max(1, int(timeout)),
    )
    confs: List[float] = []
    lines: Dict[Tuple[int, int, int], List[str]] = {}
    n_items = len(d.get("text", []))
    for i in range(n_items):
        w = str(d["text"][i]).strip()
        if not w:
            continue
        c_val = float(d["conf"][i])
        if c_val >= 0:
            confs.append(c_val)
            palavras.append({
                "texto": w,
                "conf": c_val,
                "bbox": [
                    int(d["left"][i]),
                    int(d["top"][i]),
                    int(d["width"][i]),
                    int(d["height"][i]),
                ],
            })
        lines.setdefault((int(d["block_num"][i]), int(d["par_num"][i]), int(d["line_num"][i])), []).append(w)

    conf_media = (sum(confs) / len(confs)) if confs else 0.0

    cur_block, cur_par = None, None
    out_lines: List[str] = []
    for (b, p, _), words in lines.items():
        if cur_block is not None and b != cur_block:
            out_lines.append("")
        elif cur_par is not None and p != cur_par:
            out_lines.append("")
        out_lines.append(" ".join(words))
        cur_block, cur_par = b, p

    texto = "\n".join(out_lines)
    return texto, conf_media, palavras


def _ocr_com_confianca(
    img: Image.Image, config: str = '--oem 3 --psm 3 -l por+eng', timeout: int = 15
) -> Tuple[str, float]:
    """Executa OCR em passada única e retorna (texto, confianca_media_0_a_100)."""
    txt, conf_media, _ = _ocr_com_dados(img, config=config, timeout=timeout)
    return txt, conf_media


def _descobrir_melhor_rotacao_plausivel(
    img_base: Image.Image,
    texto_0: str,
    conf_0: float,
    config: str = '--oem 3 --psm 3 -l por+eng',
    timeout: int = 10,
) -> Tuple[int, Dict[str, object]]:
    """Testa rotações 180°, 90° e 270° em miniatura rápida quando a leitura a 0° parece invertida."""
    from .preprocessamento import avaliar_plausibilidade_orientacao

    av_0 = avaliar_plausibilidade_orientacao(texto_0, conf_0)
    if av_0["orientacao_confiavel"]:
        return 0, {"acionada": False, "angulo": 0, "score_0": av_0["score"], "hits_0": av_0["hits_ancora"]}

    # Reduzir imagem para teste rápido (~250ms por rotação)
    w, h = img_base.size
    lado_max = max(w, h, 1)
    if lado_max > 1100:
        fator = 1100.0 / float(lado_max)
        amostra_0 = img_base.resize((max(1, int(w * fator)), max(1, int(h * fator))), Image.Resampling.BILINEAR)
    else:
        amostra_0 = img_base

    melhor_ang = 0
    melhor_score = float(av_0["score"])
    melhor_hits = int(av_0["hits_ancora"])
    testados: Dict[int, float] = {0: melhor_score}

    # Testar 180° primeiro (erro mais comum em fotos de celular de RG/CPF/Certidões)
    for ang in (180, 90, 270):
        # PIL rotate é anti-horário: -ang gira no sentido horário
        img_rot = amostra_0.rotate(-ang, expand=True)
        try:
            txt_r, conf_r = _ocr_com_confianca(img_rot, config, timeout=timeout)
        except Exception:
            continue
        av_r = avaliar_plausibilidade_orientacao(txt_r, conf_r)
        sc_r = float(av_r["score"])
        hits_r = int(av_r["hits_ancora"])
        testados[ang] = sc_r

        if sc_r > melhor_score:
            melhor_score = sc_r
            melhor_hits = hits_r
            melhor_ang = ang

        # Atalho rápido: se 180° já ficou altamente confiável, não precisa gastar tempo em 90°/270°
        if ang == 180 and av_r["orientacao_confiavel"] and hits_r >= av_0["hits_ancora"] + 3:
            break

    # Só aceita girar se houver ganho claro de plausibilidade linguística
    ganho = melhor_score - float(av_0["score"])
    if melhor_ang != 0 and (ganho >= 12.0 or melhor_hits >= int(av_0["hits_ancora"]) + 2):
        return melhor_ang, {
            "acionada": True,
            "angulo": melhor_ang,
            "score_0": av_0["score"],
            "score_novo": round(melhor_score, 2),
            "hits_ancora_novo": melhor_hits,
            "scores_angulos": testados,
        }

    return 0, {
        "acionada": True,
        "angulo": 0,
        "score_0": av_0["score"],
        "scores_angulos": testados,
    }


def processar_imagem(
    caminho_ou_nome: str, imagens_dir: Optional[str] = None, motor: Optional[str] = None
) -> Optional[str]:
    """Processa uma imagem e extrai texto usando OCR.

    Tenta primeiro o pipeline novo (OpenCV: perspectiva, normalização,
    deskew, binarização) e compara as versões cinza e binária, ficando
    com a de maior confiança. Se falhar, usa o pipeline antigo (PIL).

    Args:
        caminho_ou_nome: Caminho completo ou apenas o nome do arquivo.
        imagens_dir: Diretório das imagens (quando caminho_ou_nome é
            apenas o nome).
        motor: Motor OCR a utilizar (Tesseract, EasyOCR, PaddleOCR).
            Se None, usa Tesseract por padrão.

    Returns:
        Texto extraído limpo, ou None se não foi possível extrair.

    Note:
        A confiança do OCR é armazenada internamente e pode ser
        recuperada via :func:`processar_imagem_completo`.
    """
    resultado = processar_imagem_completo(caminho_ou_nome, imagens_dir, motor=motor)
    if resultado is None:
        return None
    return resultado.texto if resultado.texto else None


def processar_imagem_completo(
    caminho_ou_nome: str,
    imagens_dir: Optional[str] = None,
    motor: Optional[str] = None,
    colaborar_ia: bool = False,
) -> Optional[ResultadoOCR]:
    """Processa uma imagem com pré-análise óptica, seleção inteligente de candidatos e revisão fiel opcional."""
    try:
        if imagens_dir and not os.path.isabs(caminho_ou_nome):
            caminho_completo = os.path.join(imagens_dir, caminho_ou_nome)
        else:
            caminho_completo = caminho_ou_nome

        if not os.path.exists(caminho_completo):
            logger.error("Arquivo não encontrado: %s", caminho_completo)
            return None

        # Despacho para outros motores (A2 / Visão Multimodal Local) se fornecido e disponível
        motor_key = (motor or "").strip().lower().replace(" ", "_")
        if motor_key and motor_key != "tesseract":
            try:
                from .ocr_engines import MOTORES
                motor_inst = MOTORES.get(motor_key)
                if motor_inst and motor_inst.disponivel():
                    pre_analise_m: Dict[str, object] = {}
                    tempos: Dict[str, float] = {}
                    if motor_key == "ollama_vision":
                        from PIL import ImageOps
                        with Image.open(caminho_completo) as im_raw:
                            img_alvo = ImageOps.exif_transpose(im_raw).convert("RGB")
                        try:
                            import cv2
                            from .preprocessamento import pre_analisar_imagem
                            img_cv = cv2.imread(caminho_completo)
                            if img_cv is not None:
                                pre_analise_m = pre_analisar_imagem(img_cv)
                        except Exception:
                            pass
                    else:
                        from .preprocessamento import preprocessar_para_ocr
                        res_prep = preprocessar_para_ocr(caminho_completo)
                        img_alvo = res_prep["cinza_normalizada"]
                        tempos = dict(res_prep.get("info", {}).get("tempos_ms", {}))
                        pre_analise_m = res_prep.get("info", {}).get("pre_analise", {})

                    res_m = motor_inst.reconhecer(img_alvo)
                    tempos["ocr"] = res_m.tempo_ms
                    tempos["total"] = round(tempos.get("total_preprocessamento", 0.0) + res_m.tempo_ms, 1)
                    texto_m = limpar_texto_ocr(res_m.texto)
                    diag_m: Dict[str, object] = {
                        "pre_analise": pre_analise_m,
                        "motor": motor_key,
                    }
                    if colaborar_ia and texto_m:
                        from .verificacao import avaliar, revisar_linhas_com_ia
                        av_m = avaliar(texto_m, palavras_confianca=res_m.palavras)
                        texto_m, info_rev = revisar_linhas_com_ia(texto_m, av_m.get("linhas_suspeitas"))
                        diag_m["verificacao"] = av_m
                        diag_m["revisao_ia"] = info_rev
                    try:
                        from . import metricas
                        metricas.registrar(
                            etapa="ocr",
                            provedor=motor_key,
                            latencia_ms=res_m.tempo_ms,
                            status="ok" if texto_m else "vazio",
                            extra={"confianca": res_m.confianca},
                        )
                    except Exception:
                        pass
                    return ResultadoOCR(
                        texto=texto_m,
                        confianca_ocr=round(res_m.confianca, 2),
                        tempos_ms=tempos,
                        diagnostico=diag_m,
                    )
                else:
                    logger.info("Motor %s indisponível no momento; usando fallback Tesseract.", motor_key)
            except Exception as e_motor:
                logger.debug("Motor %s indisponível: %s, usando Tesseract", motor_key, e_motor)

        config = '--oem 3 --psm 3 -l por+eng'
        tempos_ms: Dict[str, float] = {}

        # ---- Pipeline novo (OpenCV + Pré-Análise) ----
        img_adaptativa = None
        img_max_rgb = None
        img_bilateral = None
        img_rgb_orig = None
        try:
            from .preprocessamento import preprocessar_para_ocr, avaliar_plausibilidade_orientacao
            res = preprocessar_para_ocr(caminho_completo)
            img_binaria = res.get("binaria")
            img_cinza = res.get("cinza_normalizada")
            img_adaptativa = res.get("adaptativa")
            img_max_rgb = res.get("max_rgb")
            img_bilateral = res.get("bilateral_clahe")
            img_rgb_orig = res.get("rgb_original")
            info_prep = res.get("info", {})
            tempos_ms.update(info_prep.get("tempos_ms", {}))
            tempos_ms["preprocessamento"] = info_prep.get("tempo_ms", 0.0)
            tempos_ms["osd"] = info_prep.get("tempo_osd_ms", 0.0)
        except Exception as e:
            logger.debug("Pipeline novo falhou, usando antigo: %s", e)
            from .preprocessamento import avaliar_plausibilidade_orientacao
            img_binaria = preprocessar_imagem(caminho_completo)
            img_cinza = None
            info_prep = {}
            tempos_ms["preprocessamento"] = 0.0

        pre_analise = info_prep.get("pre_analise", {}) if isinstance(info_prep, dict) else {}
        perfil = pre_analise.get("perfil", "scan_limpo")

        from .config import get_config_value
        limiar_segunda = float(get_config_value("conf_limiar_segunda_tentativa", 91.0))
        ocr_timeout_s = max(5, int(get_config_value("ocr_timeout_s", 15)))
        tempo_max_ocr_s = max(float(ocr_timeout_s) * 2.5, float(get_config_value("ocr_max_total_s", 35.0)))

        t_ocr_total_0 = time.perf_counter()
        melhor_texto: str = ""
        melhor_conf: float = -1.0
        melhor_palavras: List[Dict[str, object]] = []
        candidato_escolhido = "binaria"

        def _score_candidato(
            txt_cand: str, conf_cand: float, pals_cand: Optional[List[Dict[str, object]]] = None
        ) -> float:
            txt_l = limpar_texto_ocr(txt_cand)
            if not txt_l:
                return -1.0
            try:
                from .verificacao import avaliar
                sc_v = float(avaliar(txt_l, palavras_confianca=pals_cand, registrar_metrica=False).get("score", 0.5))
            except Exception:
                sc_v = 0.5
            try:
                av_o = avaliar_plausibilidade_orientacao(txt_l, conf_cand)
                bonus_anc = min(20.0, float(av_o.get("hits_ancora", 0)) * 3.5)
            except Exception:
                bonus_anc = 0.0
            bonus_len = min(14.0, len(txt_l) / 14.0)
            return (conf_cand * 0.60) + (sc_v * 25.0) + bonus_anc + bonus_len

        # Em documentos texturizados (RG, CNH, Certidão), priorizar canais sem lavagem cv2.divide
        ordem_candidatos = []
        if perfil == "documento_texturizado":
            for nome_c, im_c in (
                ("max_rgb", img_max_rgb),
                ("rgb_original", img_rgb_orig),
                ("bilateral_clahe", img_bilateral),
                ("cinza_normalizada", img_cinza),
                ("adaptativa", img_adaptativa),
                ("binaria", img_binaria),
            ):
                if im_c is not None:
                    ordem_candidatos.append((nome_c, im_c))
        else:
            for nome_c, im_c in (
                ("binaria", img_binaria),
                ("cinza_normalizada", img_cinza),
                ("max_rgb", img_max_rgb),
                ("adaptativa", img_adaptativa),
            ):
                if im_c is not None:
                    ordem_candidatos.append((nome_c, im_c))

        melhor_score_comp = -1.0
        pular_continuos = False
        canais_continuos = {"max_rgb", "rgb_original", "bilateral_clahe", "cinza_normalizada", "adaptativa"}

        for idx_c, (nome_cand, img_cand) in enumerate(ordem_candidatos):
            if pular_continuos and nome_cand in canais_continuos:
                continue
            if idx_c > 0 and (time.perf_counter() - t_ocr_total_0) >= tempo_max_ocr_s:
                logger.warning("Orçamento de tempo OCR atingido em %s; encerrando competição.", os.path.basename(caminho_completo))
                break
            txt_atual_l = limpar_texto_ocr(melhor_texto)
            if idx_c > 0 and melhor_conf >= limiar_segunda and len(txt_atual_l) >= 60:
                break
            # Em documentos texturizados, encerrar após os 3 canais principais se já há boa leitura
            if perfil == "documento_texturizado" and idx_c >= 3 and melhor_conf >= 62.0 and len(txt_atual_l) >= 80:
                break
            if idx_c > 0 and melhor_conf >= 78.0 and len(txt_atual_l) >= 180:
                try:
                    if avaliar_plausibilidade_orientacao(txt_atual_l, melhor_conf).get("orientacao_confiavel"):
                        break
                except Exception:
                    pass
            try:
                txt_c, conf_c, pals_c = _ocr_com_dados(img_cand, config, timeout=ocr_timeout_s)
            except RuntimeError as err_ocr:
                logger.warning("Timeout/erro Tesseract em '%s' (%s): %s", nome_cand, os.path.basename(caminho_completo), err_ocr)
                if nome_cand in canais_continuos:
                    pular_continuos = True
                continue
            except Exception:
                txt_c, conf_c, pals_c = "", 0.0, []
            sc_c = _score_candidato(txt_c, conf_c, pals_c)
            if sc_c > melhor_score_comp:
                melhor_score_comp = sc_c
                melhor_texto = txt_c or ""
                melhor_conf = conf_c
                melhor_palavras = pals_c
                candidato_escolhido = nome_cand

        tempo_ocr = round((time.perf_counter() - t_ocr_total_0) * 1000, 1)
        tempos_ms["ocr"] = tempo_ocr

        # ---- Auto-Rotação por Plausibilidade Linguística (0° / 180° / 90° / 270°) ----
        info_autorot: Dict[str, object] = {"acionada": False, "angulo": 0}
        # Se canais contínuos sofreram timeout na 1ª tentativa, usar binaria como referência rápida
        img_ref_rot = (
            img_binaria
            if (pular_continuos and img_binaria is not None)
            else next((im for im in (img_max_rgb, img_rgb_orig, img_cinza, img_binaria) if im is not None), None)
        )
        if img_ref_rot is not None:
            t_rot0 = time.perf_counter()
            ang_melhor, info_autorot = _descobrir_melhor_rotacao_plausivel(
                img_ref_rot, melhor_texto, melhor_conf, timeout=min(10, ocr_timeout_s)
            )
            if ang_melhor in (90, 180, 270):
                cands_rot = (
                    [("binaria", img_binaria)]
                    if (pular_continuos and img_binaria is not None)
                    else ordem_candidatos[:2]
                )
                for nome_cand, img_cand in cands_rot:
                    if img_cand is None:
                        continue
                    img_girada = img_cand.rotate(-ang_melhor, expand=True)
                    try:
                        txt_g, conf_g, pals_g = _ocr_com_dados(img_girada, config, timeout=ocr_timeout_s)
                    except Exception:
                        continue
                    sc_g = _score_candidato(txt_g, conf_g, pals_g)
                    if sc_g > melhor_score_comp or int(info_autorot.get("hits_ancora_novo", 0)) >= 2:
                        melhor_score_comp = max(melhor_score_comp, sc_g)
                        melhor_texto = txt_g or ""
                        melhor_conf = conf_g
                        melhor_palavras = pals_g
                        candidato_escolhido = f"{nome_cand}_rot{ang_melhor}"
                        if melhor_conf >= 82.0 and len(limpar_texto_ocr(melhor_texto)) >= 60:
                            break
            tempo_autorot = round((time.perf_counter() - t_rot0) * 1000, 1)
            if info_autorot.get("acionada"):
                tempos_ms["auto_rotacao"] = tempo_autorot

        tempos_ms["total"] = round(
            tempos_ms.get("preprocessamento", 0.0)
            + tempos_ms.get("ocr", 0.0)
            + tempos_ms.get("auto_rotacao", 0.0),
            1,
        )

        texto_limpo = limpar_texto_ocr(melhor_texto)

        # Resgate multi-PSM: fotos com tabelas, carimbos, RG/CNH ou texto esparso costumam falhar no PSM 3
        if melhor_conf < 65.0 or len(texto_limpo) < 60:
            cands_resgate = []
            for nm_r, im_r in (
                ("binaria", img_binaria),
                ("cinza_normalizada", img_cinza),
                ("max_rgb", img_max_rgb),
            ):
                if im_r is not None:
                    cands_resgate.append((nm_r, im_r))
                if len(cands_resgate) >= 2:
                    break

            for nm_r, im_r in cands_resgate:
                for psm in (11, 6):
                    if (time.perf_counter() - t_ocr_total_0) >= tempo_max_ocr_s:
                        break
                    try:
                        cfg_r = f"--oem 3 --psm {psm} -l por+eng"
                        txt_r, conf_r, pals_r = _ocr_com_dados(im_r, cfg_r, timeout=min(10, ocr_timeout_s))
                        txt_r_limpo = limpar_texto_ocr(txt_r or "")
                        if not txt_r_limpo:
                            continue
                        sc_r = _score_candidato(txt_r, conf_r, pals_r)
                        ganho_real = (
                            len(txt_r_limpo) > max(len(texto_limpo) * 1.6, len(texto_limpo) + 80)
                            and conf_r >= 35.0
                        )
                        if sc_r > melhor_score_comp or ganho_real:
                            melhor_score_comp = max(melhor_score_comp, sc_r)
                            texto_limpo = txt_r_limpo
                            melhor_texto = txt_r
                            melhor_conf = conf_r
                            melhor_palavras = pals_r
                            candidato_escolhido = f"{nm_r}_psm{psm}"
                    except Exception:
                        continue

        # Fallback extremo: se ainda ficou muito curto, tentar imagem original com PSM 6
        if len(texto_limpo) < 40:
            try:
                pil_original = ImageOps.exif_transpose(Image.open(caminho_completo)).convert("RGB")
                texto_alt, conf_alt, pals_alt = _ocr_com_dados(
                    pil_original, '--oem 3 --psm 6 -l por+eng', timeout=ocr_timeout_s
                )
                texto_alt_limpo = limpar_texto_ocr(texto_alt or "")
                if len(texto_alt_limpo) > len(texto_limpo):
                    texto_limpo = texto_alt_limpo
                    melhor_conf = conf_alt
                    melhor_palavras = pals_alt
                    candidato_escolhido = "original_psm6"
            except Exception:
                pass

        diagnostico: Dict[str, object] = {
            "pre_analise": pre_analise,
            "candidato_escolhido": candidato_escolhido,
            "auto_rotacao": info_autorot,
            "motor": "tesseract",
        }

        if texto_limpo:
            try:
                from .verificacao import avaliar, revisar_linhas_com_ia
                av = avaliar(texto_limpo, palavras_confianca=melhor_palavras)
                diagnostico["verificacao"] = {
                    "score": av.get("score", 0.0),
                    "integridade_status": av.get("integridade_status", "MEDIA"),
                    "pct_palavras_baixa_conf": av.get("pct_palavras_baixa_conf", 0.0),
                    "linhas_suspeitas_qtd": len(av.get("linhas_suspeitas", [])),
                }
                if colaborar_ia and av.get("linhas_suspeitas"):
                    t_ia0 = time.perf_counter()
                    texto_limpo, info_rev = revisar_linhas_com_ia(texto_limpo, av.get("linhas_suspeitas"))
                    tempos_ms["revisao_ia"] = round((time.perf_counter() - t_ia0) * 1000, 1)
                    diagnostico["revisao_ia"] = info_rev
            except Exception:
                pass

        # Registrar em métricas se disponível
        try:
            from . import metricas
            metricas.registrar(
                etapa="ocr",
                provedor="tesseract",
                modelo="por+eng",
                latencia_ms=tempo_ocr,
                status="ok" if texto_limpo else "falha",
                extra={"tempos_ms": tempos_ms, "confianca": melhor_conf, "perfil": perfil}
            )
        except Exception:
            pass

        if not texto_limpo:
            return None

        return ResultadoOCR(
            texto=texto_limpo,
            confianca_ocr=round(melhor_conf, 2),
            tempos_ms=tempos_ms,
            diagnostico=diagnostico,
        )

    except Exception as e:
        logger.error("Erro ao processar imagem %s: %s", caminho_ou_nome, e)
        return None



def processar_documento(caminho_completo: str, callback_progresso: Optional[Callable] = None) -> Optional[str]:
    """
    Processa qualquer documento (imagem ou PDF) de forma unificada.
    """
    if not os.path.exists(caminho_completo):
        return None

    ext = os.path.splitext(caminho_completo)[1].lower()

    if ext == '.pdf':
        try:
            from .pdf_tools import extract_pdf_text
            return extract_pdf_text(caminho_completo, callback_progresso=callback_progresso)
        except Exception as e:
            print(f"Erro ao processar PDF {caminho_completo}: {e}")
            return None
    else:
        return processar_imagem(caminho_completo)


def criar_imagem_teste() -> bool:
    """Cria uma imagem de teste simulando um documento nítido."""
    try:
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        imagens_dir = os.path.join(project_root, "imagens")
        os.makedirs(imagens_dir, exist_ok=True)

        img = Image.new('RGB', (1600, 1000), color='white')
        d = ImageDraw.Draw(img)

        fonte = None
        possiveis_fontes = [
            r"C:\Windows\Fonts\arial.ttf",
            r"C:\Windows\Fonts\calibri.ttf",
            r"C:\Windows\Fonts\segoeui.ttf",
            "arial.ttf"
        ]
        for fpath in possiveis_fontes:
            try:
                fonte = ImageFont.truetype(fpath, 36)
                break
            except Exception:
                fonte = None

        if fonte is None:
            fonte = ImageFont.load_default()

        texto = """DOCUMENTO DE IDENTIFICACAO OFICIAL
Nome: Maria Oliveira Santos
CPF: 987.654.321-00
RG: 12.345.678-9
Data de Nascimento: 20/07/1985
Orgao Emissor: SSP-MT
Cidade: Barra do Bugres-MT

INFORMACOES DO SISTEMA OCR:
Este eh um documento de teste para validacao
do sistema de reconhecimento optico de caracteres.
Projeto de Estagio em Ciencia da Computacao."""

        linhas = texto.split('\n')
        y_pos = 50
        try:
            bbox = fonte.getbbox("Ay")
            line_height = (bbox[3] - bbox[1]) + 14
        except Exception:
            line_height = 48

        for linha in linhas:
            d.text((50, y_pos), linha, fill='black', font=fonte)
            y_pos += line_height

        caminho_salvar = os.path.join(imagens_dir, "documento_teste.png")
        img.save(caminho_salvar, 'PNG', dpi=(300, 300))
        return True

    except Exception as e:
        print(f"Erro ao criar imagem teste: {e}")
        return False


def listar_imagens(imagens_dir: str) -> List[str]:
    """Lista todos os arquivos de imagem e PDF na pasta especificada."""
    extensoes = ['.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.webp', '.pdf']
    arquivos = []

    try:
        if not os.path.isdir(imagens_dir):
            return []
        for arquivo in os.listdir(imagens_dir):
            if any(arquivo.lower().endswith(ext) for ext in extensoes):
                caminho = os.path.join(imagens_dir, arquivo)
                if os.path.isfile(caminho) and os.path.getsize(caminho) > 0:
                    arquivos.append(arquivo)
    except Exception as e:
        print(f"Erro ao listar imagens: {e}")

    return sorted(arquivos)


def listar_documentos(pasta_caminho: str) -> Tuple[List[str], List[str]]:
    """Lista imagens e PDFs separadamente de uma pasta."""
    extensoes_imagem = ['.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.webp']
    extensoes_pdf = ['.pdf']
    imagens = []
    pdfs = []

    try:
        if not os.path.isdir(pasta_caminho):
            return [], []

        for arquivo in os.listdir(pasta_caminho):
            caminho_completo = os.path.join(pasta_caminho, arquivo)
            if not os.path.isfile(caminho_completo) or os.path.getsize(caminho_completo) == 0:
                continue

            if any(arquivo.lower().endswith(ext) for ext in extensoes_imagem):
                imagens.append(arquivo)
            elif any(arquivo.lower().endswith(ext) for ext in extensoes_pdf):
                pdfs.append(arquivo)

    except Exception as e:
        print(f"Erro ao listar documentos: {e}")

    return sorted(imagens), sorted(pdfs)


def processar_pasta(pasta_caminho: str, resultados_dir: str, callback_progresso: Optional[Callable] = None) -> Dict:
    """
    Processa todos os documentos (imagens e PDFs) de uma pasta de forma resiliente.
    """
    resultados = {
        'sucesso': [],
        'erro': [],
        'total': 0
    }

    imagens, pdfs = listar_documentos(pasta_caminho)
    todos_documentos = [(arq, 'imagem') for arq in imagens] + [(arq, 'pdf') for arq in pdfs]
    total_docs = len(todos_documentos)
    resultados['total'] = total_docs

    if total_docs == 0:
        return resultados

    for idx, (nome_arquivo, tipo) in enumerate(todos_documentos, start=1):
        caminho_completo = os.path.join(pasta_caminho, nome_arquivo)
        if callback_progresso:
            try:
                callback_progresso(total_docs, idx, nome_arquivo)
            except Exception:
                pass

        try:
            if tipo == 'imagem':
                texto = processar_imagem(caminho_completo)
            else:
                from .pdf_tools import extract_pdf_text
                texto = extract_pdf_text(caminho_completo)

            if texto and texto.strip():
                resultados['sucesso'].append((nome_arquivo, texto.strip()))
            else:
                resultados['erro'].append((nome_arquivo, "Nenhum texto pôde ser detectado"))

        except Exception as e:
            resultados['erro'].append((nome_arquivo, str(e)))

    return resultados