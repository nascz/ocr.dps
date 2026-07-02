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
            base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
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
        
        # Tabela de textos extraídos
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS textos_extraidos (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                documento_id INTEGER NOT NULL REFERENCES documentos(id) ON DELETE CASCADE,
                texto TEXT NOT NULL,
                precisao REAL DEFAULT 0.0,
                idioma TEXT DEFAULT 'pt',
                palavras INTEGER DEFAULT 0,
                criada_em DATETIME DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(documento_id)
            )
        ''')
        
        # Tabela de chunks (para embeddings futuros)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS chunks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                texto_id INTEGER NOT NULL REFERENCES textos_extraidos(id) ON DELETE CASCADE,
                conteudo TEXT NOT NULL,
                ordem INTEGER NOT NULL,
                inicio_char INTEGER,
                fim_char INTEGER,
                embedding BLOB,
                criada_em DATETIME DEFAULT CURRENT_TIMESTAMP
            )
        ''')
        
        # Índices para performance
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_doc_data ON documentos(data_processamento)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_doc_tipo ON documentos(tipo)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_texto_idioma ON textos_extraidos(idioma)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_chunk_texto ON chunks(texto_id)')
        
        conn.commit()
        conn.close()
    
    def adicionar_documento(self, nome_arquivo: str, tipo: str, 
                           caminho_arquivo: Optional[str] = None, 
                           tamanho_bytes: int = 0, precisao: float = 0.0) -> int:
        """Adiciona novo documento ao banco."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        try:
            cursor.execute('''
                INSERT INTO documentos 
                (nome_arquivo, tipo, caminho_arquivo, tamanho_bytes, precisao)
                VALUES (?, ?, ?, ?, ?)
            ''', (nome_arquivo, tipo, caminho_arquivo, tamanho_bytes, precisao))
            
            conn.commit()
            doc_id = cursor.lastrowid
            return doc_id
        except sqlite3.IntegrityError:
            cursor.execute('SELECT id FROM documentos WHERE nome_arquivo = ?', (nome_arquivo,))
            result = cursor.fetchone()
            return result[0] if result else None
        finally:
            conn.close()
    
    def adicionar_texto_extraido(self, documento_id: int, texto: str, 
                                 precisao: float = 0.0, idioma: str = 'pt') -> int:
        """Adiciona texto extraído de um documento."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        palavras = len(texto.split())
        
        try:
            cursor.execute('''
                INSERT OR REPLACE INTO textos_extraidos 
                (documento_id, texto, precisao, idioma, palavras)
                VALUES (?, ?, ?, ?, ?)
            ''', (documento_id, texto, precisao, idioma, palavras))
            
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