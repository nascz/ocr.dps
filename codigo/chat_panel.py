"""
Painel de Chat com DeepSeek e memória de conversa.

Classes:
  ChatPanel: Interface de chat integrada na GUI
"""

import threading
import customtkinter as ctk
from tkinter import scrolledtext, messagebox

from .memory import ConversaAI
from .llm_router import completar
from .theme import PALETA


class ChatPanel(ctk.CTkFrame):
    """Painel de chat com memória de conversa."""
    
    def __init__(self, parent, sessao_id: str = "default", **kwargs):
        """
        Inicializa painel de chat.
        
        Args:
            parent: Frame pai
            sessao_id: ID da sessão de conversa
        """
        kwargs.setdefault("fg_color", PALETA["card_bg"])
        kwargs.setdefault("corner_radius", 6)
        kwargs.setdefault("border_width", 1)
        kwargs.setdefault("border_color", PALETA["borda_aero"])
        super().__init__(parent, **kwargs)
        self.sessao_id = sessao_id
        self.conversa = ConversaAI(sessao_id)
        self.processando = False
        
        # Título
        titulo = ctk.CTkLabel(
            self,
            text="💬 Chat com IA",
            font=("Segoe UI", 12, "bold"),
            text_color=PALETA["accent"]
        )
        titulo.pack(anchor="w", padx=10, pady=(10, 6))
        
        # Histórico de mensagens
        self.texto_historico = scrolledtext.ScrolledText(
            self,
            font=("Consolas", 10),
            height=12,
            bg=PALETA["console_bg"],
            fg=PALETA["texto_principal"],
            insertbackground=PALETA["accent"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=PALETA["borda_aero"],
            highlightcolor=PALETA["borda_ativa"],
            padx=10,
            pady=8,
            state="disabled"
        )
        self.texto_historico.pack(fill="both", expand=True, padx=10, pady=(0, 8))
        
        # Frame para input e botão
        frame_input = ctk.CTkFrame(self, fg_color="transparent")
        frame_input.pack(fill="x", padx=10, pady=(0, 8))
        
        # Input de mensagem
        self.entrada_msg = ctk.CTkEntry(
            frame_input,
            placeholder_text="Digite sua mensagem...",
            font=("Segoe UI", 10),
            fg_color=PALETA["console_bg"],
            text_color=PALETA["texto_principal"],
            border_width=1,
            border_color=PALETA["borda_aero"],
            corner_radius=5,
        )
        self.entrada_msg.pack(side="left", fill="both", expand=True, padx=(0, 6))
        self.entrada_msg.bind("<Return>", lambda e: self._enviar_mensagem())
        
        # Botão enviar (ação principal)
        self.btn_enviar = ctk.CTkButton(
            frame_input,
            text="📤 Enviar",
            font=("Segoe UI", 10, "bold"),
            fg_color=PALETA["botao_primario"],
            hover_color=PALETA["botao_hover"],
            text_color=PALETA["texto_principal"],
            corner_radius=5,
            command=self._enviar_mensagem,
            width=90
        )
        self.btn_enviar.pack(side="right")
        
        # Frame para botões auxiliares
        frame_botoes = ctk.CTkFrame(self, fg_color="transparent")
        frame_botoes.pack(fill="x", padx=10, pady=(0, 10))
        
        ctk.CTkButton(
            frame_botoes,
            text="🗑️ Limpar",
            font=("Segoe UI", 9),
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_principal"],
            border_width=1,
            border_color=PALETA["borda_aero"],
            corner_radius=5,
            command=self._limpar_chat,
            height=28
        ).pack(side="left", padx=(0, 4), fill="x", expand=True)
        
        ctk.CTkButton(
            frame_botoes,
            text="💾 Exportar",
            font=("Segoe UI", 9),
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_principal"],
            border_width=1,
            border_color=PALETA["borda_aero"],
            corner_radius=5,
            command=self._exportar_conversa,
            height=28
        ).pack(side="left", padx=(4, 0), fill="x", expand=True)
        
        # Carregar histórico inicial
        self._carregar_historico()
    
    def _carregar_historico(self) -> None:
        """Carrega histórico da conversa."""
        self.texto_historico.config(state="normal")
        self.texto_historico.delete("1.0", "end")
        
        historico = self.conversa.obter_historico(ultimas_n=20)
        
        for msg in historico:
            role = msg.get("role", "user")
            conteudo = msg.get("content", "")
            
            if role == "user":
                self.texto_historico.insert("end", "👤 Você: ", "user")
                self.texto_historico.insert("end", f"{conteudo}\n\n")
            elif role == "assistant":
                self.texto_historico.insert("end", "🤖 IA: ", "assistant")
                self.texto_historico.insert("end", f"{conteudo}\n\n")
        
        self.texto_historico.config(state="disabled")
        self.texto_historico.see("end")
    
    def _enviar_mensagem(self) -> None:
        """Envia mensagem para a IA."""
        mensagem = self.entrada_msg.get().strip()
        
        if not mensagem:
            messagebox.showwarning("Aviso", "Digite uma mensagem!")
            return
        
        if self.processando:
            messagebox.showinfo("Processando", "Aguarde a resposta anterior...")
            return
        
        # Adicionar mensagem do usuário
        self.texto_historico.config(state="normal")
        self.texto_historico.insert("end", "👤 Você: ", "user")
        self.texto_historico.insert("end", f"{mensagem}\n\n")
        self.texto_historico.config(state="disabled")
        self.texto_historico.see("end")
        
        # Salvar na memória
        self.conversa.adicionar_mensagem(mensagem, role="user")
        
        # Limpar input
        self.entrada_msg.delete(0, "end")
        
        # Processar resposta em thread
        self.processando = True
        self.btn_enviar.configure(state="disabled")
        
        thread = threading.Thread(target=self._processar_resposta)
        thread.daemon = True
        thread.start()
    
    def _processar_resposta(self) -> None:
        """Processa resposta da IA consultando o RAG vetorial e o banco de documentos."""
        try:
            historico = self.conversa.obter_historico(ultimas_n=10)
            ultima_pergunta = ""
            for msg in reversed(historico):
                if msg.get("role") == "user":
                    ultima_pergunta = msg.get("content", "").strip()
                    break

            # 1. Tentar responder via RAG (busca semântica nos 6.800+ chunks/embeddings)
            resp_rag = None
            try:
                from .rag import responder
                resp_rag = responder(
                    pergunta=ultima_pergunta,
                    historico=historico[:-1] if len(historico) > 1 else [],
                    k=4,
                )
            except Exception:
                resp_rag = None

            if resp_rag and resp_rag.fontes and resp_rag.texto:
                self.texto_historico.config(state="normal")
                self.texto_historico.insert("end", f"🤖 IA ({resp_rag.provedor} | RAG): ", "assistant")
                self.texto_historico.insert("end", f"{resp_rag.texto}\n\n")
                self.texto_historico.config(state="disabled")
                self.texto_historico.see("end")
                self.conversa.adicionar_mensagem(resp_rag.texto, role="assistant")
                return

            # 2. Fallback para perguntas genéricas ("quais docs tem?", "olá"):
            #    injeta resumo real dos documentos indexados no SQLite
            resumo_docs = ""
            try:
                from .database import Database
                db = Database()
                docs = db.listar_documentos(limite=20)
                stats = db.obter_estatisticas()
                total_docs = stats.get("total_documentos", len(docs))
                if docs:
                    lista = "\n".join(
                        f"- {d.get('nome_arquivo')} (tipo: {d.get('tipo')}, categoria: {d.get('categoria_padrao')})"
                        for d in docs[:15]
                    )
                    resumo_docs = (
                        f"\nO sistema possui atualmente {total_docs} documento(s) processado(s) no banco SQLite. "
                        f"Exemplos recentes:\n{lista}"
                    )
            except Exception:
                pass

            system_msg = (
                "Você é o assistente integrado do Sistema OCR de Documentos (UNEMAT). "
                "Você TEM acesso aos documentos processados via busca semântica (RAG) no banco local."
                f"{resumo_docs}"
            )

            messages = [
                {"role": msg.get("role", "user"), "content": msg.get("content", "")}
                for msg in historico
            ]

            r = completar(
                messages=messages,
                system=system_msg,
                sensivel=True,
                etapa="chat",
                doc_id=None,
                max_tokens=600
            )

            resposta = r.texto if r else None
            
            if resposta:
                self.texto_historico.config(state="normal")
                if r and r.status == "bloqueado_privacidade":
                    self.texto_historico.insert("end", "🛡️ MODO PRIVADO: ", "user")
                    self.texto_historico.insert("end", f"{resposta}\n\n")
                elif r and r.status == "ok":
                    self.texto_historico.insert("end", f"🤖 IA ({r.provedor}): ", "assistant")
                    self.texto_historico.insert("end", f"{resposta}\n\n")
                    self.conversa.adicionar_mensagem(resposta, role="assistant")
                else:
                    self.texto_historico.insert("end", "⚠️ Atenção: ", "user")
                    self.texto_historico.insert("end", f"{resposta}\n\n")
                self.texto_historico.config(state="disabled")
                self.texto_historico.see("end")
            else:
                self.texto_historico.config(state="normal")
                self.texto_historico.insert("end", "⚠️ IA indisponível\n\n")
                self.texto_historico.config(state="disabled")
        
        except Exception as e:
            self.texto_historico.config(state="normal")
            self.texto_historico.insert("end", f"❌ Erro: {str(e)[:100]}\n\n")
            self.texto_historico.config(state="disabled")
        
        finally:
            self.processando = False
            self.btn_enviar.configure(state="normal")
    
    def _limpar_chat(self) -> None:
        """Limpa o chat."""
        if messagebox.askyesno("Confirmar", "Limpar histórico da conversa?"):
            self.conversa.limpar_sessao()
            self.texto_historico.config(state="normal")
            self.texto_historico.delete("1.0", "end")
            self.texto_historico.config(state="disabled")
    
    def _exportar_conversa(self) -> None:
        """Exporta conversa para JSON."""
        try:
            from .memory import GerenciadorSessoes
            gerenciador = GerenciadorSessoes()
            arquivo = f"/tmp/conversa_{self.sessao_id}.json"
            gerenciador.exportar_sessao_json(self.sessao_id, arquivo)
            messagebox.showinfo("Sucesso", f"Exportado para:\n{arquivo}")
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao exportar: {e}")
