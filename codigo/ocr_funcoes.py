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
        osd = pytesseract.image_to_osd(img_corrigida)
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


def _ocr_com_confianca(
    img: Image.Image, config: str = '--oem 3 --psm 3 -l por+eng'
) -> Tuple[str, float]:
    """Executa OCR em passada única e retorna (texto, confianca_media_0_a_100).

    Usa image_to_data e reconstrói o texto agrupando por (block_num, par_num, line_num)
    para evitar a execução redundante de image_to_string.
    """
    try:
        out = pytesseract.run_and_get_multiple_output(
            img, extensions=['txt', 'tsv'], config=config
        )
        if out and len(out) >= 2:
            txt = out[0].decode('utf-8', errors='replace') if isinstance(out[0], bytes) else str(out[0])
            tsv = out[1].decode('utf-8', errors='replace') if isinstance(out[1], bytes) else str(out[1])
            confs = []
            for line in tsv.splitlines()[1:]:
                parts = line.split('\t')
                if len(parts) >= 11:
                    conf_str = parts[10].strip()
                    text_str = parts[11].strip() if len(parts) > 11 else ""
                    if text_str and conf_str:
                        try:
                            c = float(conf_str)
                            if c >= 0:
                                confs.append(c)
                        except ValueError:
                            pass
            conf_media = (sum(confs) / len(confs)) if confs else 0.0
            return txt, conf_media
    except Exception:
        pass

    d = pytesseract.image_to_data(
        img, config=config, output_type=pytesseract.Output.DICT
    )
    confs = [
        float(c)
        for c, t in zip(d["conf"], d["text"])
        if str(t).strip() and float(c) >= 0
    ]
    conf_media = (sum(confs) / len(confs)) if confs else 0.0

    lines: Dict[Tuple[int, int, int], List[str]] = {}
    for b, p, l, t in zip(d["block_num"], d["par_num"], d["line_num"], d["text"]):
        w = str(t).strip()
        if w:
            lines.setdefault((b, p, l), []).append(w)

    cur_block, cur_par = None, None
    out_lines: List[str] = []
    for (b, p, l), words in lines.items():
        if cur_block is not None and b != cur_block:
            out_lines.append("")
        elif cur_par is not None and p != cur_par:
            out_lines.append("")
        out_lines.append(" ".join(words))
        cur_block, cur_par = b, p

    texto = "\n".join(out_lines)
    return texto, conf_media


