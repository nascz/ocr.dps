"""
Gerenciador de banco de dados SQLite para OCR_Documentos.

Schema relacional normalizado:
- documentos: Metadados de documentos processados
- textos_extraidos: Textos extraídos de cada documento
- chunks: Trechos de texto com metadados (para embeddings futuros)

Classes:
  Database: Interface CRUD para o banco de dados
  GerenciadorBancoDados: Compatibilidade com código legado

Exemplo:
  db = Database()
  db.adicionar_documento("foto.jpg", tipo="imagem", tamanho_bytes=102400)
  db.adicionar_texto_extraido(doc_id=1, texto="Texto extraído...", precisao=0.95)
"""

import os
import sqlite3
import csv
import json
from datetime import datetime
from typing import List, Dict, Optional, Tuple
from pathlib import Path


class Database:
    """Gerenciador de banco de dados SQLite para OCR."""
    
    def __init__(self, db_path: Optional[str] = None):
        """
        Inicializa conexão com banco de dados.
        
        Args:
            db_path: Caminho do BD (padrão: .ocr_documentos.db na raiz)
        """
        if db_path is None:
            from .config import obter_raiz_projeto
            base = obter_raiz_projeto()
            db_path = os.path.join(base, '.ocr_documentos.db')
        
        self.db_path = db_path
        self._criar_schema()
    
    def _criar_schema(self) -> None:
        """Cria tabelas se não existirem."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Tabela de documentos
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS documentos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome_arquivo TEXT UNIQUE NOT NULL,
                tipo TEXT NOT NULL,
                data_processamento DATETIME DEFAULT CURRENT_TIMESTAMP,
                caminho_arquivo TEXT,
                tamanho_bytes INTEGER DEFAULT 0,
                precisao REAL DEFAULT 0.0,
                criada_em DATETIME DEFAULT CURRENT_TIMESTAMP,
                atualizada_em DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Migrações incrementais para documentos
        cursor.execute("PRAGMA table_info(documentos)")
        colunas_doc = [col[1] for col in cursor.fetchall()]
        if "categoria_padrao" not in colunas_doc:
            cursor.execute("ALTER TABLE documentos ADD COLUMN categoria_padrao TEXT DEFAULT 'Administrativo / Geral'")
        if "confianca_ocr" not in colunas_doc:
            cursor.execute("ALTER TABLE documentos ADD COLUMN confianca_ocr REAL DEFAULT 0.0")
        if "tipo_confianca" not in colunas_doc:
            cursor.execute("ALTER TABLE documentos ADD COLUMN tipo_confianca REAL DEFAULT 0.0")

        # Tabela de textos extraídos
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS textos_extraidos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                documento_id INTEGER NOT NULL REFERENCES documentos(id) ON DELETE CASCADE,
                texto TEXT NOT NULL,
                precisao REAL DEFAULT 0.0,
                confianca_ocr REAL DEFAULT 0.0,
                idioma TEXT DEFAULT 'pt',
                palavras INTEGER DEFAULT 0,
                criada_em DATETIME DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(documento_id)
            )
        ''')
        cursor.execute("PRAGMA table_info(textos_extraidos)")
        colunas_te = [col[1] for col in cursor.fetchall()]
        if "confianca_ocr" not in colunas_te:
            cursor.execute("ALTER TABLE textos_extraidos ADD COLUMN confianca_ocr REAL DEFAULT 0.0")
        
        # Tabela de chunks (para embeddings futuros e RAG)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                texto_id INTEGER NOT NULL REFERENCES textos_extraidos(id) ON DELETE CASCADE,
                conteudo TEXT NOT NULL,
                ordem INTEGER NOT NULL,
                inicio_char INTEGER,
                fim_char INTEGER,
                embedding BLOB,
                modelo_embedding TEXT,
                dim INTEGER,
                pagina INTEGER,
                criada_em DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        cursor.execute("PRAGMA table_info(chunks)")
        colunas_chunks = [col[1] for col in cursor.fetchall()]
        if "modelo_embedding" not in colunas_chunks:
            cursor.execute("ALTER TABLE chunks ADD COLUMN modelo_embedding TEXT")
        if "dim" not in colunas_chunks:
            cursor.execute("ALTER TABLE chunks ADD COLUMN dim INTEGER")
        if "pagina" not in colunas_chunks:
            cursor.execute("ALTER TABLE chunks ADD COLUMN pagina INTEGER")

        # Tabela de avaliações / benchmarks
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS avaliacoes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                rodada_id TEXT NOT NULL,
                dataset TEXT NOT NULL,
                metrica TEXT NOT NULL,
                valor REAL NOT NULL,
                n_amostras INTEGER DEFAULT 0,
                versao_pipeline TEXT,
                config_resumo TEXT,
                criado_em DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Índices para performance
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_doc_data ON documentos(data_processamento)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_doc_tipo ON documentos(tipo)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_doc_categoria ON documentos(categoria_padrao)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_texto_idioma ON textos_extraidos(idioma)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_chunk_texto ON chunks(texto_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_chunk_modelo ON chunks(modelo_embedding)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_avaliacoes_rodada ON avaliacoes(rodada_id)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_avaliacoes_metrica ON avaliacoes(metrica)')
        
        conn.commit()
        conn.close()
    
    def adicionar_documento(self, nome_arquivo: str, tipo: str, 
                           caminho_arquivo: Optional[str] = None, 
                           tamanho_bytes: int = 0, precisao: float = 0.0,
                           categoria_padrao: Optional[str] = None,
                           confianca_ocr: float = 0.0,
                           tipo_confianca: float = 0.0,
                           **kwargs) -> int:
        """Adiciona novo documento ao banco com suporte a confiança e categoria padronizada."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cat = categoria_padrao or "Administrativo / Geral"
        
        try:
            cursor.execute('''
                INSERT INTO documentos 
                (nome_arquivo, tipo, caminho_arquivo, tamanho_bytes, precisao, categoria_padrao, confianca_ocr, tipo_confianca)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ''', (nome_arquivo, tipo, caminho_arquivo, tamanho_bytes, precisao, cat, confianca_ocr, tipo_confianca))
            
            conn.commit()
            doc_id = cursor.lastrowid
            return doc_id
        except sqlite3.IntegrityError:
            cursor.execute('''
                UPDATE documentos
                SET tipo = ?, caminho_arquivo = COALESCE(?, caminho_arquivo),
                    tamanho_bytes = CASE WHEN ? > 0 THEN ? ELSE tamanho_bytes END,
                    precisao = CASE WHEN ? > 0 THEN ? ELSE precisao END,
                    categoria_padrao = COALESCE(?, categoria_padrao),
                    confianca_ocr = CASE WHEN ? > 0 THEN ? ELSE confianca_ocr END,
                    tipo_confianca = CASE WHEN ? > 0 THEN ? ELSE tipo_confianca END,
                    atualizada_em = CURRENT_TIMESTAMP
                WHERE nome_arquivo = ?
            ''', (tipo, caminho_arquivo, tamanho_bytes, tamanho_bytes, precisao, precisao, cat, confianca_ocr, confianca_ocr, tipo_confianca, tipo_confianca, nome_arquivo))
            conn.commit()
            cursor.execute('SELECT id FROM documentos WHERE nome_arquivo = ?', (nome_arquivo,))
            result = cursor.fetchone()
            return result[0] if result else None
        finally:
            conn.close()
    
    def adicionar_texto_extraido(self, documento_id: int, texto: str, 
                                 precisao: float = 0.0, idioma: str = 'pt',
                                 confianca_ocr: float = 0.0, **kwargs) -> int:
        """Adiciona texto extraído de um documento com métrica de confiança."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        palavras = len(texto.split())
        
        try:
            cursor.execute('''
                INSERT OR REPLACE INTO textos_extraidos 
                (documento_id, texto, precisao, confianca_ocr, idioma, palavras)
                VALUES (?, ?, ?, ?, ?, ?)
            ''', (documento_id, texto, precisao, confianca_ocr, idioma, palavras))
            
            conn.commit()
            return cursor.lastrowid
        finally:
            conn.close()
    
    def listar_documentos(self, limite: int = 100, offset: int = 0) -> List[Dict]:
        """Lista documentos com paginação."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT * FROM documentos
            ORDER BY data_processamento DESC
            LIMIT ? OFFSET ?
        ''', (limite, offset))
        
        resultados = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return resultados
    
    def buscar_por_data(self, data: str, tipo: Optional[str] = None) -> List[Dict]:
        """Busca documentos por data."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        if tipo:
            cursor.execute('''
                SELECT * FROM documentos 
                WHERE DATE(data_processamento) = ? AND tipo = ?
            ''', (data, tipo))
        else:
            cursor.execute('''
                SELECT * FROM documentos 
                WHERE DATE(data_processamento) = ?
            ''', (data,))
        
        resultados = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return resultados
    
    def buscar_por_tipo(self, tipo: str) -> List[Dict]:
        """Busca documentos por tipo."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute('SELECT * FROM documentos WHERE tipo = ?', (tipo,))
        
        resultados = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return resultados
    
    def obter_documento(self, doc_id: int) -> Optional[Dict]:
        """Obtém documento específico com texto extraído."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT d.*, t.texto, t.precisao, t.idioma, t.palavras
            FROM documentos d
            LEFT JOIN textos_extraidos t ON d.id = t.documento_id
            WHERE d.id = ?
        ''', (doc_id,))
        
        resultado = cursor.fetchone()
        conn.close()
        
        return dict(resultado) if resultado else None
    
    def contar_documentos(self, tipo: Optional[str] = None) -> int:
        """Conta documentos totais (ou por tipo)."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        if tipo:
            cursor.execute('SELECT COUNT(*) FROM documentos WHERE tipo = ?', (tipo,))
        else:
            cursor.execute('SELECT COUNT(*) FROM documentos')
        
        resultado = cursor.fetchone()[0]
        conn.close()
        return resultado
    
    def obter_estatisticas(self) -> Dict:
        """Retorna estatísticas gerais do banco."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('SELECT COUNT(*) FROM documentos')
        total_docs = cursor.fetchone()[0]
        
        cursor.execute('SELECT tipo, COUNT(*) FROM documentos GROUP BY tipo')
        por_tipo = dict(cursor.fetchall())
        
        cursor.execute('SELECT SUM(tamanho_bytes) FROM documentos')
        tamanho_total = cursor.fetchone()[0] or 0
        
        cursor.execute('SELECT AVG(precisao) FROM documentos')
        precisao_media = cursor.fetchone()[0] or 0.0
        
        conn.close()
        
        return {
            'total_documentos': total_docs,
            'por_tipo': por_tipo,
            'tamanho_total_mb': tamanho_total / (1024 * 1024),
            'precisao_media': round(precisao_media, 3)
        }

    def limpar_banco_dados(
        self,
        limpar_metricas: bool = True,
        limpar_chat: bool = True,
        limpar_indice_rag: bool = True,
    ) -> Dict[str, int]:
        """Limpa documentos, textos, chunks e opcionalmente métricas, chat e índice vetorial."""
        import shutil
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        cursor = conn.cursor()
        contagens: Dict[str, int] = {}
        try:
            tabelas = ["chunks", "textos_extraidos", "documentos", "avaliacoes"]
            if limpar_metricas:
                tabelas.extend(["execucoes", "extracoes_kie"])
            if limpar_chat:
                tabelas.extend(["mensagens", "sessoes"])

            for tbl in tabelas:
                try:
                    cursor.execute(f"SELECT COUNT(*) FROM {tbl}")
                    contagens[tbl] = int(cursor.fetchone()[0])
                    cursor.execute(f"DELETE FROM {tbl}")
                except sqlite3.OperationalError:
                    continue
            conn.commit()
            try:
                cursor.execute("VACUUM")
            except Exception:
                pass
        finally:
            conn.close()

        if limpar_indice_rag:
            try:
                idx_dir = os.path.join(os.path.dirname(os.path.abspath(self.db_path)), ".ocr_index")
                if os.path.isdir(idx_dir):
                    shutil.rmtree(idx_dir, ignore_errors=True)
                from . import rag
                rag._VECTORSTORES_CACHE.clear()
            except Exception:
                pass

        return contagens
    
    def migrar_csv_para_sqlite(self, arquivo_csv: str) -> Tuple[int, int]:
        """Migra histórico CSV para SQLite."""
        if not os.path.exists(arquivo_csv):
            return 0, 0
        
        migrados = 0
        erros = 0
        
        try:
            with open(arquivo_csv, 'r', encoding='utf-8') as f:
                reader = csv.reader(f)
                next(reader, None)
                
                for linha in reader:
                    try:
                        if len(linha) >= 5:
                            nome_arquivo = linha[1]
                            tipo = linha[2]
                            precisao = float(linha[4]) if linha[4] else 0.0
                            
                            self.adicionar_documento(
                                nome_arquivo=nome_arquivo,
                                tipo=tipo,
                                precisao=precisao
                            )
                            migrados += 1
                    except (ValueError, IndexError):
                        erros += 1
        except Exception:
            erros += 1
        
        return migrados, erros
    
    def exportar_para_csv(self, arquivo_saida: str) -> bool:
        """Exporta documentos para CSV."""
        try:
            documentos = self.listar_documentos(limite=10000)
            
            os.makedirs(os.path.dirname(arquivo_saida) or '.', exist_ok=True)
            
            with open(arquivo_saida, 'w', newline='', encoding='utf-8') as f:
                if documentos:
                    writer = csv.DictWriter(f, fieldnames=documentos[0].keys())
                    writer.writeheader()
                    writer.writerows(documentos)
            
            return True
        except Exception:
            return False

    def inserir_avaliacao(self, rodada_id: str, dataset: str, metrica: str,
                          valor: float, n_amostras: int = 0,
                          versao_pipeline: Optional[str] = None,
                          config_resumo: Optional[str] = None) -> int:
        """Insere um registro de métrica de avaliação/benchmark no banco."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        try:
            cursor.execute('''
                INSERT INTO avaliacoes 
                (rodada_id, dataset, metrica, valor, n_amostras, versao_pipeline, config_resumo)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            ''', (rodada_id, dataset, metrica, float(valor), int(n_amostras), versao_pipeline, config_resumo))
            conn.commit()
            return cursor.lastrowid
        finally:
            conn.close()

    def listar_avaliacoes(self, rodada_id: Optional[str] = None, limite: int = 50) -> List[Dict]:
        """Retorna histórico de avaliações."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        try:
            if rodada_id:
                cursor.execute('''
                    SELECT * FROM avaliacoes WHERE rodada_id = ? ORDER BY id DESC LIMIT ?
                ''', (rodada_id, limite))
            else:
                cursor.execute('''
                    SELECT * FROM avaliacoes ORDER BY id DESC LIMIT ?
                ''', (limite,))
            return [dict(r) for r in cursor.fetchall()]
        finally:
            conn.close()

    def obter_ultimas_avaliacoes_por_metrica(self) -> Dict[str, Dict]:
        """Retorna a avaliação mais recente de cada métrica com comparação da rodada anterior."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        try:
            cursor.execute('''
                SELECT * FROM avaliacoes ORDER BY id DESC
            ''')
            rows = [dict(r) for r in cursor.fetchall()]
            ultimas: Dict[str, Dict] = {}
            for r in rows:
                m = r['metrica']
                if m not in ultimas:
                    ultimas[m] = {"atual": r, "anterior": None}
                elif ultimas[m]["anterior"] is None and r["rodada_id"] != ultimas[m]["atual"]["rodada_id"]:
                    ultimas[m]["anterior"] = r
            return ultimas
        finally:
            conn.close()

    def salvar_chunks(
        self,
        texto_id: int,
        chunks_dados: List[Dict]
    ) -> List[int]:
        """
        Insere múltiplos chunks para um texto_id.
        chunks_dados: lista de dicts contendo:
        conteudo, ordem, inicio_char, fim_char, embedding (bytes ou ndarray), modelo_embedding, dim, pagina
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        ids_inseridos = []
        try:
            for c in chunks_dados:
                emb = c.get("embedding")
                emb_bytes = None
                if emb is not None:
                    if hasattr(emb, "tobytes"):
                        emb_bytes = emb.astype("float32").tobytes()
                    elif isinstance(emb, bytes):
                        emb_bytes = emb

                cursor.execute('''
                    INSERT INTO chunks (texto_id, conteudo, ordem, inicio_char, fim_char, embedding, modelo_embedding, dim, pagina)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    texto_id,
                    c.get("conteudo", ""),
                    c.get("ordem", 0),
                    c.get("inicio_char"),
                    c.get("fim_char"),
                    emb_bytes,
                    c.get("modelo_embedding"),
                    c.get("dim"),
                    c.get("pagina")
                ))
                ids_inseridos.append(cursor.lastrowid)
            conn.commit()
            return ids_inseridos
        finally:
            conn.close()

    def obter_chunks_por_modelo(self, modelo_embedding: Optional[str] = None) -> List[Dict]:
        """Obtém chunks e vetores salvos para reconstrução ou busca no VectorStore."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        try:
            if modelo_embedding:
                cursor.execute('''
                    SELECT c.*, d.nome_arquivo, d.tipo, d.categoria_padrao, d.id as doc_id
                    FROM chunks c
                    JOIN textos_extraidos t ON c.texto_id = t.id
                    JOIN documentos d ON t.documento_id = d.id
                    WHERE c.modelo_embedding = ?
                    ORDER BY c.id ASC
                ''', (modelo_embedding,))
            else:
                cursor.execute('''
                    SELECT c.*, d.nome_arquivo, d.tipo, d.categoria_padrao, d.id as doc_id
                    FROM chunks c
                    JOIN textos_extraidos t ON c.texto_id = t.id
                    JOIN documentos d ON t.documento_id = d.id
                    ORDER BY c.id ASC
                ''')
            return [dict(r) for r in cursor.fetchall()]
        finally:
            conn.close()

    def remover_chunks_documento(self, doc_id: int) -> int:
        """Remove todos os chunks de um documento do banco de dados.
        
        Args:
            doc_id: ID do documento cujos chunks serão removidos
            
        Returns:
            Número de chunks removidos
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        try:
            # Primeiro, encontra os ids dos textos extraídos deste documento
            cursor.execute('SELECT id FROM textos_extraidos WHERE documento_id = ?', (doc_id,))
            texto_ids = [row[0] for row in cursor.fetchall()]
            
            if texto_ids:
                # Remove chunks associados a estes textos
                placeholders = ','.join('?' * len(texto_ids))
                cursor.execute(f'DELETE FROM chunks WHERE texto_id IN ({placeholders})', texto_ids)
            
            conn.commit()
            removidos = cursor.rowcount
            conn.close()
            return removidos
        except Exception as e:
            conn.close()
            import logging
            logger = logging.getLogger(__name__)
            logger.warning(f'Erro ao remover chunks do documento {doc_id}: {e}')
            return 0


# Compatibilidade com código legado
class GerenciadorBancoDados:
    """Classe legada para compatibilidade com código anterior."""
    
    def __init__(self, nome_banco: str = "documentos_ocr.db"):
        """Inicializa gerenciador legado."""
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        db_path = os.path.join(base, '.ocr_documentos.db')
        self.db = Database(db_path)
    
    def salvar_documento(self, nome_arquivo: str, texto_extraido: str, 
                        dados_estruturados: Optional[Dict] = None, 
                        precisao: float = 0.0) -> None:
        """Compatibilidade: salva documento com texto."""
        tipo = self.detectar_tipo_documento(texto_extraido)
        doc_id = self.db.adicionar_documento(nome_arquivo, tipo=tipo, precisao=precisao)
        if doc_id:
            self.db.adicionar_texto_extraido(doc_id, texto_extraido, precisao=precisao)
    
    def detectar_tipo_documento(self, texto: str) -> str:
        """Detecta tipo de documento automaticamente."""
        texto = texto.upper()
        if 'CPF' in texto and 'RG' in texto:
            return 'Identificação'
        elif 'NOTA FISCAL' in texto:
            return 'Nota Fiscal'
        elif 'CONTRATO' in texto:
            return 'Contrato'
        else:
            return 'genérico'
    
    def buscar_documentos(self, tipo: Optional[str] = None) -> List[Dict]:
        """Compatibilidade: busca documentos."""
        if tipo:
            return self.db.buscar_por_tipo(tipo)
        else:
            return self.db.listar_documentos()