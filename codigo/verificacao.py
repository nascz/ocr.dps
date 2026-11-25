"""Avaliação determinística de confiabilidade do texto extraído por OCR.

Calcula um score barato (0.0 a 1.0) sem chamar LLM, combinando:
1. Confiança média reportada pelo motor OCR (quando disponível).
2. Proporção de palavras acima do limiar mínimo de confiança.
3. Proporção de tokens plausíveis em português/numéricos.
4. Proporção de linhas limpas (sem excesso de símbolos/ruído).

Identifica as linhas suspeitas para que apenas elas precisem de revisão humana
ou de verificação direcionada por LLM, evitando o envio do documento inteiro.
"""
from __future__ import annotations

import logging
import os
import re
import time
from typing import Any, Dict, List, Optional, Set

logger = logging.getLogger(__name__)

# Pesos ajustáveis do score composto (devem somar 1.0 quando confiança OCR está presente)
PESO_CONFIANCA_MEDIA: float = 0.35
PESO_PALAVRAS_CONFIAVEIS: float = 0.25
PESO_TOKENS_PLAUSIVEIS: float = 0.25
PESO_LINHAS_LIMPAS: float = 0.15

# Limiar padrão de confiança de palavra (0-100)
LIMIAR_CONFIANCA_PALAVRA: float = 60.0

_REGEX_TOKEN_PLAUSIVEL = re.compile(
    r"^(?:[a-zA-ZáéíóúâêîôûãõçÁÉÍÓÚÂÊÎÔÛÃÕÇ]{2,28}"
    r"|\d+(?:[.,/:-]\d+)*%?"
    r"|[a-zA-Z]{1,3}\.?)$"
)
_REGEX_LETRAS_DIGITOS = re.compile(r"[a-zA-Z0-9áéíóúâêîôûãõçÁÉÍÓÚÂÊÎÔÛÃÕÇ]")

_VOCAB_CACHE: Optional[Set[str]] = None


def _carregar_vocabulario_opcional() -> Set[str]:
    """Carrega lista opcional de palavras em dados/ se existir no repositório."""
    global _VOCAB_CACHE
    if _VOCAB_CACHE is not None:
        return _VOCAB_CACHE

    palavras: Set[str] = set()
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    dados_dir = os.path.join(raiz, "dados")
    if os.path.isdir(dados_dir):
        for nome in os.listdir(dados_dir):
            if nome.endswith(".txt"):
                caminho = os.path.join(dados_dir, nome)
                try:
                    with open(caminho, "r", encoding="utf-8", errors="ignore") as f:
                        for linha in f:
                            w = linha.strip().lower()
                            if w:
                                palavras.add(w)
                except Exception:
                    pass

    _VOCAB_CACHE = palavras
    return _VOCAB_CACHE


def _token_plausivel(token: str, vocabulario: Set[str]) -> bool:
    """Verifica se um token parece uma palavra válida em português, sigla ou número."""
    limpo = token.strip(".,;:!?()[]{}\"'`“”")
    if not limpo:
        return False
    if vocabulario and limpo.lower() in vocabulario:
        return True
    if not _REGEX_TOKEN_PLAUSIVEL.match(limpo):
        return False
    # Evitar sequências aleatórias de 5+ consoantes sem vogal (ruído comum de OCR)
    if limpo.isalpha() and len(limpo) >= 5:
        if not re.search(r"[aeiouáéíóúâêîôûãõAEIOUÁÉÍÓÚÂÊÎÔÛÃÕ]", limpo):
            return False
    return True


def _linha_ruidosa(linha: str) -> bool:
    """Identifica se uma linha não-vazia contém excesso de símbolos/ruído de OCR."""
    s = linha.strip()
    if not s:
        return False
    alfa_num = len(_REGEX_LETRAS_DIGITOS.findall(s))
    if alfa_num == 0:
        return True
    ratio = alfa_num / len(s)
    if ratio < 0.50:
        return True
    # Sequências repetitivas de pontuação (ex: ".....", "____", "****")
    if re.search(r"([^\w\s])\1{4,}", s):
        return True
    return False


