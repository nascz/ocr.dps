"""
Gerenciador de Índice Vetorial (VectorStore) para RAG.

Implementa índice FAISS (IndexFlatIP com IndexIDMap) com fallback automático para
NumPy em caso de ausência da biblioteca faiss.
Garante persistência em disco em '.ocr_index/{modelo_sanitizado}.index' ou '.faiss'
e reconstrução a partir do banco de dados SQLite.
"""

import json
import logging
import os
import re
from typing import Any, Dict, List, Optional, Tuple, Union

import numpy as np

from .database import Database

logger = logging.getLogger(__name__)


def sanitizar_nome_modelo(modelo: str) -> str:
    """Sanitiza identificador de modelo para uso em nome de arquivo."""
    return re.sub(r'[^a-zA-Z0-9_\-]', '_', modelo)


class VectorStore:
    """Índice vetorial com suporte a FAISS e fallback NumPy."""

    def __init__(
        self,
        modelo_embedding: str,
        dim: int,
        diretorio_indices: Optional[str] = None,
        db_path: Optional[str] = None
    ):
        self.modelo_embedding = modelo_embedding
        self.dim = int(dim)

        if diretorio_indices is None:
            if db_path:
                diretorio_indices = os.path.join(os.path.dirname(os.path.abspath(db_path)), ".ocr_index")
            else:
                from .config import obter_raiz_projeto
                raiz = obter_raiz_projeto()
                diretorio_indices = os.path.join(raiz, ".ocr_index")

        self.diretorio_indices = diretorio_indices
        os.makedirs(self.diretorio_indices, exist_ok=True)

        self.modelo_sanitizado = sanitizar_nome_modelo(modelo_embedding)
        self.arquivo_indice = os.path.join(self.diretorio_indices, f"{self.modelo_sanitizado}.faiss")
        self.arquivo_numpy_meta = os.path.join(self.diretorio_indices, f"{self.modelo_sanitizado}_numpy.json")
        self.arquivo_numpy_vecs = os.path.join(self.diretorio_indices, f"{self.modelo_sanitizado}_numpy.npy")

        self.db = Database(db_path)
        self._faiss_disponivel = False
        self._index = None

        # Estrutura de fallback NumPy
        self._numpy_ids: List[int] = []
        self._numpy_vetores: Optional[np.ndarray] = None

        self._inicializar_backend()
        carregado = self.carregar()
        if carregado:
            try:
                total_banco = self._contar_chunks_banco()
                if total_banco > 0 and self.total() != total_banco:
                    logger.info(
                        "VectorStore: índice (%d) desatualizado frente ao banco (%d); reconstruindo...",
                        self.total(),
                        total_banco,
                    )
                    self.reconstruir_do_banco()
            except Exception:
                pass

    def _contar_chunks_banco(self) -> int:
        import sqlite3
        conn = sqlite3.connect(self.db.db_path, timeout=5.0)
        try:
            row = conn.execute(
                """
                SELECT COUNT(*)
                FROM chunks c
                JOIN textos_extraidos t ON c.texto_id = t.id
                JOIN documentos d ON t.documento_id = d.id
                WHERE c.modelo_embedding = ? AND c.embedding IS NOT NULL AND c.dim = ?
                """,
                (self.modelo_embedding, self.dim),
            ).fetchone()
            return int(row[0]) if row else 0
        finally:
            conn.close()

    def _inicializar_backend(self) -> None:
        """Inicializa backend FAISS ou sinaliza fallback NumPy."""
        try:
            import faiss
            self._faiss = faiss
            self._faiss_disponivel = True
            sub_index = faiss.IndexFlatIP(self.dim)
            self._index = faiss.IndexIDMap(sub_index)
            logger.info(f"VectorStore: Backend FAISS inicializado para modelo '{self.modelo_embedding}' (dim={self.dim}).")
        except ImportError:
            self._faiss_disponivel = False
            self._index = None
            logger.warning("VectorStore: Biblioteca 'faiss' não instalada. Usando fallback NumPy (produto interno / cosseno).")

    @property
    def faiss_ativo(self) -> bool:
        return self._faiss_disponivel and self._index is not None

    def total(self) -> int:
        """Retorna o número de vetores indexados."""
        if self.faiss_ativo:
            return int(self._index.ntotal)
        return len(self._numpy_ids)

    def adicionar(self, ids: List[int], vetores: np.ndarray) -> None:
        """
        Adiciona vetores com IDs inteiros ao índice.
        Os vetores devem ter shape (n, dim) e ser float32 normalizados.
        """
        if len(ids) == 0:
            return

        arr = np.asarray(vetores, dtype=np.float32)
        if arr.ndim == 1:
            arr = arr.reshape(1, -1)

        if arr.shape[1] != self.dim:
            raise ValueError(f"Dimensão incorreta: esperada {self.dim}, recebida {arr.shape[1]}")

        # Garantir normalização unitária
        normas = np.linalg.norm(arr, axis=1, keepdims=True)
        normas[normas == 0] = 1.0
        arr = arr / normas

        ids_array = np.array(ids, dtype=np.int64)

        if self.faiss_ativo:
            # Se já existirem alguns IDs, remover antes para evitar duplicatas
            try:
                self._index.remove_ids(ids_array)
            except Exception:
                pass
            self._index.add_with_ids(arr, ids_array)
        else:
            # Fallback NumPy
            id_set = set(ids)
            # Remove existentes se houver
            indices_manter = [i for i, cid in enumerate(self._numpy_ids) if cid not in id_set]
            if len(indices_manter) < len(self._numpy_ids) and self._numpy_vetores is not None:
                self._numpy_ids = [self._numpy_ids[i] for i in indices_manter]
                self._numpy_vetores = self._numpy_vetores[indices_manter]

            self._numpy_ids.extend(ids)
            if self._numpy_vetores is None or len(self._numpy_vetores) == 0:
                self._numpy_vetores = arr
            else:
                self._numpy_vetores = np.vstack([self._numpy_vetores, arr])

    def remover(self, ids: List[int]) -> int:
        """Remove IDs do índice vetorial."""
        if not ids:
            return 0

        removidos = 0
        if self.faiss_ativo:
            ids_arr = np.array(ids, dtype=np.int64)
            antes = self._index.ntotal
            try:
                self._index.remove_ids(ids_arr)
                removidos = antes - self._index.ntotal
            except Exception as e:
                logger.warning(f"Erro ao remover IDs do FAISS: {e}")
        else:
            id_set = set(ids)
            indices_manter = [i for i, cid in enumerate(self._numpy_ids) if cid not in id_set]
            removidos = len(self._numpy_ids) - len(indices_manter)
            self._numpy_ids = [self._numpy_ids[i] for i in indices_manter]
            if self._numpy_vetores is not None and len(indices_manter) > 0:
                self._numpy_vetores = self._numpy_vetores[indices_manter]
            else:
                self._numpy_vetores = None

        return removidos

    def buscar(self, vetor: np.ndarray, k: int = 5) -> List[Tuple[int, float]]:
        """
        Busca os k vetores mais próximos pelo produto interno (similaridade cosseno).
        Retorna lista de tuplas (chunk_id, score).
        """
        if self.total() == 0:
            return []

        arr = np.asarray(vetor, dtype=np.float32).flatten()
        if len(arr) != self.dim:
            raise ValueError(f"Vetor de consulta tem dimensão {len(arr)}, esperada {self.dim}")

        norm = np.linalg.norm(arr)
        if norm > 0:
            arr = arr / norm
        arr = arr.reshape(1, -1)

        if self.faiss_ativo:
            scores, indices = self._index.search(arr, min(k, self.total()))
            resultados = []
            for score, chunk_id in zip(scores[0], indices[0]):
                if chunk_id != -1:
                    resultados.append((int(chunk_id), float(score)))
            return resultados
        else:
            if self._numpy_vetores is None or len(self._numpy_ids) == 0:
                return []
            # Produto interno de arr com todos os vetores
            sims = np.dot(self._numpy_vetores, arr.T).flatten()
            k_efetivo = min(k, len(self._numpy_ids))
            top_indices = np.argsort(sims)[::-1][:k_efetivo]
            return [(self._numpy_ids[i], float(sims[i])) for i in top_indices]

    def salvar(self) -> bool:
        """Persiste o índice no disco removendo artefatos desatualizados do outro backend."""
        try:
            if self.faiss_ativo:
                self._faiss.write_index(self._index, self.arquivo_indice)
                logger.debug(f"Índice FAISS salvo em {self.arquivo_indice}")
                return True
            else:
                with open(self.arquivo_numpy_meta, "w", encoding="utf-8") as f:
                    json.dump({"ids": self._numpy_ids, "dim": self.dim, "modelo": self.modelo_embedding}, f)
                if self._numpy_vetores is not None:
                    np.save(self.arquivo_numpy_vecs, self._numpy_vetores)
                # Evitar que índice FAISS antigo (com contagem obsoleta) sobreponha o índice NumPy atual
                if os.path.exists(self.arquivo_indice):
                    try:
                        os.remove(self.arquivo_indice)
                    except OSError:
                        pass
                return True
        except Exception as e:
            logger.warning(f"Erro ao salvar índice vetorial: {e}")
            return False

    def carregar(self) -> bool:
        """Carrega índice previamente salvo no disco."""
        if self.faiss_ativo and os.path.exists(self.arquivo_indice):
            try:
                carregado = self._faiss.read_index(self.arquivo_indice)
                self._index = carregado
                logger.info(f"Índice FAISS carregado de {self.arquivo_indice} ({self.total()} vetores).")
                return True
            except Exception as e:
                logger.warning(f"Falha ao carregar índice FAISS: {e}")

        if not self.faiss_ativo and os.path.exists(self.arquivo_numpy_meta) and os.path.exists(self.arquivo_numpy_vecs):
            try:
                with open(self.arquivo_numpy_meta, "r", encoding="utf-8") as f:
                    meta = json.load(f)
                self._numpy_ids = meta.get("ids", [])
                self._numpy_vetores = np.load(self.arquivo_numpy_vecs)
                logger.info(f"Índice NumPy carregado ({len(self._numpy_ids)} vetores).")
                return True
            except Exception as e:
                logger.warning(f"Falha ao carregar índice NumPy: {e}")

        return False

    def reconstruir_do_banco(self) -> int:
        """
        Reconstrói o índice lendo todos os BLOBs de embedding do banco SQLite
        que pertençam a este modelo_embedding.
        """
        chunks_db = self.db.obter_chunks_por_modelo(self.modelo_embedding)
        ids_validos = []
        vetores_validos = []

        for c in chunks_db:
            cid = c.get("id")
            emb_blob = c.get("embedding")
            if cid is not None and emb_blob is not None:
                vetor = np.frombuffer(emb_blob, dtype=np.float32)
                if len(vetor) == self.dim:
                    ids_validos.append(cid)
                    vetores_validos.append(vetor)

        # Resetar índice atual
        self._inicializar_backend()
        self._numpy_ids = []
        self._numpy_vetores = None

        if ids_validos:
            matriz = np.array(vetores_validos, dtype=np.float32)
            self.adicionar(ids_validos, matriz)
            self.salvar()

        logger.info(f"Índice reconstruído com sucesso: {len(ids_validos)} vetores do banco.")
        return len(ids_validos)
