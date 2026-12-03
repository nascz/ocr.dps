"""
Painel de Chat com DeepSeek e memória de conversa.

Classes:
  ChatPanel: Interface de chat integrada na GUI
"""

import re
import threading
import customtkinter as ctk
from tkinter import messagebox

from .memory import ConversaAI
from .llm_router import (
    completar,
    definir_modelo_ollama,
    iniciar_servico_ollama,
    listar_modelos_ollama,
)
from .theme import DarkScrolledText, PALETA


class ChatPanel(ctk.CTkFrame):
    """Painel de chat com memória de conversa e seleção de modelos Ollama."""
    
    def __init__(self, parent, sessao_id: str = "default", on_status_change=None, **kwargs):
        """
        Inicializa painel de chat.
        
        Args:
            parent: Frame pai
            sessao_id: ID da sessão de conversa
            on_status_change: Callback opcional ao ligar Ollama ou alterar modelo
        """
        kwargs.setdefault("fg_color", PALETA["card_bg"])
        kwargs.setdefault("corner_radius", 6)
        kwargs.setdefault("border_width", 1)
        kwargs.setdefault("border_color", PALETA["borda_aero"])
        super().__init__(parent, **kwargs)
        self.sessao_id = sessao_id
        self.conversa = ConversaAI(sessao_id)
        self.on_status_change = on_status_change
        self.processando = False
        self._modelos_ollama = []
        
        # Cabeçalho + Seletor de modelos instalados no Ollama
        top_bar = ctk.CTkFrame(self, fg_color="transparent")
        top_bar.pack(fill="x", padx=10, pady=(10, 6))

        titulo = ctk.CTkLabel(
            top_bar,
            text="Chat com IA (RAG + KIE)",
            font=("Segoe UI", 12, "bold"),
            text_color=PALETA["accent"]
        )
        titulo.pack(side="left")

        self.btn_ligar_ollama = ctk.CTkButton(
            top_bar,
            text="Ligar Ollama",
            font=("Segoe UI", 9, "bold"),
            fg_color=PALETA["botao_cyan"],
            hover_color=PALETA["botao_cyan_hover"],
            text_color=PALETA["texto_branco"],
            corner_radius=5,
            command=self._acao_ligar_ollama,
            width=92,
            height=26,
        )

        self.btn_refresh_modelos = ctk.CTkButton(
            top_bar,
            text="↻",
            font=("Segoe UI", 11, "bold"),
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_principal"],
            border_width=1,
            border_color=PALETA["borda_aero"],
            corner_radius=5,
            command=self._atualizar_modelos_ollama_async,
            width=28,
            height=26,
        )
        self.btn_refresh_modelos.pack(side="right", padx=(4, 0))

        self.modelo_ollama_menu = ctk.CTkOptionMenu(
            top_bar,
            values=["verificando..."],
            command=self._ao_trocar_modelo_ollama,
            font=("Consolas", 9),
            fg_color=PALETA["botao_secundario"],
            button_color=PALETA["borda_aero"],
            button_hover_color=PALETA["botao_primario"],
            dropdown_fg_color=PALETA["fundo_escuro"],
            dropdown_text_color=PALETA["texto_principal"],
            width=165,
            height=26,
            corner_radius=5,
        )
        self.modelo_ollama_menu.pack(side="right", padx=(6, 0))

        ctk.CTkLabel(
            top_bar,
            text="Modelo Ollama:",
            font=("Segoe UI", 9),
            text_color=PALETA["texto_secundario"],
        ).pack(side="right", padx=(8, 4))

        self._atualizar_modelos_ollama_async()
        
        # Histórico de mensagens
        self.texto_historico = DarkScrolledText(
            self,
            font=("Consolas", 10),
            height=12,
            bg=PALETA["console_bg"],
            fg=PALETA["texto_principal"],
            insertbackground=PALETA["accent"],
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
            text="Enviar",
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
            text="Limpar",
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
            text="Exportar",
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

    def _atualizar_modelos_ollama_async(self) -> None:
        """Consulta modelos instalados no Ollama em thread sem bloquear a GUI."""
        def _worker():
            modelos = listar_modelos_ollama(incluir_embeddings=False)
            nomes = [m["nome"] for m in modelos]
            try:
                from .config import get_config_value
                atual = str(get_config_value("ollama_model") or "").strip()
            except Exception:
                atual = ""

            def _apply():
                try:
                    self._modelos_ollama = nomes
                    if nomes:
                        self.modelo_ollama_menu.configure(values=nomes, state="normal")
                        escolhido = atual if atual in nomes else nomes[0]
                        self.modelo_ollama_menu.set(escolhido)
                        if not atual:
                            definir_modelo_ollama(modelo_chat=escolhido)
                        self.btn_ligar_ollama.pack_forget()
                    else:
                        self.modelo_ollama_menu.configure(values=["Ollama offline"], state="disabled")
                        self.modelo_ollama_menu.set("Ollama offline")
                        self.btn_ligar_ollama.pack(side="right", padx=(6, 0))
                    if callable(self.on_status_change):
                        self.on_status_change()
                except Exception:
                    pass

            try:
                self.after(0, _apply)
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def _ao_trocar_modelo_ollama(self, escolha: str) -> None:
        if not escolha or escolha in ("verificando...", "Ollama offline"):
            return
        definir_modelo_ollama(modelo_chat=escolha)
        self._inserir_msg_ui("Sistema: ", "user", f"Modelo Ollama alterado para '{escolha}'.")
        if callable(self.on_status_change):
            self.on_status_change()

    def _acao_ligar_ollama(self) -> None:
        self.btn_ligar_ollama.configure(state="disabled", text="Ligando...")

        def _worker():
            ok, msg = iniciar_servico_ollama(esperar_s=6.0)

            def _done():
                try:
                    self.btn_ligar_ollama.configure(state="normal", text="Ligar Ollama")
                    self._inserir_msg_ui("Sistema: ", "assistant" if ok else "user", msg)
                    self._atualizar_modelos_ollama_async()
                except Exception:
                    pass

            try:
                self.after(0, _done)
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def _inserir_msg_ui(self, prefixo: str, tag: str, corpo: str) -> None:
        """Insere mensagem com segurança exclusivamente na thread principal da GUI."""
        self.texto_historico.config(state="normal")
        self.texto_historico.insert("end", prefixo, tag)
        self.texto_historico.insert("end", f"{corpo}\n\n")
        self.texto_historico.config(state="disabled")
        self.texto_historico.see("end")

    def _finalizar_processamento_ui(self) -> None:
        self.processando = False
        try:
            self.btn_enviar.configure(state="normal")
        except Exception:
            pass
    
    def _carregar_historico(self) -> None:
        """Carrega histórico da conversa."""
        self.texto_historico.config(state="normal")
        self.texto_historico.delete("1.0", "end")
        
        historico = self.conversa.obter_historico(ultimas_n=20)
        
        for msg in historico:
            role = msg.get("role", "user")
            conteudo = msg.get("content", "")
            
            if role == "user":
                self.texto_historico.insert("end", "Você: ", "user")
                self.texto_historico.insert("end", f"{conteudo}\n\n")
            elif role == "assistant":
                self.texto_historico.insert("end", "IA: ", "assistant")
                self.texto_historico.insert("end", f"{conteudo}\n\n")
        
        self.texto_historico.config(state="disabled")
        self.texto_historico.see("end")
    
    def _enviar_mensagem(self) -> None:
        """Envia mensagem para a IA."""
        mensagem = re.sub(r"^\s*voc[eê]\s*:\s*", "", self.entrada_msg.get() or "", flags=re.IGNORECASE).strip()
        
        if not mensagem:
            messagebox.showwarning("Aviso", "Digite uma mensagem!")
            return
        
        if self.processando:
            messagebox.showinfo("Processando", "Aguarde a resposta anterior...")
            return
        
        # Adicionar mensagem do usuário
        self.texto_historico.config(state="normal")
        self.texto_historico.insert("end", "Você: ", "user")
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
        """Processa resposta da IA consultando o RAG vetorial/KIE e o banco de documentos."""
        try:
            historico = self.conversa.obter_historico(ultimas_n=10)
            ultima_pergunta = ""
            for msg in reversed(historico):
                if msg.get("role") == "user":
                    ultima_pergunta = msg.get("content", "").strip()
                    break

            # 1. Verificar se é apenas saudação/conversa casual (sem termos de busca documental)
            resp_rag = None
            casual = False
            try:
                from .rag import responder, eh_conversa_casual
                casual = eh_conversa_casual(ultima_pergunta) and len(historico) <= 1
                if not casual:
                    resp_rag = responder(
                        pergunta=ultima_pergunta,
                        historico=historico[:-1] if len(historico) > 1 else [],
                        k=5,
                    )
            except Exception as ex_rag:
                import logging
                logging.getLogger(__name__).warning("Falha no pipeline RAG do chat: %s", ex_rag)
                resp_rag = None

            if resp_rag and resp_rag.fontes and resp_rag.texto:
                self.conversa.adicionar_mensagem(resp_rag.texto, role="assistant")
                prov_lbl = f"{resp_rag.provedor} | {resp_rag.modelo}" if getattr(resp_rag, "modelo", "") else resp_rag.provedor
                self.after(
                    0,
                    lambda p=prov_lbl, t=resp_rag.texto: self._inserir_msg_ui(f"IA ({p} | RAG): ", "assistant", t),
                )
                return

            # 2. Conversa casual ou busca sem trechos correspondentes
            info_base = ""
            catalogo_txt = ""
            try:
                from .database import Database
                from .rag import _obter_catalogo_documentos
                st = Database().obter_estatisticas()
                info_base = f" Há atualmente {st.get('total_documentos', 0)} documentos indexados para consulta."
                catalogo_txt = _obter_catalogo_documentos(limite=30)
            except Exception:
                pass

            system_msg = (
                "Você é o assistente do Sistema OCR de Documentos (UNEMAT)."
                f"{info_base} "
                "Responda de forma cordial, objetiva e direta baseando-se apenas nos fatos abaixo. "
                "Se o usuário estiver cumprimentando, cumprimente e informe os documentos disponíveis no acervo. "
                "Se ele perguntar sobre um documento específico cujo conteúdo completo não foi recuperado, cite o arquivo mais próximo do catálogo ou peça palavras-chave."
            )
            if catalogo_txt:
                system_msg += f"\n\n{catalogo_txt}"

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
                max_tokens=800
            )

            resposta = r.texto if r else None

            if resposta:
                if r and r.status == "bloqueado_privacidade":
                    self.after(0, lambda txt=resposta: self._inserir_msg_ui("MODO PRIVADO: ", "user", txt))
                elif r and r.status == "ok":
                    self.conversa.adicionar_mensagem(resposta, role="assistant")
                    self.after(0, lambda p=r.provedor, txt=resposta: self._inserir_msg_ui(f"IA ({p}): ", "assistant", txt))
                else:
                    self.after(0, lambda txt=resposta: self._inserir_msg_ui("Atenção: ", "user", txt))
            else:
                self.after(0, lambda: self._inserir_msg_ui("", "user", "IA indisponível"))

        except Exception as e:
            err_msg = str(e)[:120]
            self.after(0, lambda msg=err_msg: self._inserir_msg_ui("Erro: ", "user", msg))

        finally:
            try:
                self.after(0, self._finalizar_processamento_ui)
            except Exception:
                self.processando = False
    
    def _limpar_chat(self) -> None:
        """Limpa o chat."""
        if messagebox.askyesno("Confirmar", "Limpar histórico da conversa?"):
            self.conversa.limpar_sessao()
            self.texto_historico.config(state="normal")
            self.texto_historico.delete("1.0", "end")
            self.texto_historico.config(state="disabled")
    
    def _exportar_conversa(self) -> None:
        """Exporta conversa para JSON na pasta de resultados ou raiz do projeto."""
        import os
        try:
            from .memory import GerenciadorSessoes
            from .config import obter_raiz_projeto
            gerenciador = GerenciadorSessoes()
            pasta_out = os.path.join(obter_raiz_projeto(), "resultados")
            os.makedirs(pasta_out, exist_ok=True)
            arquivo = os.path.join(pasta_out, f"conversa_{self.sessao_id}.json")
            gerenciador.exportar_sessao_json(self.sessao_id, arquivo)
            messagebox.showinfo("Sucesso", f"Exportado para:\n{arquivo}")
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao exportar: {e}")
