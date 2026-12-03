"""Módulo de chunking com preservação de páginas [p.N] e quebra em fronteiras naturais."""

import dataclasses
import re
from typing import List, Optional, Tuple

_REGEX_MARCADOR_PAGINA = re.compile(r"\[p\.(\d+)\]")


@dataclasses.dataclass
class Chunk:
    """Representa um chunk (trecho) de texto extraído de um documento."""
    chunk_id: int
    texto: str
    ordem: int = 0
    inicio_char: int = 0
    fim_char: int = 0
    pagina: Optional[int] = None


def _mapear_paginas(texto: str) -> List[Tuple[int, int]]:
    """Mapeia offsets de início de cada marcador [p.N] para número de página."""
    marcos: List[Tuple[int, int]] = []
    for m in _REGEX_MARCADOR_PAGINA.finditer(texto):
        try:
            marcos.append((m.start(), int(m.group(1))))
        except ValueError:
            continue
    return marcos


def _pagina_dominante(inicio: int, fim: int, marcos: List[Tuple[int, int]], total_len: int) -> Optional[int]:
    """Retorna o número da página predominante no intervalo [inicio, fim)."""
    if not marcos:
        return 1

    # Construir segmentos (seg_ini, seg_fim, num_pag)
    segmentos: List[Tuple[int, int, int]] = []
    if marcos[0][0] > 0:
        segmentos.append((0, marcos[0][0], 1))
    for i, (pos, num_pag) in enumerate(marcos):
        prox = marcos[i + 1][0] if (i + 1) < len(marcos) else total_len
        segmentos.append((pos, prox, num_pag))

    cobertura_por_pag: dict[int, int] = {}
    for s_ini, s_fim, pag in segmentos:
        inter = min(fim, s_fim) - max(inicio, s_ini)
        if inter > 0:
            cobertura_por_pag[pag] = cobertura_por_pag.get(pag, 0) + inter

    if not cobertura_por_pag:
        return marcos[-1][1]
    return max(cobertura_por_pag.items(), key=lambda kv: (kv[1], kv[0]))[0]


def _escolher_corte_natural(texto: str, inicio: int, fim_alvo: int) -> int:
    """Procura quebra de parágrafo, linha, frase ou espaço próxima ao alvo."""
    if fim_alvo >= len(texto):
        return len(texto)

    janela_min = inicio + max(int((fim_alvo - inicio) * 0.65), 40)
    trecho = texto[janela_min:fim_alvo]
    for sep in ("\n\n", "\n", ". ", "; ", " "):
        idx = trecho.rfind(sep)
        if idx != -1:
            return janela_min + idx + len(sep)
    return fim_alvo


def dividir(texto: str, tamanho: int = 400, overlap: float = 0.15) -> List[Chunk]:
    """Divide um texto em chunks preservando sobreposição, página [p.N] e fronteiras naturais."""
    if not texto or not texto.strip():
        return []

    tamanho = max(80, int(tamanho))
    overlap = max(0.0, min(0.5, float(overlap)))
    overlap_chars = int(tamanho * overlap)
    marcos = _mapear_paginas(texto)

    if len(texto) <= tamanho:
        return [
            Chunk(
                chunk_id=0,
                texto=texto,
                ordem=0,
                inicio_char=0,
                fim_char=len(texto),
                pagina=_pagina_dominante(0, len(texto), marcos, len(texto)),
            )
        ]

    chunks: List[Chunk] = []
    chunk_id = 0
    inicio = 0

    while inicio < len(texto):
        fim_bruto = min(inicio + tamanho, len(texto))
        fim = _escolher_corte_natural(texto, inicio, fim_bruto)
        if fim <= inicio:
            fim = fim_bruto

        chunk_texto = texto[inicio:fim]
        if chunk_texto.strip():
            chunks.append(
                Chunk(
                    chunk_id=chunk_id,
                    texto=chunk_texto,
                    ordem=chunk_id,
                    inicio_char=inicio,
                    fim_char=fim,
                    pagina=_pagina_dominante(inicio, fim, marcos, len(texto)),
                )
            )
            chunk_id += 1

        if fim >= len(texto):
            break

        proximo_inicio = max(inicio + 1, fim - overlap_chars)
        inicio = proximo_inicio

    return chunks
