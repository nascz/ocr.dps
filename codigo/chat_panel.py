"""
Painel de Chat com DeepSeek e memória de conversa.

Classes:
  ChatPanel: Interface de chat integrada na GUI
"""

import threading
import customtkinter as ctk
from tkinter import scrolledtext, messagebox

from .memory import ConversaAI
from .ai_deepseek import run_completion_com_contexto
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
        titulo.pack(anchor="w", pady=(0, 10))
        
        # Histórico de mensagens
        self.texto_historico = scrolledtext.ScrolledText(
            self,
            font=("Segoe UI", 10),
            height=12,
            bg=PALETA["fundo_escuro"],
            fg=PALETA["texto_principal"],
            insertbackground=PALETA["accent"],
            state="disabled"
        )
        self.texto_historico.pack(fill="both", expand=True, pady=(0, 10))
        
        # Frame para input e botão
        frame_input = ctk.CTkFrame(self, fg_color="transparent")
        frame_input.pack(fill="x", pady=(0, 10))
        
        # Input de mensagem
        self.entrada_msg = ctk.CTkEntry(
            frame_input,
            placeholder_text="Digite sua mensagem...",
            font=("Segoe UI", 10),
            fg_color=PALETA["fundo_claro"],
            text_color=PALETA["texto_principal"],
            border_color=PALETA["accent"]
        )
        self.entrada_msg.pack(side="left", fill="both", expand=True, padx=(0, 5))
        self.entrada_msg.bind("<Return>", lambda e: self._enviar_mensagem())
        
        # Botão enviar
        self.btn_enviar = ctk.CTkButton(
            frame_input,
            text="📤 Enviar",
            font=("Segoe UI", 10, "bold"),
            fg_color=PALETA["botao_primario"],
            hover_color=PALETA["botao_hover"],
            text_color=PALETA["texto_principal"],
            command=self._enviar_mensagem,
            width=80
        )
        self.btn_enviar.pack(side="right")
        
        # Frame para botões auxiliares
        frame_botoes = ctk.CTkFrame(self, fg_color="transparent")
        frame_botoes.pack(fill="x")
        
        ctk.CTkButton(
            frame_botoes,
            text="🗑️ Limpar",
            font=("Segoe UI", 9),
            fg_color=PALETA["botao_primario"],
            hover_color=PALETA["botao_hover"],
            text_color=PALETA["texto_principal"],
            command=self._limpar_chat,
            height=28
        ).pack(side="left", padx=2, fill="x", expand=True)
        
        ctk.CTkButton(
            frame_botoes,
            text="💾 Exportar",
            font=("Segoe UI", 9),
            fg_color=PALETA["botao_primario"],
            hover_color=PALETA["botao_hover"],
            text_color=PALETA["texto_principal"],
            command=self._exportar_conversa,
            height=28
        ).pack(side="left", padx=2, fill="x", expand=True)
        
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
        """Processa resposta da IA com contexto dos documentos."""
        try:
            # Recuperar última mensagem do usuário (na memória)
            historico = self.conversa.obter_historico(ultimas_n=1)
            
            prompt = ""
            if historico and historico[-1]["role"] == "user":
                prompt = historico[-1]["content"]
            
            # Usar busca semântica + histórico para gerar resposta
            resposta = run_completion_com_contexto(
                prompt=prompt,
                sessao_id=self.sessao_id,
                max_tokens_resposta=500
            )
            
            if resposta:
                # Adicionar à GUI
                self.texto_historico.config(state="normal")
                self.texto_historico.insert("end", "🤖 IA: ", "assistant")
                self.texto_historico.insert("end", f"{resposta}\n\n")
                self.texto_historico.config(state="disabled")
                self.texto_historico.see("end")
                
                # Salvar na memória
                self.conversa.adicionar_mensagem(resposta, role="assistant")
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