def avaliar(
    texto: str,
    palavras_confianca: Optional[List[Dict[str, Any]]] = None,
    *,
    limiar_palavra: float = LIMIAR_CONFIANCA_PALAVRA,
    doc_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Avalia a confiabilidade do texto OCR e retorna score (0-1) e linhas suspeitas.

    Args:
        texto: Texto extraído pelo motor OCR.
        palavras_confianca: Lista opcional de dicts no formato
            [{"texto": "...", "conf": 0-100, ...}, ...] (ex: ResultadoMotor.palavras).
        limiar_palavra: Limiar de confiança mínima (0-100) por palavra.
        doc_id: ID opcional do documento para registro de métrica.

    Returns:
        Dicionário com score (0.0 a 1.0), métricas detalhadas e linhas_suspeitas.
    """
    t0 = time.perf_counter()

    if not texto or not texto.strip():
        return {
            "score": 0.0,
            "confianca_media": 0.0,
            "pct_palavras_baixa_conf": 100.0,
            "proporcao_tokens_plausiveis": 0.0,
            "proporcao_linhas_ruido": 1.0,
            "linhas_suspeitas": [],
            "precisa_revisao": True,
        }

    vocabulario = _carregar_vocabulario_opcional()
    linhas = [ln for ln in texto.splitlines() if ln.strip()]

    # 1. Proporção de linhas com ruído e identificação de linhas suspeitas
    linhas_suspeitas: List[Dict[str, Any]] = []
    qtd_linhas_ruido = 0

    for idx, linha in enumerate(linhas, start=1):
        motivos: List[str] = []
        if _linha_ruidosa(linha):
            qtd_linhas_ruido += 1
            motivos.append("ruido_simbolos")

        tokens_ln = linha.split()
        if tokens_ln:
            plaus_ln = sum(1 for tk in tokens_ln if _token_plausivel(tk, vocabulario))
            if (plaus_ln / len(tokens_ln)) < 0.5:
                motivos.append("tokens_implausiveis")

        if motivos:
            linhas_suspeitas.append({
                "numero": idx,
                "texto": linha.strip(),
                "motivos": motivos,
            })

    prop_linhas_ruido = qtd_linhas_ruido / len(linhas) if linhas else 0.0
    prop_linhas_limpas = 1.0 - prop_linhas_ruido

    # 2. Proporção de tokens plausíveis no texto inteiro
    todos_tokens = texto.split()
    if todos_tokens:
        plausiveis = sum(1 for tk in todos_tokens if _token_plausivel(tk, vocabulario))
        prop_tokens_plausiveis = plausiveis / len(todos_tokens)
    else:
        prop_tokens_plausiveis = 0.0

    # 3. Métricas baseadas em palavras_confianca (se fornecidas)
    if palavras_confianca:
        confs = [
            float(p.get("conf", 0.0))
            for p in palavras_confianca
            if isinstance(p, dict) and p.get("conf") is not None
        ]
    else:
        confs = []

    if confs:
        conf_media = sum(confs) / len(confs)
        abaixo = sum(1 for c in confs if c < limiar_palavra)
        pct_baixa = (abaixo / len(confs)) * 100.0
        prop_palavras_ok = 1.0 - (abaixo / len(confs))

        score = (
            PESO_CONFIANCA_MEDIA * (conf_media / 100.0)
            + PESO_PALAVRAS_CONFIAVEIS * prop_palavras_ok
            + PESO_TOKENS_PLAUSIVEIS * prop_tokens_plausiveis
            + PESO_LINHAS_LIMPAS * prop_linhas_limpas
        )
    else:
        conf_media = 0.0
        pct_baixa = 0.0
        # Sem dados de confiança por palavra, repondera heurísticas textuais
        soma_pesos_texto = PESO_TOKENS_PLAUSIVEIS + PESO_LINHAS_LIMPAS
        score = (
            (PESO_TOKENS_PLAUSIVEIS / soma_pesos_texto) * prop_tokens_plausiveis
            + (PESO_LINHAS_LIMPAS / soma_pesos_texto) * prop_linhas_limpas
        )

    score = round(max(0.0, min(1.0, score)), 3)
    lat_ms = (time.perf_counter() - t0) * 1000.0

    resultado = {
        "score": score,
        "confianca_media": round(conf_media, 2),
        "pct_palavras_baixa_conf": round(pct_baixa, 2),
        "proporcao_tokens_plausiveis": round(prop_tokens_plausiveis, 3),
        "proporcao_linhas_ruido": round(prop_linhas_ruido, 3),
        "linhas_suspeitas": linhas_suspeitas,
        "precisa_revisao": score < 0.75 or len(linhas_suspeitas) > 0,
    }

    try:
        from . import metricas
        metricas.registrar(
            etapa="verificacao",
            provedor="heuristica",
            doc_id=doc_id,
            latencia_ms=lat_ms,
            status="ok",
            extra={
                "score": score,
                "qtd_linhas_suspeitas": len(linhas_suspeitas),
            },
        )
    except Exception:
        pass

    return resultado
