import logging
import os
import sys
import threading
from datetime import datetime
from tkinter import filedialog, messagebox, scrolledtext

import customtkinter as ctk

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format='[%(asctime)s] %(levelname)s: %(message)s'
)
logger = logging.getLogger(__name__)

# Imports locais (package)
from .auto_updater import UpdateChecker
from .config import load_config, save_config
from .history import GerenciadorDocumentos, exportar_para_csv, gerar_relatorio_estatisticas
from .image_selector import ImageSelector
from .ocr_funcoes import (
    listar_imagens, processar_imagem, processar_pasta
)
from .processing_panel import ProcessingPanel
from .results_viewer import ResultsViewer
from .theme import PALETA, apply_customtkinter_theme
from .version import __version__, get_app_info

apply_customtkinter_theme(ctk)


class OCRguiModerna:
    def __init__(self, root):
        self.root = root
        self.root.title("Sistema OCR - Extração, Classificação e Busca Semântica")
        self.root.geometry("1120x700")
        self.root.minsize(920, 580)
        # Centralizar a janela para melhor UX
        try:
            self.root.update_idletasks()
            screen_width = self.root.winfo_screenwidth()
            screen_height = self.root.winfo_screenheight()
            win_w = 1120
            win_h = 700
            x = (screen_width // 2) - (win_w // 2)
            y = (screen_height // 2) - (win_h // 2)
            self.root.geometry(f"{win_w}x{win_h}+{x}+{y}")
        except Exception:
            pass
        
        self.imagens_dir, self.resultados_dir = self._resolve_paths()
        os.makedirs(self.imagens_dir, exist_ok=True)
        os.makedirs(self.resultados_dir, exist_ok=True)
        
        self.gerenciador = GerenciadorDocumentos(self.resultados_dir)
        self.imagens_selecionadas = set()
        self.imagens_lista = []
        self._logo_header_img = None
        try:
            from .config import obter_raiz_projeto
            ico_p = os.path.join(obter_raiz_projeto(), "app.ico")
            if os.path.exists(ico_p):
                self.root.iconbitmap(ico_p)
        except Exception:
            pass
        self.criar_interface()
    
    def _resolve_paths(self):
        from .config import obter_raiz_projeto
        project_root = obter_raiz_projeto()
        exe_cwd = os.getcwd()
        
        cmd_imagens_dir = sys.argv[1] if len(sys.argv) > 1 else None
        if cmd_imagens_dir and not os.path.isabs(cmd_imagens_dir):
            cmd_imagens_dir = os.path.abspath(cmd_imagens_dir)
        
        candidatos_imagens = [cmd_imagens_dir, os.path.join(exe_cwd, "imagens"), os.path.join(project_root, "imagens")] if cmd_imagens_dir else [os.path.join(exe_cwd, "imagens"), os.path.join(project_root, "imagens")]
        chosen_imagens = next((c for c in candidatos_imagens if c and os.path.isdir(c)), os.path.join(exe_cwd, "imagens"))
        
        candidatos_resultados = [os.path.join(exe_cwd, "resultados", "textos_extraidos"), os.path.join(project_root, "resultados", "textos_extraidos")]
        chosen_resultados = next((c for c in candidatos_resultados if os.path.isdir(c)), os.path.join(exe_cwd, "resultados", "textos_extraidos"))
        
        cfg = load_config() or {}
        imagens_dir = os.path.abspath(cfg.get('imagens_dir') or chosen_imagens)
        resultados_dir = os.path.abspath(cfg.get('resultados_dir') or chosen_resultados)
        
        return imagens_dir, resultados_dir
    
    def criar_interface(self):
        """Cria a interface gráfica moderna"""
        # Frame principal
        self.main_frame = ctk.CTkFrame(self.root, corner_radius=0, fg_color=PALETA["fundo_escuro"])
        self.main_frame.pack(fill="both", expand=True)
        
        # Cabeçalho escuro com borda sutil 1px
        header = ctk.CTkFrame(
            self.main_frame,
            height=72,
            fg_color=PALETA["header"],
            corner_radius=0,
            border_width=1,
            border_color=PALETA["borda_aero"],
        )
        header.pack(fill="x", padx=0, pady=0)
        header.pack_propagate(False)
        
        # Frame interno para comportar logo, título e controles
        header_content = ctk.CTkFrame(header, fg_color="transparent")
        header_content.pack(fill="both", expand=True, padx=18, pady=8)
        
        # Lado esquerdo: Logo + Título
        left_header = ctk.CTkFrame(header_content, fg_color="transparent")
        left_header.pack(side="left", fill="y")

        try:
            from PIL import Image
            from .config import obter_raiz_projeto
            logo_p = os.path.join(obter_raiz_projeto(), "assets", "logo_ocr.png")
            if os.path.exists(logo_p):
                pil_logo = Image.open(logo_p).convert("RGBA")
                ratio = pil_logo.width / float(max(pil_logo.height, 1))
                h_logo = 44
                w_logo = max(44, int(h_logo * ratio))
                self._logo_header_img = ctk.CTkImage(light_image=pil_logo, dark_image=pil_logo, size=(w_logo, h_logo))
                ctk.CTkLabel(left_header, image=self._logo_header_img, text="").pack(side="left", padx=(0, 12))
        except Exception:
            pass

        title_col = ctk.CTkFrame(left_header, fg_color="transparent")
        title_col.pack(side="left", fill="y")
        
        title_label = ctk.CTkLabel(
            title_col,
            text="SISTEMA OCR",
            font=("Segoe UI", 21, "bold"),
            text_color=PALETA["accent"]
        )
        title_label.pack(anchor="w")
        
        subtitle_label = ctk.CTkLabel(
            title_col,
            text="Pré-Análise Óptica, Classificação Multiclasse e RAG Local-First",
            font=("Segoe UI", 10),
            text_color=PALETA["texto_secundario"]
        )
        subtitle_label.pack(anchor="w")
        
        # Lado direito: Badge IA Local + Escala UI + Botão Update + Versão
        right_header = ctk.CTkFrame(header_content, fg_color="transparent")
        right_header.pack(side="right", fill="y")

        top_right_row = ctk.CTkFrame(right_header, fg_color="transparent")
        top_right_row.pack(anchor="e", pady=(10, 0))

        self.lbl_llm_status = ctk.CTkLabel(
            top_right_row,
            text="IA Local: verificando...",
            font=("Consolas", 10, "bold"),
            text_color=PALETA["texto_secundario"],
        )
        self.lbl_llm_status.pack(side="left", padx=(0, 12))

        ctk.CTkLabel(
            top_right_row,
            text="Escala:",
            font=("Segoe UI", 9),
            text_color=PALETA["texto_secundario"],
        ).pack(side="left", padx=(0, 4))

        self.escala_menu = ctk.CTkOptionMenu(
            top_right_row,
            values=["100%", "115%", "130%"],
            command=self._alterar_escala_ui,
            font=("Segoe UI", 9),
            fg_color=PALETA["botao_secundario"],
            button_color=PALETA["borda_aero"],
            button_hover_color=PALETA["botao_primario"],
            dropdown_fg_color=PALETA["fundo_escuro"],
            dropdown_text_color=PALETA["texto_principal"],
            width=74,
            height=26,
            corner_radius=5,
        )
        try:
            from .config import get_config_value
            esc_val = float(get_config_value("ui_scale", 1.05))
            if esc_val >= 1.25:
                self.escala_menu.set("130%")
            elif esc_val >= 1.10:
                self.escala_menu.set("115%")
            else:
                self.escala_menu.set("100%")
        except Exception:
            self.escala_menu.set("100%")
        self.escala_menu.pack(side="left", padx=(0, 10))

        self.update_btn = ctk.CTkButton(
            top_right_row,
            text="Verificar Atualizações",
            font=("Segoe UI", 9),
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_principal"],
            border_width=1,
            border_color=PALETA["borda_aero"],
            corner_radius=5,
            command=self.verificar_atualizacoes,
            height=26,
            width=150
        )
        self.update_btn.pack(side="left", padx=(0, 10))

        version_label = ctk.CTkLabel(
            top_right_row,
            text=f"v{__version__}",
            font=("Consolas", 9),
            text_color=PALETA["texto_terciario"]
        )
        version_label.pack(side="left")
        
        # Container com abas
        self.tab_container = ctk.CTkFrame(self.main_frame, fg_color=PALETA["fundo_escuro"])
        self.tab_container.pack(fill="both", expand=True, padx=14, pady=(12, 8))

        # Rodapé de status discreto
        self.status_bar = ctk.CTkFrame(
            self.main_frame,
            height=26,
            fg_color=PALETA["header"],
            corner_radius=0,
            border_width=1,
            border_color=PALETA["borda_aero"],
        )
        self.status_bar.pack(fill="x", side="bottom")
        self.status_bar.pack_propagate(False)

        self.lbl_footer_left = ctk.CTkLabel(
            self.status_bar,
            text=f"Entrada: {self.imagens_dir}",
            font=("Consolas", 9),
            text_color=PALETA["texto_secundario"],
        )
        self.lbl_footer_left.pack(side="left", padx=14)

        self.lbl_footer_right = ctk.CTkLabel(
            self.status_bar,
            text="Base SQLite ativa",
            font=("Consolas", 9),
            text_color=PALETA["texto_terciario"],
        )
        self.lbl_footer_right.pack(side="right", padx=14)
        
        # Criar abas
        self.criar_abas()
        self._atualizar_indicadores_status()
    
    def criar_abas(self):
        """Cria as abas da aplicação - APENAS FUNCIONAIS"""
        # Frame de botões das abas
        tab_buttons_frame = ctk.CTkFrame(
            self.tab_container,
            fg_color=PALETA["header"],
            height=50,
            corner_radius=6,
            border_width=1,
            border_color=PALETA["borda_aero"],
        )
        tab_buttons_frame.pack(fill="x", padx=0, pady=0)
        tab_buttons_frame.pack_propagate(False)
        
        self.aba_atual = "processar"
        self.tab_buttons = {}
        
        # Botões das abas - APENAS ABAS IMPLEMENTADAS
        tabs_config = [
            ("Processar", "processar"),
            ("Resultados", "resultados"),
            ("Histórico", "historico"),
            ("Chat IA", "chat"),
            ("Estatísticas", "stats"),
        ]
        
        for label, tab_name in tabs_config:
            btn = ctk.CTkButton(
                tab_buttons_frame,
                text=label,
                font=("Segoe UI", 11, "bold"),
                fg_color=PALETA["botao_secundario"],
                hover_color=PALETA["borda_aero"],
                text_color=PALETA["texto_principal"],
                border_width=1,
                border_color=PALETA["borda_aero"],
                corner_radius=5,
                command=lambda t=tab_name: self.mudar_aba(t),
                height=36,
                width=125
            )
            btn.pack(side="left", padx=5, pady=6)
            self.tab_buttons[tab_name] = btn

        # Switch de Modo Privado (LGPD Local-Only) na barra de abas
        try:
            from .llm_router import modo_privado
            priv_inicial = modo_privado()
        except Exception:
            priv_inicial = False
        self.privado_var = ctk.BooleanVar(value=priv_inicial)
        self.sw_privado = ctk.CTkSwitch(
            tab_buttons_frame,
            text="Modo Privado (Local)",
            variable=self.privado_var,
            command=self._alternar_modo_privado,
            font=("Segoe UI", 9, "bold"),
            text_color=PALETA["texto_secundario"],
            progress_color=PALETA["sucesso"],
            button_color=PALETA["texto_branco"],
            switch_width=36,
            switch_height=18,
        )
        self.sw_privado.pack(side="right", padx=12)
        
        # Frame para conteúdo das abas
        self.content_frame = ctk.CTkFrame(
            self.tab_container,
            fg_color=PALETA["fundo_claro"],
            corner_radius=6,
            border_width=1,
            border_color=PALETA["borda_aero"],
        )
        self.content_frame.pack(fill="both", expand=True, padx=0, pady=(10, 0))
        
        # Criar conteúdo das abas (inicialmente vazio)
        self.abas = {}
        self.mudar_aba("processar")
    
    def _alterar_escala_ui(self, escolha: str):
        """Ajusta dinamicamente a escala dos widgets (100% / 115% / 130%) e persiste na config."""
        mapa = {"100%": 1.0, "115%": 1.15, "130%": 1.30}
        fator = mapa.get(escolha, 1.0)
        try:
            ctk.set_widget_scaling(fator)
            cfg = load_config() or {}
            cfg["ui_scale"] = fator
            save_config(cfg)
        except Exception:
            pass

    def _animar_transicao_aba(self):
        """Pulso visual sutil na borda do painel de conteúdo durante a troca de aba."""
        try:
            self.content_frame.configure(border_color=PALETA["accent"])
            self.root.after(180, lambda: self.content_frame.configure(border_color=PALETA["borda_aero"]))
        except Exception:
            pass

    def limpar_content(self):
        """Oculta todas as abas preservando seus widgets e processamentos em andamento."""
        for frame_aba in getattr(self, "abas", {}).values():
            try:
                frame_aba.pack_forget()
            except Exception:
                pass
    
    def mudar_aba(self, tab_name):
        """Alterna para a aba especificada preservando estado, logs e threads em andamento."""
        self.aba_atual = tab_name
        for nome, btn in getattr(self, "tab_buttons", {}).items():
            if nome == tab_name:
                btn.configure(
                    fg_color=PALETA["botao_primario"],
                    hover_color=PALETA["botao_hover"],
                    border_color=PALETA["borda_violet"],
                )
            else:
                btn.configure(
                    fg_color=PALETA["botao_secundario"],
                    hover_color=PALETA["borda_aero"],
                    border_color=PALETA["borda_aero"],
                )

        self.limpar_content()

        # Criar aba apenas na primeira vez; nas próximas apenas reexibir mantendo todo estado!
        if tab_name not in self.abas:
            container = ctk.CTkFrame(self.content_frame, fg_color="transparent")
            self.abas[tab_name] = container
            if tab_name == "processar":
                self.criar_aba_processar(container)
            elif tab_name == "resultados":
                self.criar_aba_resultados(container)
            elif tab_name == "historico":
                self.criar_aba_historico(container)
            elif tab_name == "chat":
                self.criar_aba_chat(container)
            elif tab_name == "stats":
                self.criar_aba_stats(container)
        else:
            # Refresh silencioso dos dados nas abas de consulta
            if tab_name == "resultados" and hasattr(self, "results_viewer"):
                try:
                    self.results_viewer.refresh()
                except Exception:
                    pass
            elif tab_name == "historico":
                try:
                    self.mostrar_historico()
                except Exception:
                    pass
            elif tab_name == "stats" and hasattr(self, "stats_panel"):
                try:
                    self.stats_panel.refresh()
                except Exception:
                    pass

        self.abas[tab_name].pack(fill="both", expand=True)
        self._animar_transicao_aba()
    
    def criar_aba_processar(self, parent_frame=None):
        """Aba para processar imagens (estado persistente entre trocas de aba)"""
        alvo = parent_frame or self.content_frame
        left_frame = ctk.CTkFrame(alvo, fg_color=PALETA["fundo_claro"])
        right_frame = ctk.CTkFrame(alvo, fg_color=PALETA["fundo_claro"])

        alvo.grid_rowconfigure(0, weight=1)
        alvo.grid_columnconfigure(0, weight=4)
        alvo.grid_columnconfigure(1, weight=6)

        left_frame.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
        right_frame.grid(row=0, column=1, sticky="nsew", padx=10, pady=10)
        
        # === LEFT SIDE === (delegado para ImageSelector)
        # ImageSelector CRIA SEU PRÓPRIO TÍTULO - não criar aqui (evita duplicação)
        try:
            from codigo.image_selector import ImageSelector
        except (ImportError, ModuleNotFoundError):
            from image_selector import ImageSelector

        try:
            from codigo.processing_panel import ProcessingPanel
        except (ImportError, ModuleNotFoundError):
            from processing_panel import ProcessingPanel

        try:
            from codigo.results_viewer import ResultsViewer
        except (ImportError, ModuleNotFoundError):
            from results_viewer import ResultsViewer

        # instanciar selector (ele empacota a lista e botões)
        self.selector = ImageSelector(left_frame, self.imagens_dir, on_select_change=self._on_select_change)
        self.selector.pack(fill="both", expand=True)
        
        # Paths display + controls (mostra onde os resultados serão salvos)
        paths_frame = ctk.CTkFrame(left_frame, fg_color="transparent")
        paths_frame.pack(fill="x", pady=(8, 6))

        # Extrair só o nome da pasta
        img_folder_name = os.path.basename(self.imagens_dir)

        self.label_path_images = ctk.CTkLabel(paths_frame, text=f"{img_folder_name}", font=("Segoe UI", 9), text_color=PALETA["texto_secundario"]) 
        self.label_path_images.pack(side="left", anchor="w")
        ctk.CTkButton(paths_frame, text="Alterar", font=("Segoe UI", 9), fg_color=PALETA["botao_secundario"], hover_color=PALETA["borda_aero"], text_color=PALETA["texto_principal"], border_width=1, border_color=PALETA["borda_aero"], corner_radius=5, command=self.choose_images_folder, height=28, width=100).pack(side="right", padx=4)

        paths_frame2 = ctk.CTkFrame(left_frame, fg_color="transparent")
        paths_frame2.pack(fill="x")
        # Extrair só o nome da pasta
        res_folder_name = os.path.basename(self.resultados_dir)
        self.label_path_results = ctk.CTkLabel(paths_frame2, text=f"Resultados: {res_folder_name}", font=("Segoe UI", 9), text_color=PALETA["texto_secundario"]) 
        self.label_path_results.pack(side="left", anchor="w")
        ctk.CTkButton(paths_frame2, text="Alterar", font=("Segoe UI", 9), fg_color=PALETA["botao_secundario"], hover_color=PALETA["borda_aero"], text_color=PALETA["texto_principal"], border_width=1, border_color=PALETA["borda_aero"], corner_radius=5, command=self.choose_results_folder, height=28, width=100).pack(side="right", padx=4)
        
        # === RIGHT SIDE === (delegado ao ProcessingPanel)
        try:
            self.processing_panel = ProcessingPanel(
                right_frame, 
                self.imagens_dir, 
                self.resultados_dir, 
                processar_imagem, 
                listar_imagens, 
                self.gerenciador, 
                get_selected_fn=lambda: self.selector.get_selected(),
                processar_pasta_fn=processar_pasta,
                on_documento_processado=self._on_documento_processado
            )
            self.processing_panel.pack(fill="both", expand=True, pady=(0, 10))
        except Exception as e:
            print(f"[ERRO] ProcessingPanel não carregou: {e}")
            # Fallback: criar área de texto compacta
            title_right = ctk.CTkLabel(
                right_frame, 
                text="Resultado OCR", 
                font=("Segoe UI", 12, "bold"),
                text_color=PALETA["accent"]
            )
            title_right.pack(anchor="w", pady=(0, 8))
            
            # Frame para altura máxima
            texto_frame = ctk.CTkFrame(right_frame, fg_color=PALETA["fundo_escuro"])
            texto_frame.pack(fill="both", expand=True, pady=(0, 10))
            
            self.texto_resultado = scrolledtext.ScrolledText(
                texto_frame, 
                font=("Courier New", 9),
                bg=PALETA["fundo_escuro"], 
                fg=PALETA["sucesso"], 
                insertbackground=PALETA["accent"],
                height=12
            )
            self.texto_resultado.pack(fill="both", expand=True)
        
        # Atualizar lista
        self.atualizar_lista_imagens()

    def choose_images_folder(self):
        """Permite ao usuário escolher a pasta de imagens e atualiza componentes."""
        try:
            pasta = filedialog.askdirectory(initialdir=self.imagens_dir, title="Selecione a pasta de imagens")
            if pasta:
                self.imagens_dir = os.path.abspath(pasta)
                os.makedirs(self.imagens_dir, exist_ok=True)
                # atualizar label
                img_folder_name = os.path.basename(self.imagens_dir)
                self.label_path_images.configure(text=f"Imagens: {img_folder_name}")
                # atualizar selector
                if hasattr(self, 'selector') and self.selector is not None:
                    try:
                        self.selector.imagens_dir = self.imagens_dir
                        self.selector.refresh()
                    except Exception:
                        pass
                # atualizar processing panel
                if hasattr(self, 'processing_panel') and self.processing_panel is not None:
                    try:
                        self.processing_panel.set_dirs(imagens_dir=self.imagens_dir)
                    except Exception:
                        pass
                # salvar config
                try:
                    save_config({'imagens_dir': self.imagens_dir, 'resultados_dir': self.resultados_dir})
                except Exception:
                    pass
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao alterar pasta de imagens: {e}")

    def choose_results_folder(self):
        """Permite ao usuário escolher a pasta de resultados e atualiza componentes."""
        try:
            pasta = filedialog.askdirectory(initialdir=self.resultados_dir, title="Selecione a pasta de resultados")
            if pasta:
                self.resultados_dir = os.path.abspath(pasta)
                os.makedirs(self.resultados_dir, exist_ok=True)
                # atualizar label
                res_folder_name = os.path.basename(self.resultados_dir)
                self.label_path_results.configure(text=f"Resultados: {res_folder_name}")
                # atualizar gerenciador (recria o arquivo de histórico no novo local)
                try:
                    self.gerenciador = GerenciadorDocumentos(self.resultados_dir)
                except Exception:
                    pass
                # atualizar processing panel
                if hasattr(self, 'processing_panel') and self.processing_panel is not None:
                    try:
                        self.processing_panel.set_dirs(resultados_dir=self.resultados_dir)
                        self.processing_panel.update_gerenciador(self.gerenciador)
                    except Exception:
                        pass
                # atualizar histórico exibido
                try:
                    self.mostrar_historico()
                except Exception:
                    pass
                # salvar config
                try:
                    save_config({'imagens_dir': self.imagens_dir, 'resultados_dir': self.resultados_dir})
                except Exception:
                    pass
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao alterar pasta de resultados: {e}")

    def _on_select_change(self, selected_set):
        """Callback do ImageSelector quando a seleção muda"""
        try:
            self.imagens_selecionadas = set(selected_set)
        except Exception:
            pass
    
    def _on_documento_processado(self):
        """Callback acionado após processar documento para atualizar stats e histórico."""
        if hasattr(self, 'stats_panel') and self.stats_panel is not None:
            try:
                self.stats_panel.refresh()
            except Exception:
                pass
        if hasattr(self, 'texto_historico') and self.aba_atual == "historico":
            try:
                self.mostrar_historico()
            except Exception:
                pass
        self._atualizar_indicadores_status()

    def _alternar_modo_privado(self):
        try:
            from .llm_router import definir_modo_privado
            definir_modo_privado(bool(self.privado_var.get()))
        except Exception:
            pass

    def _atualizar_indicadores_status(self):
        """Atualiza rodapé e badge de conectividade IA local em background sem bloquear a GUI."""
        try:
            docs_total = len(self.gerenciador.buscar_documentos())
            self.lbl_footer_left.configure(text=f"Entrada: {self.imagens_dir}")
            self.lbl_footer_right.configure(text=f"{docs_total} documento(s) no SQLite")
        except Exception:
            pass

        def _check_ia():
            ativo = False
            nome = "Offline"
            try:
                from .llm_router import status_provedores
                for p in status_provedores():
                    if not p.get("externo") and p.get("disponivel"):
                        ativo = True
                        nome = p.get("nome", "local")
                        break
            except Exception:
                pass

            def _apply():
                try:
                    if ativo:
                        self.lbl_llm_status.configure(
                            text=f"IA Local: {nome} [ONLINE]",
                            text_color=PALETA["sucesso"],
                        )
                    else:
                        self.lbl_llm_status.configure(
                            text="IA Local: Offline (Fallback Regex)",
                            text_color=PALETA["atencao"],
                        )
                except Exception:
                    pass

            try:
                self.root.after(0, _apply)
            except Exception:
                pass

        threading.Thread(target=_check_ia, daemon=True).start()

    def criar_aba_chat(self, parent_frame=None):
        """Aba para Chat com IA e RAG"""
        alvo = parent_frame or self.content_frame
        try:
            from .chat_panel import ChatPanel
        except (ImportError, ModuleNotFoundError):
            from chat_panel import ChatPanel

        self.chat_panel = ChatPanel(
            alvo, sessao_id="sessao_gui"
        )
        self.chat_panel.pack(fill="both", expand=True, padx=10, pady=10)

    def criar_aba_stats(self, parent_frame=None):
        """Aba para Estatísticas e Dashboard"""
        alvo = parent_frame or self.content_frame
        try:
            from .dashboard import StatsPanel
            from .database import Database
        except (ImportError, ModuleNotFoundError):
            from dashboard import StatsPanel
            from database import Database

        db_path = getattr(self.gerenciador.db, "db_path", None)
        db = Database(db_path) if db_path else Database()
        self.stats_panel = StatsPanel(alvo, db=db)
        self.stats_panel.pack(fill="both", expand=True, padx=10, pady=10)

    def criar_aba_resultados(self, parent_frame=None):
        """Aba para visualizar resultados processados"""
        alvo = parent_frame or self.content_frame
        frame = ctk.CTkFrame(alvo, fg_color=PALETA["fundo_claro"])
        frame.pack(fill="both", expand=True, padx=12, pady=12)

        try:
            rv = ResultsViewer(frame, self.resultados_dir)
            rv.pack(fill="both", expand=True)
            self.results_viewer = rv
        except Exception as e:
            ctk.CTkLabel(frame, text=f"Erro ao carregar ResultsViewer: {e}", text_color=PALETA["erro"]).pack(padx=10, pady=10)
    

    def criar_aba_historico(self, parent_frame=None):
        """Aba para exibir histórico"""
        alvo = parent_frame or self.content_frame
        filter_frame = ctk.CTkFrame(alvo, fg_color="transparent")
        filter_frame.pack(fill="x", padx=15, pady=(15, 10))
        
        ctk.CTkLabel(filter_frame, text="Filtrar por tipo:", font=("Segoe UI", 11), text_color=PALETA["texto_secundario"]).pack(side="left", padx=5)
        
        self.entrada_tipo = ctk.CTkEntry(filter_frame, font=("Segoe UI", 11), width=200, placeholder_text="Digite o tipo...", text_color=PALETA["texto_principal"], fg_color=PALETA["console_bg"], border_width=1, border_color=PALETA["borda_aero"], corner_radius=5)
        self.entrada_tipo.pack(side="left", padx=5)
        
        ctk.CTkButton(
            filter_frame,
            text="Filtrar",
            font=("Segoe UI", 11, "bold"),
            fg_color=PALETA["botao_primario"],
            hover_color=PALETA["botao_hover"],
            text_color=PALETA["texto_principal"],
            corner_radius=5,
            command=self.filtrar_historico,
            height=34,
            width=100
        ).pack(side="left", padx=5)
        
        ctk.CTkButton(
            filter_frame,
            text="Mostrar Tudo",
            font=("Segoe UI", 10, "bold"),
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_principal"],
            border_width=1,
            border_color=PALETA["borda_aero"],
            corner_radius=5,
            command=self.mostrar_historico,
            height=32,
            width=110
        ).pack(side="left", padx=4)

        ctk.CTkButton(
            filter_frame,
            text="Reclassificar Base",
            font=("Segoe UI", 10, "bold"),
            fg_color=PALETA["botao_cyan"],
            hover_color=PALETA["botao_cyan_hover"],
            text_color=PALETA["texto_branco"],
            corner_radius=5,
            command=self.reclassificar_historico,
            height=32,
            width=135
        ).pack(side="left", padx=4)

        ctk.CTkButton(
            filter_frame,
            text="Exportar CSV",
            font=("Segoe UI", 10, "bold"),
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_principal"],
            border_width=1,
            border_color=PALETA["borda_aero"],
            corner_radius=5,
            command=lambda: exportar_para_csv(self.gerenciador, self.resultados_dir) and messagebox.showinfo("Exportado", f"CSV salvo em:\n{self.resultados_dir}"),
            height=32,
            width=96
        ).pack(side="left", padx=3)

        ctk.CTkButton(
            filter_frame,
            text="Planilha KIE",
            font=("Segoe UI", 10, "bold"),
            fg_color=PALETA["botao_primario"],
            hover_color=PALETA["botao_hover"],
            text_color=PALETA["texto_branco"],
            corner_radius=5,
            command=self.exportar_planilha_kie,
            height=32,
            width=100
        ).pack(side="left", padx=3)

        ctk.CTkButton(
            filter_frame,
            text="Organizar Pastas",
            font=("Segoe UI", 10, "bold"),
            fg_color=PALETA["botao_cyan"],
            hover_color=PALETA["botao_cyan_hover"],
            text_color=PALETA["texto_branco"],
            corner_radius=5,
            command=self.organizar_pastas_por_classe,
            height=32,
            width=120
        ).pack(side="left", padx=3)

        ctk.CTkButton(
            filter_frame,
            text="Relatório",
            font=("Segoe UI", 10, "bold"),
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_principal"],
            border_width=1,
            border_color=PALETA["borda_aero"],
            corner_radius=5,
            command=self.exibir_relatorio_estatisticas,
            height=32,
            width=82
        ).pack(side="left", padx=3)
        
        # Tabela de histórico
        self.texto_historico = scrolledtext.ScrolledText(
            alvo,
            font=("Consolas", 11),
            bg=PALETA["console_bg"],
            fg=PALETA["texto_principal"],
            insertbackground=PALETA["accent"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=PALETA["borda_aero"],
            highlightcolor=PALETA["borda_ativa"],
            padx=10,
            pady=8,
        )
        self.texto_historico.pack(fill="both", expand=True, padx=15, pady=(0, 15))
        
        self.mostrar_historico()
    
    def atualizar_lista_imagens(self):
        """Atualiza a lista através do selector"""
        try:
            if hasattr(self, 'selector') and self.selector is not None:
                self.selector.refresh()
        except Exception:
            pass
    
    def criar_item_imagem(self, parent, idx, imagem):
        """Cria um item clicável para cada imagem"""
        # agora delegado para ImageSelector; mantido por compatibilidade
        return
    
    def abrir_pasta_imagens(self):
        """Abre a pasta de imagens no explorador"""
        # Delegado ao selector (mantenha por compatibilidade)
        try:
            if hasattr(self, 'selector') and self.selector is not None:
                self.selector.open_folder()
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao abrir pasta: {str(e)}")
    
    def selecionar_tudo(self):
        if hasattr(self, 'selector') and self.selector is not None:
            self.selector.select_all()
    
    def limpar_selecao(self):
        if hasattr(self, 'selector') and self.selector is not None:
            self.selector.clear_selection()
    
    def atualizar_contador_selecao(self):
        """Atualiza o contador de seleção"""
        # Apenas atualiza selector internamente
        if hasattr(self, 'selector') and self.selector is not None:
            qtd = len(self.selector.get_selected())
    
    def processar_selecionada(self):
        """Processa as imagens selecionadas"""
        # Delegar para processing_panel quando disponível
        try:
            if hasattr(self, 'processing_panel') and self.processing_panel is not None:
                return self.processing_panel.process_selected()
        except Exception:
            pass

        # Fallback: antigo comportamento
        selecionadas = set()
        if hasattr(self, 'selector') and self.selector is not None:
            selecionadas = self.selector.get_selected()
        else:
            selecionadas = getattr(self, 'imagens_selecionadas', set())

        if not selecionadas:
            messagebox.showwarning("Aviso", "Nenhuma imagem selecionada!")
            return

        # minimal fallback processing (kept for compatibility)
        try:
            logger.info(f"[GUI] Processando {len(selecionadas)} imagem(ns): {selecionadas}")
            self.texto_resultado.delete("1.0", "end")
            self.texto_resultado.insert("end", f"Processando {len(selecionadas)} imagem(ns)...\n\n")
            self.root.update()
            for imagem in sorted(selecionadas):
                self.texto_resultado.insert("end", f"{imagem}...\n")
                self.root.update()
                resultado = processar_imagem(imagem, self.imagens_dir)
                if resultado:
                    nome_salvar = imagem.split('.')[0] + "_texto.txt"
                    caminho_salvar = os.path.join(self.resultados_dir, nome_salvar)
                    with open(caminho_salvar, "w", encoding="utf-8") as f:
                        f.write(resultado)
                    self.gerenciador.adicionar_documento(imagem, "genérico")
                    self.texto_resultado.insert("end", f"OK\n\n")
                else:
                    self.texto_resultado.insert("end", f"FALHA\n\n")
            self.mostrar_historico()
            messagebox.showinfo("Sucesso", "Processamento concluído")
        except Exception as e:
            messagebox.showerror("Erro", f"Erro: {str(e)}")
    
    def processar_todas(self):
        """Processa todas as imagens"""
        # Preferir o panel
        try:
            if hasattr(self, 'processing_panel') and self.processing_panel is not None:
                return self.processing_panel.process_all()
        except Exception:
            pass

        # Fallback (compat)
        try:
            imagens = listar_imagens(self.imagens_dir)
            if not imagens:
                messagebox.showwarning("Aviso", "Nenhuma imagem encontrada!")
                return
            logger.info(f"[GUI] Processando TODAS as {len(imagens)} imagens")
            self.texto_resultado.delete("1.0", "end")
            for img in imagens:
                self.texto_resultado.insert("end", f"{img}...\n")
                self.root.update()
                resultado = processar_imagem(img, self.imagens_dir)
                if resultado:
                    nome_salvar = img.split('.')[0] + "_texto.txt"
                    caminho_salvar = os.path.join(self.resultados_dir, nome_salvar)
                    with open(caminho_salvar, "w", encoding="utf-8") as f:
                        f.write(resultado)
                    self.gerenciador.adicionar_documento(img, "genérico")
                    self.texto_resultado.insert("end", f"OK\n")
                else:
                    self.texto_resultado.insert("end", f"FALHA\n")
            self.mostrar_historico()
            messagebox.showinfo("Sucesso", "Processamento concluído!")
        except Exception as e:
            messagebox.showerror("Erro", f"Erro: {str(e)}")
    
    def exibir_relatorio_estatisticas(self):
        """Gera e exibe relatório estatístico consolidado do OCR."""
        try:
            relatorio = gerar_relatorio_estatisticas(self.gerenciador)
            if hasattr(self, 'texto_historico') and self.texto_historico is not None:
                self.texto_historico.delete("1.0", "end")
                self.texto_historico.insert("end", relatorio + "\n")
            else:
                messagebox.showinfo("Relatório Estatístico", relatorio)
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao gerar relatório: {e}")

    def reclassificar_historico(self):
        """Reclassifica todos os documentos do banco com as novas classes documentais."""
        try:
            res = self.gerenciador.reclassificar_todos(usar_ia_local=False)
            self.mostrar_historico()
            messagebox.showinfo(
                "Reclassificação Concluída",
                f"Total analisado: {res['total']} documento(s)\n"
                f"Classes atualizadas: {res['alterados']} documento(s)",
            )
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao reclassificar: {e}")

    def exportar_planilha_kie(self):
        """Exporta planilha CSV consolidada com campos KIE e auditoria de todos os documentos."""
        try:
            from .exportacao import exportar_lote_planilha

            os.makedirs(self.resultados_dir, exist_ok=True)
            destino = os.path.join(self.resultados_dir, "planilha_kie_consolidada.csv")
            db_path = getattr(getattr(self.gerenciador, "db", None), "db_path", None)
            res = exportar_lote_planilha(destino, db_path=db_path)
            messagebox.showinfo(
                "Planilha KIE Exportada",
                f"Total exportado: {res['total_linhas']} documento(s)\n"
                f"Arquivo salvo em:\n{res['caminho']}",
            )
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao exportar planilha KIE: {e}")

    def organizar_pastas_por_classe(self):
        """Organiza cópias dos documentos e textos em subpastas pela classe detectada."""
        try:
            from .exportacao import organizar_por_classe

            destino = filedialog.askdirectory(
                initialdir=self.resultados_dir,
                title="Selecione a pasta de destino para organizar por classe",
            )
            if not destino:
                return

            db_path = getattr(getattr(self.gerenciador, "db", None), "db_path", None)
            res = organizar_por_classe(
                destino,
                db_path=db_path,
                pasta_origem_imagens=self.imagens_dir,
                pasta_resultados=self.resultados_dir,
            )
            messagebox.showinfo(
                "Organização Concluída",
                f"Documentos organizados: {res['documentos_organizados']}\n"
                f"Arquivos copiados: {res['arquivos_copiados']}\n"
                f"Subpastas criadas ({len(res['pastas_criadas'])}): {', '.join(res['pastas_criadas'][:8])}\n\n"
                f"Destino: {res['pasta_destino']}",
            )
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao organizar pastas: {e}")

    def _formatar_linhas_historico(self, documentos):
        header = f"{'ID':<5} {'Arquivo':<34} {'Classe Detectada':<26} {'Conf.':<8} {'Data Processamento':<20}\n"
        header += "-" * 98 + "\n"
        linhas = [header]
        for doc in documentos:
            if len(doc) >= 4:
                arq = str(doc[1] or "")
                if len(arq) > 32:
                    arq = arq[:29] + "..."
                tipo = str(doc[2] or "")[:24]
                prec = float(doc[4] or 0.0) if len(doc) >= 5 else 0.0
                prec_str = f"{prec:.1f}%" if prec > 0 else "-"
                data_s = str(doc[3] or "")[:19]
                linhas.append(f"{str(doc[0]):<5} {arq:<34} {tipo:<26} {prec_str:<8} {data_s:<20}\n")
        return "".join(linhas)

    def mostrar_historico(self):
        """Mostra histórico"""
        if not hasattr(self, 'texto_historico'):
            return
        
        self.texto_historico.delete("1.0", "end")
        documentos = self.gerenciador.buscar_documentos()
        
        if not documentos:
            self.texto_historico.insert("end", "Nenhum documento no histórico\n")
            return
        
        self.texto_historico.insert("end", self._formatar_linhas_historico(documentos))
    
    def filtrar_historico(self):
        """Filtra histórico"""
        tipo = self.entrada_tipo.get().strip()
        
        if not tipo:
            self.mostrar_historico()
            return
        
        if not hasattr(self, 'texto_historico'):
            return
        
        self.texto_historico.delete("1.0", "end")
        documentos = self.gerenciador.buscar_documentos(tipo)
        
        if not documentos:
            self.texto_historico.insert("end", f"Nenhum documento do tipo '{tipo}'\n")
            return
        
        self.texto_historico.insert("end", self._formatar_linhas_historico(documentos))
    
    def verificar_atualizacoes(self):
        """Verifica se há atualizações disponíveis no GitHub"""
        # Desabilita botão durante verificação
        self.update_btn.configure(state="disabled", text="Verificando...")
        
        def check_thread():
            try:
                checker = UpdateChecker()
                result = checker.check_for_updates(timeout=10)
                
                # Volta para thread principal para atualizar GUI
                self.root.after(0, lambda: self._mostrar_resultado_update(result, checker))
            except Exception as e:
                self.root.after(0, lambda: self._mostrar_erro_update(str(e)))
        
        # Executa verificação em thread separada para não travar a GUI
        threading.Thread(target=check_thread, daemon=True).start()
    
    def _mostrar_resultado_update(self, result, checker):
        """Mostra resultado da verificação de atualização"""
        # Reabilita botão
        self.update_btn.configure(state="normal", text="Verificar Atualizações")
        
        if result.get('error'):
            messagebox.showwarning(
                "Erro ao Verificar Atualização",
                f"Não foi possível verificar atualizações:\n\n{result['error']}\n\n"
                "Verifique sua conexão com a internet."
            )
            return
        
        if result['available']:
            # Nova versão disponível
            mensagem = (
                f"Nova versão disponível!\n\n"
                f"Versão atual: {result['current_version']}\n"
                f"Nova versão: {result['latest_version']}\n\n"
                f"Novidades:\n{result['release_notes'][:300]}...\n\n"
                f"Deseja baixar a atualização agora?"
            )
            
            resposta = messagebox.askyesno(
                "Atualização Disponível",
                mensagem
            )
            
            if resposta:
                self._baixar_e_aplicar_update(result['download_url'], checker)
        else:
            # Já está atualizado
            messagebox.showinfo(
                "Sistema Atualizado",
                f"Você já está usando a versão mais recente!\n\n"
                f"Versão atual: {result['current_version']}"
            )
    
    def _mostrar_erro_update(self, erro):
        """Mostra erro na verificação"""
        self.update_btn.configure(state="normal", text="Verificar Atualizações")
        messagebox.showerror("Erro", f"Erro ao verificar atualizações:\n{erro}")
    
    def _baixar_e_aplicar_update(self, download_url, checker):
        """Baixa e aplica a atualização"""
        # Desabilita botão durante download
        self.update_btn.configure(state="disabled", text="Baixando...")
        
        def download_thread():
            try:
                caminho = checker.download_update(download_url)
                
                if caminho:
                    self.root.after(0, lambda: self._confirmar_instalacao(caminho, checker))
                else:
                    self.root.after(0, lambda: messagebox.showerror(
                        "Erro no Download",
                        "Falha ao baixar a atualização. Tente novamente."
                    ))
                    self.root.after(0, lambda: self.update_btn.configure(
                        state="normal", text="Verificar Atualizações"
                    ))
            except Exception as e:
                self.root.after(0, lambda: messagebox.showerror(
                    "Erro no Download",
                    f"Erro ao baixar atualização:\n{e}"
                ))
                self.root.after(0, lambda: self.update_btn.configure(
                    state="normal", text="Verificar Atualizações"
                ))
        
        threading.Thread(target=download_thread, daemon=True).start()
    
    def _confirmar_instalacao(self, caminho_arquivo, checker):
        """Confirma instalação da atualização"""
        self.update_btn.configure(state="normal", text="Verificar Atualizações")
        
        mensagem = (
            f"Download concluído!\n\n"
            f"Arquivo salvo em:\n{caminho_arquivo}\n\n"
            f"Deseja instalar agora?\n"
            f"(O aplicativo será fechado para aplicar a atualização)"
        )
        
        resposta = messagebox.askyesno(
            "Instalar Atualização",
            mensagem
        )
        
        if resposta:
            try:
                checker.apply_update(caminho_arquivo)
            except Exception as e:
                messagebox.showerror(
                    "Erro na Instalação",
                    f"Erro ao aplicar atualização:\n{e}\n\n"
                    f"Você pode instalar manualmente o arquivo em:\n{caminho_arquivo}"
                )






if __name__ == "__main__":
    root = ctk.CTk()
    app = OCRguiModerna(root)
    root.mainloop()