def _descobrir_melhor_rotacao_plausivel(
    img_base: Image.Image,
    texto_0: str,
    conf_0: float,
    config: str = '--oem 3 --psm 6 -l por+eng',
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
            txt_r, conf_r = _ocr_com_confianca(img_rot, config)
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
        try:
            from .preprocessamento import preprocessar_para_ocr
            res = preprocessar_para_ocr(caminho_completo)
            img_binaria = res.get("binaria")
            img_cinza = res.get("cinza_normalizada")
            img_adaptativa = res.get("adaptativa")
            info_prep = res.get("info", {})
            tempos_ms.update(info_prep.get("tempos_ms", {}))
            tempos_ms["preprocessamento"] = info_prep.get("tempo_ms", 0.0)
            tempos_ms["osd"] = info_prep.get("tempo_osd_ms", 0.0)
        except Exception as e:
            logger.debug("Pipeline novo falhou, usando antigo: %s", e)
            img_binaria = preprocessar_imagem(caminho_completo)
            img_cinza = None
            info_prep = {}
            tempos_ms["preprocessamento"] = 0.0

        pre_analise = info_prep.get("pre_analise", {}) if isinstance(info_prep, dict) else {}
        perfil = pre_analise.get("perfil", "scan_limpo")

        from .config import get_config_value
        limiar_segunda = float(get_config_value("conf_limiar_segunda_tentativa", 91.0))

        t_ocr_total_0 = time.perf_counter()
        melhor_texto: str = ""
        melhor_conf: float = -1.0
        candidato_escolhido = "binaria"

        def _score_candidato(txt_cand: str, conf_cand: float) -> float:
            txt_l = limpar_texto_ocr(txt_cand)
            if not txt_l:
                return -1.0
            try:
                from .verificacao import avaliar
                sc_v = float(avaliar(txt_l).get("score", 0.5))
                return (conf_cand * 0.70) + (sc_v * 30.0)
            except Exception:
                return conf_cand

        # Em documentos texturizados (RG, CNH, Certidão), testar cinza_normalizada primeiro pois Otsu pode borrar fundo
        ordem_candidatos = []
        if perfil == "documento_texturizado":
            if img_cinza is not None:
                ordem_candidatos.append(("cinza_normalizada", img_cinza))
            if img_adaptativa is not None:
                ordem_candidatos.append(("adaptativa", img_adaptativa))
            if img_binaria is not None:
                ordem_candidatos.append(("binaria", img_binaria))
        else:
            if img_binaria is not None:
                ordem_candidatos.append(("binaria", img_binaria))
            if img_cinza is not None:
                ordem_candidatos.append(("cinza_normalizada", img_cinza))
            if img_adaptativa is not None:
                ordem_candidatos.append(("adaptativa", img_adaptativa))

        melhor_score_comp = -1.0
        for idx_c, (nome_cand, img_cand) in enumerate(ordem_candidatos):
            if idx_c > 0 and melhor_conf >= limiar_segunda:
                break
            try:
                txt_c, conf_c = _ocr_com_confianca(img_cand, config)
            except Exception:
                txt_c, conf_c = "", 0.0
            sc_c = _score_candidato(txt_c, conf_c)
            if sc_c > melhor_score_comp:
                melhor_score_comp = sc_c
                melhor_texto = txt_c or ""
                melhor_conf = conf_c
                candidato_escolhido = nome_cand

        tempo_ocr = round((time.perf_counter() - t_ocr_total_0) * 1000, 1)
        tempos_ms["ocr"] = tempo_ocr

        # ---- Auto-Rotação por Plausibilidade Linguística (0° / 180° / 90° / 270°) ----
        info_autorot: Dict[str, object] = {"acionada": False, "angulo": 0}
        img_ref_rot = img_cinza if img_cinza is not None else img_binaria
        if img_ref_rot is not None:
            t_rot0 = time.perf_counter()
            ang_melhor, info_autorot = _descobrir_melhor_rotacao_plausivel(
                img_ref_rot, melhor_texto, melhor_conf
            )
            if ang_melhor in (90, 180, 270):
                # Girar os candidatos de alta resolução no ângulo descoberto e reextrair
                for nome_cand, img_cand in ordem_candidatos:
                    if img_cand is None:
                        continue
                    img_girada = img_cand.rotate(-ang_melhor, expand=True)
                    try:
                        txt_g, conf_g = _ocr_com_confianca(img_girada, config)
                    except Exception:
                        continue
                    sc_g = _score_candidato(txt_g, conf_g)
                    if sc_g > melhor_score_comp or int(info_autorot.get("hits_ancora_novo", 0)) >= 2:
                        melhor_score_comp = max(melhor_score_comp, sc_g)
                        melhor_texto = txt_g or ""
                        melhor_conf = conf_g
                        candidato_escolhido = f"{nome_cand}_rot{ang_melhor}"
                        if melhor_conf >= limiar_segunda:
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

        # Fallback: se o texto ficou muito curto, tentar imagem original com PSM 6 (bloco esparso/cartão)
        if len(texto_limpo) < 25:
            try:
                pil_original = Image.open(caminho_completo)
                pil_original = corrigir_orientacao(pil_original)
                texto_alt, conf_alt = _ocr_com_confianca(pil_original, '--oem 3 --psm 6 -l por+eng')
                texto_alt_limpo = limpar_texto_ocr(texto_alt or "")
                if len(texto_alt_limpo) > len(texto_limpo):
                    texto_limpo = texto_alt_limpo
                    melhor_conf = conf_alt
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
                av = avaliar(texto_limpo)
                diagnostico["verificacao"] = {
                    "score": av.get("score", 0.0),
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