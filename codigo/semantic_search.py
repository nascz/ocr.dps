"""
Busca semântica nos documentos usando vetores.

Integra com database.py para encontrar chunks relevantes.
"""
import sqlite3
import numpy as np
from typing import List, Tuple, Optional
from .embeddings import gerar_embedding, similaridade_cosseno


def buscar_chunks_relevantes(
    query: str,
    db_path: str = ".ocr_documentos.db",
    top_k: int = 3,
    limite_similaridade: float = 0.3
) -> List[Tuple[str, float]]:
    """
    Busca chunks mais relevantes para uma query.
    
    Args:
        query: Texto da busca
        db_path: Caminho do BD
        top_k: Quantos resultados retornar
        limite_similaridade: Score mínimo de similaridade (0-1)
        
    Returns:
        Lista de tuples (texto_chunk, score_similaridade)
    """
    # Gerar embedding da query
    query_embedding = gerar_embedding(query)
    if query_embedding is None:
        print("⚠️ Não conseguiu gerar embedding da query")
        return []
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Buscar todos os chunks com embeddings
    cursor.execute('''
        SELECT id, conteudo, embedding
        FROM chunks
        WHERE embedding IS NOT NULL
        LIMIT 1000
    ''')
    
    resultados = []
    for chunk_id, conteudo, embedding_blob in cursor.fetchall():
        if embedding_blob is None:
            continue
        
        try:
            # Desserializar embedding
            chunk_embedding = np.frombuffer(embedding_blob, dtype=np.float32)
            
            # Calcular similaridade
            score = similaridade_cosseno(query_embedding, chunk_embedding)
            
            if score >= limite_similaridade:
                resultados.append((conteudo, score))
        
        except Exception as e:
            print(f"⚠️ Erro ao processar embedding: {e}")
    
    conn.close()
    
    # Ordenar por score e retornar top_k
    resultados.sort(key=lambda x: x[1], reverse=True)
    return resultados[:top_k]


def indexar_chunks(db_path: str = ".ocr_documentos.db") -> int:
    """
    Gera e armazena embeddings para todos os chunks sem embedding.
    
    Retorna quantos chunks foram indexados.
    """
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Buscar chunks sem embedding
    cursor.execute('''
        SELECT id, conteudo
        FROM chunks
        WHERE embedding IS NULL
        LIMIT 100
    ''')
    
    chunks = cursor.fetchall()
    indexados = 0
    
    for chunk_id, conteudo in chunks:
        embedding = gerar_embedding(conteudo)
        
        if embedding is not None:
            embedding_bytes = embedding.tobytes()
            cursor.execute(
                'UPDATE chunks SET embedding = ? WHERE id = ?',
                (embedding_bytes, chunk_id)
            )
            indexados += 1
            print(f"✅ Indexado chunk {chunk_id}")
    
    conn.commit()
    conn.close()
    
    return indexados
