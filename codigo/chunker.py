"""
Módulo de chunking para fragmentação de texto em trechos (chunks).

Responsável por dividir textos extraídos em pedaços menores de tamanho controlado,
com sobreposição (overlap) entre chunks consecutivos para preservar contexto.
"""

import dataclasses
from typing import List, Optional


@dataclasses.dataclass
class Chunk:
    """Representa um chunk (trecho) de texto extraído de um documento."""
    chunk_id: int
    texto: str
    ordem: int = 0
    inicio_char: int = 0
    fim_char: int = 0
    pagina: Optional[int] = None


def dividir(texto: str, tamanho: int = 400, overlap: float = 0.15) -> List[Chunk]:
    """
    Divide um texto em chunks de tamanho controlado com sobreposição.

    Args:
        texto: O texto completo a ser fragmentado.
        tamanho: Tamanho máximo de cada chunk em caracteres (padrão: 400).
        overlap: Fração de sobreposição entre chunks consecutivos (0 a 1,
            padrão: 0.15 = 15%).

    Returns:
        Lista de objetos Chunk com os trechos fragmentados.
    """
    if not texto or not texto.strip():
        return []

    # Calcula o tamanho real do overlap em caracteres
    overlap_chars = int(tamanho * overlap)

    # Se o texto for menor que o tamanho do chunk, retorna um único chunk
    if len(texto) <= tamanho:
        return [Chunk(chunk_id=0, texto=texto)]

    chunks = []
    chunk_id = 0
    inicio = 0

    while inicio < len(texto):
        # Extrai o chunk
        fim = min(inicio + tamanho, len(texto))
        chunk_texto = texto[inicio:fim]

        chunks.append(Chunk(chunk_id=chunk_id, texto=chunk_texto, ordem=chunk_id, inicio_char=inicio, fim_char=fim))
        chunk_id += 1

        # Move o início considering the overlap
        # Se for o último chunk, basta quebrar
        if fim >= len(texto):
            break
        inicio = fim - overlap_chars
        # Garante que não vamos para trás
        if inicio <= chunks[-1].chunk_id * (tamanho - overlap_chars):
            # Avance pelo menos um caractere para evitar loop infinito
            inicio = chunks[-1].chunk_id * (tamanho - overlap_chars) + 1

    return chunks