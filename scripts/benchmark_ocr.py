"""Script de benchmark comparativo de OCR (Pipeline Antigo vs Novo).

Compara o pipeline legado (PIL) com o pipeline avançado (OpenCV)
avaliando tempo de execução, confiança do Tesseract e taxas de erro
CER (Character Error Rate) e WER (Word Error Rate) via jiwer.
"""
from __future__ import annotations

import argparse
import csv
import os
import re
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import jiwer
from PIL import Image

# Garantir que o pacote 'codigo' possa ser importado
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from codigo.ocr_funcoes import (
    _ocr_com_confianca,
    corrigir_orientacao,
    limpar_texto_ocr,
    preprocessar_imagem,
)
from codigo.preprocessamento import preprocessar_para_ocr
from codigo.tesseract_config import apply_to_environment

apply_to_environment()

EXTENSOES_IMAGEM = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".webp"}


def normalizar_texto(texto: str) -> str:
    """Normaliza texto para cálculo de CER e WER.

    Converte para minúsculas, substitui múltiplos espaços/quebras por um
    único espaço e remove espaços nas bordas.
    """
    if not texto:
        return ""
    texto = texto.lower()
    texto = re.sub(r"\s+", " ", texto)
    return texto.strip()


def calcular_metricas(gabarito: str, hipotese: str) -> Tuple[float, float]:
    """Calcula CER (taxa de erro de caractere) e WER (palavra) com jiwer."""
    ref_norm = normalizar_texto(gabarito)
    hip_norm = normalizar_texto(hipotese)

    if not ref_norm:
        cer = 0.0 if not hip_norm else 1.0
        wer = 0.0 if not hip_norm else 1.0
    elif not hip_norm:
        cer = 1.0
        wer = 1.0
    else:
        cer = float(jiwer.cer(ref_norm, hip_norm))
        wer = float(jiwer.wer(ref_norm, hip_norm))

    return round(cer, 4), round(wer, 4)


def executar_pipeline_antigo(caminho_imagem: str) -> Dict[str, Any]:
    """Executa o pipeline legado baseado em PIL (autocontraste + sharpen)."""
    t0 = time.perf_counter()
    config = "--oem 3 --psm 3 -l por+eng"

    img_proc = preprocessar_imagem(caminho_imagem)
    if img_proc is None:
        try:
            img_proc = Image.open(caminho_imagem)
            img_proc = corrigir_orientacao(img_proc)
        except Exception:
            img_proc = None

    if img_proc is None:
        texto = ""
        conf = 0.0
    else:
        try:
            texto_bruto, conf = _ocr_com_confianca(img_proc, config)
            texto = limpar_texto_ocr(texto_bruto)
        except Exception:
            texto = ""
            conf = 0.0

    tempo_ms = round((time.perf_counter() - t0) * 1000, 1)

    return {
        "texto": texto,
        "conf_media": round(max(0.0, conf), 2),
        "tempo_ms": tempo_ms,
        "documento_detectado": False,
        "rotacao_osd": 0,
        "angulo_deskew": 0.0,
    }


def executar_pipeline_novo(
    caminho_imagem: str, salvar_etapas_dir: Optional[str] = None
) -> Dict[str, Any]:
    """Executa o pipeline novo baseado em OpenCV (perspectiva, iluminação, deskew)."""
    t0 = time.perf_counter()
    config = "--oem 3 --psm 3 -l por+eng"

    try:
        res = preprocessar_para_ocr(
            caminho_imagem, salvar_etapas_dir=salvar_etapas_dir
        )
        img_binaria = res.get("binaria")
        img_cinza = res.get("cinza_normalizada")
        info = res.get("info", {})
    except Exception:
        img_binaria = preprocessar_imagem(caminho_imagem)
        img_cinza = None
        info = {}

    from codigo.config import get_config_value
    limiar_segunda = float(get_config_value("conf_limiar_segunda_tentativa", 91.0))

    melhor_texto = ""
    melhor_conf = -1.0

    if img_binaria is not None:
        try:
            texto_bin, conf_bin = _ocr_com_confianca(img_binaria, config)
        except Exception:
            texto_bin, conf_bin = "", 0.0
        melhor_texto, melhor_conf = texto_bin, conf_bin

    if melhor_conf < limiar_segunda and img_cinza is not None:
        try:
            texto_cinza, conf_cinza = _ocr_com_confianca(img_cinza, config)
        except Exception:
            texto_cinza, conf_cinza = "", 0.0
        if conf_cinza > melhor_conf:
            melhor_texto, melhor_conf = texto_cinza, conf_cinza

    texto_limpo = limpar_texto_ocr(melhor_texto)

    # Fallback se texto for muito curto
    if len(texto_limpo) < 25:
        try:
            pil_original = Image.open(caminho_imagem)
            pil_original = corrigir_orientacao(pil_original)
            texto_alt, conf_alt = _ocr_com_confianca(pil_original, config)
            texto_alt_limpo = limpar_texto_ocr(texto_alt or "")
            if len(texto_alt_limpo) > len(texto_limpo):
                texto_limpo = texto_alt_limpo
                melhor_conf = conf_alt
        except Exception:
            pass

    tempo_ms = round((time.perf_counter() - t0) * 1000, 1)

    return {
        "texto": texto_limpo,
        "conf_media": round(max(0.0, melhor_conf), 2),
        "tempo_ms": tempo_ms,
        "documento_detectado": bool(info.get("documento_detectado", False)),
        "rotacao_osd": int(info.get("rotacao_osd", 0)),
        "angulo_deskew": float(info.get("angulo_deskew", 0.0)),
    }


