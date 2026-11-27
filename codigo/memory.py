"""
Gerenciador de memória/histórico de conversas com IA.

Permite manter conversas contextualizadas com histórico persistente.

Classes:
  ConversaAI: Gerencia histórico de messenger para uma sessão
  GerenciadorSessoes: Gerencia múltiplas sessões de conversa

Exemplo:
  conversa = ConversaAI(sessao_id="usuario_123")
  resposta = conversa.enviar_mensagem("Olá, tudo bem?", usar_deepseek=True)
  print(resposta)
  
  # Recupera conversa anterior
  conversa_old = ConversaAI(sessao_id="usuario_123")
  print(conversa_old.obter_historico())
"""

import os
import json
import sqlite3
from datetime import datetime
from typing import List, Dict, Optional, Tuple
from pathlib import Path


class ConversaAI:
    """Gerencia histórico de conversa com IA para uma sessão específica."""
    
    def __init__(self, sessao_id: str, db_path: Optional[str] = None, max_historico: int = 20):
        """
        Args:
            sessao_id: Identificador único da sessão (ex: "usuario_123", "documento_456")
            db_path: Caminho para BD SQLite (padrão: .ocr_documentos.db)
            max_historico: Número máximo de mensagens a enviar como contexto (padrão: 20)
        """
        self.sessao_id = sessao_id
        self.max_historico = max_historico
        
        # Default DB path - unified with database.py
        if db_path is None:
            from .config import obter_raiz_projeto
            base = obter_raiz_projeto()
            db_path = os.path.join(base, '.ocr_documentos.db')
        
        self.db_path = db_path
        self._criar_tabela()
    
    def _criar_tabela(self):
        """Cria tabelas se não existirem."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Tabela de sessões
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS sessoes (
                sessao_id TEXT PRIMARY KEY,
                criada_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                ultima_atualizacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                titulo TEXT,
                contexto TEXT
            )
        ''')
        
        # Tabela de mensagens
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS mensagens (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sessao_id TEXT NOT NULL REFERENCES sessoes(sessao_id),
                role TEXT NOT NULL,  -- "user", "assistant", "system"
                conteudo TEXT NOT NULL,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                tokens_usados INTEGER DEFAULT 0,
                modelo TEXT DEFAULT "deepseek-chat"
            )
        ''')
        
        # Índice para buscas rápidas
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_sessao_timestamp 
            ON mensagens(sessao_id, timestamp)
        ''')
        
        conn.commit()
        conn.close()
    
    def adicionar_mensagem(self, conteudo: str, role: str = "user", 
                          tokens: int = 0, modelo: str = "deepseek-chat") -> None:
        """Adiciona uma mensagem ao histórico.
        
        Args:
            conteudo: Conteúdo da mensagem
            role: Papel ("user", "assistant", "system")
            tokens: Número de tokens usados
            modelo: Modelo utilizado
        """
        """Adiciona uma mensagem ao histórico."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Criar sessão se não existir
        cursor.execute(
            'INSERT OR IGNORE INTO sessoes (sessao_id) VALUES (?)',
            (self.sessao_id,)
        )
        
        # Adicionar mensagem
        cursor.execute('''
            INSERT INTO mensagens (sessao_id, role, conteudo, tokens_usados, modelo)
            VALUES (?, ?, ?, ?, ?)
        ''', (self.sessao_id, role, conteudo, tokens, modelo))
        
        # Atualizar timestamp da sessão
        cursor.execute(
            'UPDATE sessoes SET ultima_atualizacao = CURRENT_TIMESTAMP WHERE sessao_id = ?',
            (self.sessao_id,)
        )
        
        conn.commit()
        conn.close()
    
    def obter_historico(self, ultimas_n: Optional[int] = None) -> List[Dict]:
        """
        Retorna histórico de mensagens.
        
        Args:
            ultimas_n: Se None, retorna `max_historico` mensagens, senão retorna N últimas
            
        Returns:
            Lista de dicts: [{"role": "user", "content": "..."}, ...]
        """
        if ultimas_n is None:
            ultimas_n = self.max_historico
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT role, conteudo FROM mensagens
            WHERE sessao_id = ?
            ORDER BY timestamp DESC
            LIMIT ?
        ''', (self.sessao_id, ultimas_n))
        
        mensagens = cursor.fetchall()
        conn.close()
        
        # Inverter para ordem cronológica
        resultado = [{"role": msg[0], "content": msg[1]} for msg in reversed(mensagens)]
        return resultado
    
    def limpar_sessao(self) -> None:
        """Limpa todas as mensagens dessa sessão."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('DELETE FROM mensagens WHERE sessao_id = ?', (self.sessao_id,))
        conn.commit()
        conn.close()
    
    def deletar_sessao(self):
        """Deleta a sessão completamente."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('DELETE FROM mensagens WHERE sessao_id = ?', (self.sessao_id,))
        cursor.execute('DELETE FROM sessoes WHERE sessao_id = ?', (self.sessao_id,))
        conn.commit()
        conn.close()
    
    def enviar_mensagem(self, mensagem: str, usar_deepseek: bool = True, 
                       sistema: Optional[str] = None) -> Optional[str]:
        """
        Envia uma mensagem e retorna resposta (com contexto do histórico).
        
        Args:
            mensagem: Mensagem do usuário
            usar_deepseek: Se True, usa DeepSeek; senão só retorna erro
            sistema: Prompt de sistema customizado
            
        Returns:
            Resposta da IA ou None se falhar
        """
        # Guardar mensagem do usuário
        self.adicionar_mensagem(mensagem, role="user")
        
        if not usar_deepseek:
            return None
        
        # Importar aqui pra evitar dependência circular
        from codigo.ai_deepseek import run_completion_com_historico
        
        # Enviar com contexto
        resposta = run_completion_com_historico(
            mensagem,
            sessao_id=self.sessao_id,
            sistema=sistema
        )
        
        if resposta:
            self.adicionar_mensagem(resposta, role="assistant")
        
        return resposta
    
    def obter_info_sessao(self) -> Dict:
        """Retorna informações gerais da sessão."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT criada_em, ultima_atualizacao, titulo, contexto
            FROM sessoes WHERE sessao_id = ?
        ''', (self.sessao_id,))
        
        resultado = cursor.fetchone()
        conn.close()
        
        if resultado:
            return {
                "sessao_id": self.sessao_id,
                "criada_em": resultado[0],
                "ultima_atualizacao": resultado[1],
                "titulo": resultado[2],
                "contexto": resultado[3],
                "total_mensagens": self.contar_mensagens()
            }
        return {}
    
    def contar_mensagens(self) -> int:
        """Retorna total de mensagens na sessão."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT COUNT(*) FROM mensagens WHERE sessao_id = ?', (self.sessao_id,))
        count = cursor.fetchone()[0]
        conn.close()
        return count
    
    def definir_titulo_contexto(self, titulo: str = "", contexto: str = ""):
        """Define título e contexto da sessão."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            UPDATE sessoes SET titulo = ?, contexto = ?
            WHERE sessao_id = ?
        ''', (titulo, contexto, self.sessao_id))
        
        conn.commit()
        conn.close()


class GerenciadorSessoes:
    """Gerencia múltiplas sessões de conversa."""
    
    def __init__(self, db_path: Optional[str] = None):
        if db_path is None:
            from .config import obter_raiz_projeto
            base = obter_raiz_projeto()
            db_path = os.path.join(base, '.ocr_documentos.db')
        self.db_path = db_path
    
    def listar_sessoes(self) -> List[Dict]:
        """Lista todas as sessões."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT sessao_id, criada_em, ultima_atualizacao, titulo
            FROM sessoes
            ORDER BY ultima_atualizacao DESC
        ''')
        
        sessoes = []
        for row in cursor.fetchall():
            sessoes.append({
                "sessao_id": row[0],
                "criada_em": row[1],
                "ultima_atualizacao": row[2],
                "titulo": row[3] or "Sem título"
            })
        
        conn.close()
        return sessoes
    
    def obter_conversa(self, sessao_id: str) -> ConversaAI:
        """Abre uma conversa existente."""
        return ConversaAI(sessao_id, db_path=self.db_path)
    
    def criar_conversa(self, sessao_id: str, titulo: str = "", 
                       contexto: str = "") -> ConversaAI:
        """Cria nova conversa (ou abre existente)."""
        conversa = ConversaAI(sessao_id, db_path=self.db_path)
        if titulo or contexto:
            conversa.definir_titulo_contexto(titulo, contexto)
        return conversa
    
    def deletar_sessao(self, sessao_id: str) -> bool:
        """Deleta uma sessão."""
        try:
            conversa = ConversaAI(sessao_id, db_path=self.db_path)
            conversa.deletar_sessao()
            return True
        except Exception:
            return False
    
    def buscar_sessoes_por_titulo(self, palavra: str) -> List[Dict]:
        """Busca sessões pelo título."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT sessao_id, criada_em, ultima_atualizacao, titulo
            FROM sessoes
            WHERE titulo LIKE ?
            ORDER BY ultima_atualizacao DESC
        ''', (f"%{palavra}%",))
        
        sessoes = [
            {"sessao_id": row[0], "criada_em": row[1], 
             "ultima_atualizacao": row[2], "titulo": row[3]}
            for row in cursor.fetchall()
        ]
        
        conn.close()
        return sessoes
    
    def exportar_sessao_json(self, sessao_id: str, arquivo_saida: str) -> bool:
        """Exporta conversa para JSON."""
        try:
            conversa = ConversaAI(sessao_id, db_path=self.db_path)
            dados = {
                "sessao_id": sessao_id,
                "info": conversa.obter_info_sessao(),
                "mensagens": conversa.obter_historico(ultimas_n=1000)
            }
            
            os.makedirs(os.path.dirname(arquivo_saida), exist_ok=True)
            with open(arquivo_saida, 'w', encoding='utf-8') as f:
                json.dump(dados, f, ensure_ascii=False, indent=2)
            
            return True
        except Exception:
            return False


# Exemplo de uso simples
if __name__ == "__main__":
    # Criar nova conversa
    conversa = ConversaAI("usuario_123")
    conversa.definir_titulo_contexto(
        titulo="Conversa sobre classificação de documentos",
        contexto="Usuário está aprendendo sobre OCR"
    )
    
    # Adicionar mensagens
    conversa.adicionar_mensagem("O que é OCR?", role="user")
    conversa.adicionar_mensagem(
        "OCR é Optical Character Recognition, tecnologia que converte imagens de texto em texto digital.",
        role="assistant"
    )
    
    # Ver histórico
    print("Histórico:")
    for msg in conversa.obter_historico():
        print(f"  {msg['role']}: {msg['content'][:50]}...")
    
    # Listar todas as sessões
    gerenciador = GerenciadorSessoes()
    print("\nSessões:")
    for sessao in gerenciador.listar_sessoes():
        print(f"  - {sessao['titulo']} ({sessao['sessao_id']})")