def rodar_benchmark(
    imagens_dir: Path,
    gabarito_dir: Path,
    saida_csv: Path,
    salvar_etapas: bool = False,
    etapas_dir: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Executa o benchmark sobre todas as imagens que possuem gabarito."""
    if not imagens_dir.exists():
        print(f"❌ Pasta de imagens não encontrada: {imagens_dir}")
        return []

    if not gabarito_dir.exists():
        print(f"❌ Pasta de gabarito não encontrada: {gabarito_dir}")
        return []

    arquivos = sorted([
        f for f in imagens_dir.iterdir()
        if f.is_file() and f.suffix.lower() in EXTENSOES_IMAGEM
    ])

    if not arquivos:
        print(f"⚠️ Nenhuma imagem encontrada em {imagens_dir}")
        return []

    resultados: List[Dict[str, Any]] = []
    saida_csv.parent.mkdir(parents=True, exist_ok=True)

    if salvar_etapas and etapas_dir:
        etapas_dir.mkdir(parents=True, exist_ok=True)

    print("=" * 70)
    print("🚀 INICIANDO BENCHMARK OCR (Antigo vs Novo)")
    print(f"📂 Imagens : {imagens_dir} ({len(arquivos)} arquivos)")
    print(f"📝 Gabarito: {gabarito_dir}")
    print(f"📊 Saída   : {saida_csv}")
    print("=" * 70)

    for idx, arq_img in enumerate(arquivos, start=1):
        nome_base = arq_img.stem
        arq_gab = gabarito_dir / f"{nome_base}.txt"

        if not arq_gab.exists():
            print(f"[{idx}/{len(arquivos)}] ⚠️ {arq_img.name}: Gabarito não encontrado ({arq_gab.name}), pulando.")
            continue

        try:
            gabarito = arq_gab.read_text(encoding="utf-8")
        except Exception as e:
            print(f"[{idx}/{len(arquivos)}] ❌ Erro ao ler gabarito {arq_gab.name}: {e}")
            continue

        print(f"[{idx}/{len(arquivos)}] 📄 Processando {arq_img.name}...")

        # 1. Variante Antigo
        res_antigo = executar_pipeline_antigo(str(arq_img))
        cer_ant, wer_ant = calcular_metricas(gabarito, res_antigo["texto"])
        resultados.append({
            "arquivo": arq_img.name,
            "variante": "antigo",
            "tempo_ms": res_antigo["tempo_ms"],
            "conf_media": res_antigo["conf_media"],
            "cer": cer_ant,
            "wer": wer_ant,
            "documento_detectado": res_antigo["documento_detectado"],
            "rotacao_osd": res_antigo["rotacao_osd"],
            "angulo_deskew": res_antigo["angulo_deskew"],
        })

        # 2. Variante Novo
        pasta_etapa = str(etapas_dir) if (salvar_etapas and etapas_dir) else None
        res_novo = executar_pipeline_novo(str(arq_img), salvar_etapas_dir=pasta_etapa)
        cer_nov, wer_nov = calcular_metricas(gabarito, res_novo["texto"])
        resultados.append({
            "arquivo": arq_img.name,
            "variante": "novo",
            "tempo_ms": res_novo["tempo_ms"],
            "conf_media": res_novo["conf_media"],
            "cer": cer_nov,
            "wer": wer_nov,
            "documento_detectado": res_novo["documento_detectado"],
            "rotacao_osd": res_novo["rotacao_osd"],
            "angulo_deskew": res_novo["angulo_deskew"],
        })

        ganho_cer = round((cer_ant - cer_nov) * 100, 2)
        print(
            f"   - Antigo: tempo={res_antigo['tempo_ms']}ms | conf={res_antigo['conf_media']}% | CER={cer_ant:.4f} | WER={wer_ant:.4f}\n"
            f"   - Novo  : tempo={res_novo['tempo_ms']}ms | conf={res_novo['conf_media']}% | CER={cer_nov:.4f} | WER={wer_nov:.4f} "
            f"(ΔCER: {'-' if ganho_cer >= 0 else '+'}{abs(ganho_cer):.2f}%)"
        )

    # Gravar CSV
    colunas = [
        "arquivo",
        "variante",
        "tempo_ms",
        "conf_media",
        "cer",
        "wer",
        "documento_detectado",
        "rotacao_osd",
        "angulo_deskew",
    ]
    with open(saida_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=colunas)
        writer.writeheader()
        writer.writerows(resultados)

    print(f"\n💾 Resultados salvos com sucesso em: {saida_csv}")
    imprimir_relatorio(resultados)
    return resultados


def imprimir_relatorio(resultados: List[Dict[str, Any]]) -> None:
    """Imprime métricas consolidadas (média, mediana e critérios TCC) por variante."""
    if not resultados:
        return

    variantes = sorted({r["variante"] for r in resultados})

    print("\n" + "=" * 70)
    print("📈 RELATÓRIO CONSOLIDADO DO BENCHMARK")
    print("=" * 70)

    for var in variantes:
        itens = [r for r in resultados if r["variante"] == var]
        if not itens:
            continue

        tempos = [r["tempo_ms"] for r in itens]
        confs = [r["conf_media"] for r in itens]
        cers = [r["cer"] for r in itens]
        wers = [r["wer"] for r in itens]

        # Critérios TCC: tempo < 15.000 ms e acurácia (1 - CER) >= 0.85
        atende_tcc = [
            r for r in itens
            if r["tempo_ms"] < 15000 and (1.0 - r["cer"]) >= 0.85
        ]
        pct_tcc = (len(atende_tcc) / len(itens)) * 100.0

        detectados = sum(1 for r in itens if r["documento_detectado"])
        pct_det = (detectados / len(itens)) * 100.0

        print(f"\n🔹 Variante: [{var.upper()}] (n = {len(itens)})")
        print(f"   • Tempo (ms)       : Média = {statistics.mean(tempos):.1f} | Mediana = {statistics.median(tempos):.1f}")
        print(f"   • Confiança Tesseract: Média = {statistics.mean(confs):.2f}% | Mediana = {statistics.median(confs):.2f}%")
        print(f"   • CER (erro caractere): Média = {statistics.mean(cers):.4f} | Mediana = {statistics.median(cers):.4f}")
        print(f"   • WER (erro palavra)  : Média = {statistics.mean(wers):.4f} | Mediana = {statistics.median(wers):.4f}")
        print(f"   • Acurácia média (1-CER): {round((1.0 - statistics.mean(cers)) * 100, 2)}%")
        if var == "novo":
            print(f"   • Documentos detectados: {detectados}/{len(itens)} ({pct_det:.1f}%)")
        print(f"   ⭐ Critério TCC (Tempo < 15s e Acurácia ≥ 85%): {len(atende_tcc)}/{len(itens)} ({pct_tcc:.1f}%)")

    print("=" * 70)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Executa o benchmark de OCR comparando pipeline antigo e novo."
    )
    parser.add_argument(
        "--dataset-dir",
        type=str,
        default=str(_ROOT / "dataset"),
        help="Diretório raiz do dataset.",
    )
    parser.add_argument(
        "--imagens-dir",
        type=str,
        default=None,
        help="Diretório de imagens (padrão: <dataset-dir>/imagens).",
    )
    parser.add_argument(
        "--gabarito-dir",
        type=str,
        default=None,
        help="Diretório de gabaritos (padrão: <dataset-dir>/gabarito).",
    )
    parser.add_argument(
        "--saida-csv",
        type=str,
        default=str(_ROOT / "resultados" / "benchmark.csv"),
        help="Caminho do arquivo CSV de saída.",
    )
    parser.add_argument(
        "--salvar-etapas",
        action="store_true",
        help="Salva imagens intermediárias do pipeline novo em resultados/etapas/.",
    )
    parser.add_argument(
        "--etapas-dir",
        type=str,
        default=str(_ROOT / "resultados" / "etapas"),
        help="Diretório para salvar as imagens intermediárias.",
    )

    args = parser.parse_args()

    dataset_root = Path(args.dataset_dir)
    imagens_dir = Path(args.imagens_dir) if args.imagens_dir else dataset_root / "imagens"
    gabarito_dir = Path(args.gabarito_dir) if args.gabarito_dir else dataset_root / "gabarito"
    saida_csv = Path(args.saida_csv)
    etapas_dir = Path(args.etapas_dir)

    rodar_benchmark(
        imagens_dir=imagens_dir,
        gabarito_dir=gabarito_dir,
        saida_csv=saida_csv,
        salvar_etapas=args.salvar_etapas,
        etapas_dir=etapas_dir,
    )


if __name__ == "__main__":
    main()
