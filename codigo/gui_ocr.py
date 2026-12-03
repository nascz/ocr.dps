import logging
import os
import sys
import threading
from datetime import datetime
import tkinter as tk
from tkinter import filedialog, messagebox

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
from .theme import DarkScrolledText, PALETA, apply_customtkinter_theme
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

        self.spark_canvas = tk.Canvas(
            top_right_row,
            width=84,
            height=24,
            bg=PALETA["header"],
            highlightthickness=0,
            bd=0,
        )
        self.spark_canvas.pack(side="left", padx=(0, 8))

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
            values=["90%", "100%", "115%", "130%", "140%", "150%"],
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
            if esc_val >= 1.45:
                self.escala_menu.set("150%")
            elif esc_val >= 1.35:
                self.escala_menu.set("140%")
            elif esc_val >= 1.22:
                self.escala_menu.set("130%")
            elif esc_val >= 1.08:
                self.escala_menu.set("115%")
            elif esc_val <= 0.94:
                self.escala_menu.set("90%")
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

        footer_right = ctk.CTkFrame(self.status_bar, fg_color="transparent")
        footer_right.pack(side="right", padx=14)

        self.lbl_footer_dot = ctk.CTkLabel(
            footer_right,
            text="●",
            font=("Segoe UI", 10),
            text_color=PALETA["accent"],
        )
        self.lbl_footer_dot.pack(side="left", padx=(0, 5))

        self.lbl_footer_right = ctk.CTkLabel(
            footer_right,
            text="Base SQLite ativa",
            font=("Consolas", 9),
            text_color=PALETA["texto_terciario"],
        )
        self.lbl_footer_right.pack(side="left")

        self._toast_frame = None
        self._toast_job = None
        
        # Criar abas
        self.criar_abas()
        self._atualizar_indicadores_status()
        self._ultimo_update_notificado = None
        if not os.environ.get("PYTEST_CURRENT_TEST"):
            self.root.after(2800, self._verificar_atualizacao_automatica)
    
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
        
        # Barra fina de transição animada acima do conteúdo das abas
        self._transicao_job = None
        self._transicao_bar = ctk.CTkProgressBar(
            self.tab_container,
            height=3,
            corner_radius=2,
            fg_color=PALETA["fundo_escuro"],
            progress_color=PALETA["accent"],
        )
        self._transicao_bar.pack(fill="x", padx=2, pady=(6, 0))
        self._transicao_bar.set(1.0)

        # Frame para conteúdo das abas
        self.content_frame = ctk.CTkFrame(
            self.tab_container,
            fg_color=PALETA["fundo_claro"],
            corner_radius=6,
            border_width=1,
            border_color=PALETA["borda_aero"],
        )
        self.content_frame.pack(fill="both", expand=True, padx=0, pady=(4, 0))
        
        # Criar conteúdo das abas (inicialmente vazio)
        self.abas = {}
        self._historico_dirty = True
        self.mudar_aba("processar")
    
    def _alterar_escala_ui(self, escolha: str):
        """Ajusta dinamicamente a escala dos widgets (90% a 150%) e persiste na config."""
        mapa = {"90%": 0.90, "100%": 1.0, "115%": 1.15, "130%": 1.30, "140%": 1.40, "150%": 1.50}
        fator = mapa.get(escolha, 1.0)
        try:
            ctk.set_widget_scaling(fator)
            cfg = load_config() or {}
            cfg["ui_scale"] = fator
            save_config(cfg)
        except Exception:
            pass

    def _animar_transicao_aba(self):
        """Transição visual fluida na troca de abas (barra de varredura + pulso de borda)."""
        try:
            if getattr(self, "_transicao_job", None) is not None:
                try:
                    self.root.after_cancel(self._transicao_job)
                except Exception:
                    pass
                self._transicao_job = None

            etapas = [
                (0.15, PALETA["accent"]),
                (0.45, PALETA["accent"]),
                (0.78, PALETA["borda_violet"]),
                (1.00, PALETA["borda_aero"]),
            ]

            def _passo(idx: int):
                if idx >= len(etapas):
                    self._transicao_job = None
                    return
                prog, cor = etapas[idx]
                try:
                    self._transicao_bar.set(prog)
                    self.content_frame.configure(border_color=cor)
                except Exception:
                    return
                self._transicao_job = self.root.after(22, lambda: _passo(idx + 1))

            _passo(0)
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

        # Criar aba apenas na primeira vez; nas próximas reexibir instantaneamente!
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
            if tab_name == "resultados" and hasattr(self, "results_viewer"):
                try:
                    self.results_viewer.refresh(force=False)
                except Exception:
                    pass
            elif tab_name == "historico" and getattr(self, "_historico_dirty", False):
                try:
                    self.mostrar_historico()
                    self._historico_dirty = False
                except Exception:
                    pass
            elif tab_name == "stats" and hasattr(self, "stats_panel"):
                try:
                    self.stats_panel.refresh(force=False)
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
                on_documento_processado=self._on_documento_processado,
                on_lote_concluido=self._on_lote_concluido,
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
            
            self.texto_resultado = DarkScrolledText(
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
                # salvar config preservando outras preferencias
                try:
                    cfg = load_config() or {}
                    cfg['imagens_dir'] = self.imagens_dir
                    cfg['resultados_dir'] = self.resultados_dir
                    save_config(cfg)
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
                # salvar config preservando outras preferencias
                try:
                    cfg = load_config() or {}
                    cfg['imagens_dir'] = self.imagens_dir
                    cfg['resultados_dir'] = self.resultados_dir
                    save_config(cfg)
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
        """Marca abas de consulta para atualização sob demanda sem travar processamento em lote."""
        self._historico_dirty = True
        if hasattr(self, 'results_viewer') and self.results_viewer is not None:
            try:
                self.results_viewer.marcar_sujo()
            except Exception:
                pass
        if hasattr(self, 'stats_panel') and self.stats_panel is not None:
            try:
                if self.aba_atual == "stats":
                    self.stats_panel.refresh(force=True)
                else:
                    self.stats_panel.marcar_sujo()
            except Exception:
                pass
        if hasattr(self, 'texto_historico') and self.aba_atual == "historico":
            try:
                self.mostrar_historico()
                self._historico_dirty = False
            except Exception:
                pass
        self._atualizar_indicadores_status()

    def _on_lote_concluido(self, ok: int, err: int):
        """Exibe notificação toast não-bloqueante no topo direito ao finalizar lote."""
        if ok > 0 and err == 0:
            self.mostrar_toast(
                titulo=f"Sucesso: {ok}/{ok}",
                subtitulo="Documento(s) extraído(s), validado(s) e indexado(s) no RAG.",
                cor=PALETA["sucesso"],
            )
        elif ok > 0:
            self.mostrar_toast(
                titulo=f"Concluído: {ok} OK | {err} falha(s)",
                subtitulo="Verifique o log do terminal para detalhes dos arquivos com falha.",
                cor=PALETA["atencao"],
            )
        elif err > 0:
            self.mostrar_toast(
                titulo=f"Falha no lote ({err})",
                subtitulo="Nenhum texto legível foi extraído neste lote.",
                cor=PALETA["erro"],
            )
        self._atualizar_indicadores_status()

    def mostrar_toast(self, titulo: str, subtitulo: str = "", cor=None, duracao_ms: int = 4500):
        """Mostra toast discreto no canto superior direito que fecha automaticamente."""
        cor_borda = cor or PALETA["sucesso"]
        try:
            if getattr(self, "_toast_job", None) is not None:
                try:
                    self.root.after_cancel(self._toast_job)
                except Exception:
                    pass
                self._toast_job = None
            if getattr(self, "_toast_frame", None) is not None:
                try:
                    self._toast_frame.destroy()
                except Exception:
                    pass
                self._toast_frame = None

            toast = ctk.CTkFrame(
                self.root,
                fg_color=PALETA["fundo_container"],
                corner_radius=7,
                border_width=1,
                border_color=cor_borda,
                width=310,
            )
            self._toast_frame = toast

            ctk.CTkFrame(toast, width=4, fg_color=cor_borda, corner_radius=2).pack(side="left", fill="y", padx=(2, 8), pady=6)

            txt_box = ctk.CTkFrame(toast, fg_color="transparent")
            txt_box.pack(side="left", fill="both", expand=True, pady=8)

            ctk.CTkLabel(
                txt_box,
                text=titulo,
                font=("Segoe UI", 11, "bold"),
                text_color=PALETA["texto_principal"],
                anchor="w",
            ).pack(anchor="w")
            if subtitulo:
                ctk.CTkLabel(
                    txt_box,
                    text=subtitulo,
                    font=("Segoe UI", 9),
                    text_color=PALETA["texto_secundario"],
                    wraplength=235,
                    justify="left",
                    anchor="w",
                ).pack(anchor="w", pady=(2, 0))

            ctk.CTkButton(
                toast,
                text="×",
                width=22,
                height=22,
                font=("Segoe UI", 12, "bold"),
                fg_color="transparent",
                hover_color=PALETA["botao_secundario"],
                text_color=PALETA["texto_secundario"],
                command=self._fechar_toast,
            ).pack(side="right", anchor="n", padx=(4, 6), pady=6)

            toast.place(relx=1.0, x=-18, y=78, anchor="ne")
            toast.lift()
            self._toast_job = self.root.after(duracao_ms, self._fechar_toast)
        except Exception:
            pass

    def _fechar_toast(self):
        try:
            if getattr(self, "_toast_job", None) is not None:
                self.root.after_cancel(self._toast_job)
                self._toast_job = None
        except Exception:
            pass
        try:
            if getattr(self, "_toast_frame", None) is not None:
                self._toast_frame.destroy()
                self._toast_frame = None
        except Exception:
            pass

    def _desenhar_sparkline_header(self, pontos: list):
        """Desenha mini gráfico de atividade recente no cabeçalho (Canvas leve)."""
        if not hasattr(self, "spark_canvas") or self.spark_canvas is None:
            return
        try:
            c = self.spark_canvas
            w = 84
            h = 24
            c.delete("all")
            if not pontos or len(pontos) < 2:
                pontos = [4.0, 7.0, 5.0, 9.0, 6.0, 11.0, 7.0, 8.0]
            vals = [float(p) for p in pontos[-14:]]
            vmin = min(vals)
            vmax = max(vals)
            span = (vmax - vmin) or 1.0
            passo_x = (w - 6) / float(max(len(vals) - 1, 1))
            coords = []
            for idx, v in enumerate(vals):
                px = 3 + idx * passo_x
                norm = (v - vmin) / span
                py = (h - 5) - norm * (h - 10)
                coords.append((px, py))

            # Linha de base discreta + área suave + curva ciano
            c.create_line(2, h - 3, w - 2, h - 3, fill=PALETA["borda_aero"], width=1)
            poly = [coords[0][0], h - 3]
            for px, py in coords:
                poly.extend([px, py])
            poly.extend([coords[-1][0], h - 3])
            c.create_polygon(*poly, fill="#0c2836", outline="")

            flat = []
            for px, py in coords:
                flat.extend([px, py])
            c.create_line(*flat, fill=PALETA["accent"], width=1.6, smooth=True)
            lx, ly = coords[-1]
            c.create_oval(lx - 2, ly - 2, lx + 2, ly + 2, fill=PALETA["sucesso"], outline="")
        except Exception:
            pass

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
            modelo_txt = ""
            try:
                from .llm_router import status_provedores, PROVEDORES_REGISTRY
                for p in status_provedores():
                    if not p.get("externo") and p.get("disponivel"):
                        ativo = True
                        nome = p.get("nome", "local")
                        if nome == "ollama":
                            try:
                                from .config import get_config_value
                                modelo_txt = str(get_config_value("ollama_model") or "").strip()
                                if not modelo_txt:
                                    modelo_txt = PROVEDORES_REGISTRY["ollama"]._obter_modelo()
                            except Exception:
                                pass
                        break
            except Exception:
                pass

            amostras_spark = []
            try:
                import sqlite3
                from .db_metricas import get_db_path
                dbp = get_db_path()
                if os.path.exists(dbp):
                    conn = sqlite3.connect(dbp, timeout=2.0)
                    rows = conn.execute(
                        "SELECT latencia_ms FROM execucoes ORDER BY id DESC LIMIT 12"
                    ).fetchall()
                    conn.close()
                    amostras_spark = [max(1.0, float(r[0] or 1.0)) for r in reversed(rows)]
            except Exception:
                pass

            def _apply():
                try:
                    self._desenhar_sparkline_header(amostras_spark)
                    if ativo:
                        tag_mod = f" [{modelo_txt}]" if modelo_txt else " [ONLINE]"
                        self.lbl_llm_status.configure(
                            text=f"IA Local: {nome}{tag_mod}",
                            text_color=PALETA["sucesso"],
                            cursor="",
                        )
                        self.lbl_llm_status.unbind("<Button-1>")
                        if hasattr(self, "lbl_footer_dot"):
                            self.lbl_footer_dot.configure(text_color=PALETA["sucesso"])
                    else:
                        self.lbl_llm_status.configure(
                            text="IA Local: Offline (Clique p/ ligar Ollama)",
                            text_color=PALETA["atencao"],
                            cursor="hand2",
                        )
                        self.lbl_llm_status.bind("<Button-1>", lambda _e: self._ligar_ollama_header())
                        if hasattr(self, "lbl_footer_dot"):
                            self.lbl_footer_dot.configure(text_color=PALETA["accent"])
                except Exception:
                    pass

            try:
                self.root.after(0, _apply)
            except Exception:
                pass

        threading.Thread(target=_check_ia, daemon=True).start()

    def _ligar_ollama_header(self):
        """Inicia o serviço local do Ollama em segundo plano quando clicado no badge."""
        try:
            self.lbl_llm_status.configure(text="IA Local: ligando Ollama...", text_color=PALETA["accent"])
        except Exception:
            pass

        def _worker():
            ok, msg = False, ""
            try:
                from .llm_router import iniciar_servico_ollama
                ok, msg = iniciar_servico_ollama(esperar_s=6.0)
            except Exception as e:
                msg = str(e)

            def _done():
                self.mostrar_toast(
                    titulo="Ollama Local" if ok else "Ollama Offline",
                    subtitulo=msg,
                    cor=PALETA["sucesso"] if ok else PALETA["atencao"],
                )
                self._atualizar_indicadores_status()
                if hasattr(self, "chat_panel") and self.chat_panel is not None:
                    try:
                        self.chat_panel._atualizar_modelos_ollama_async()
                    except Exception:
                        pass

            try:
                self.root.after(0, _done)
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def criar_aba_chat(self, parent_frame=None):
        """Aba para Chat com IA e RAG"""
        alvo = parent_frame or self.content_frame
        try:
            from .chat_panel import ChatPanel
        except (ImportError, ModuleNotFoundError):
            from chat_panel import ChatPanel

        self.chat_panel = ChatPanel(
            alvo, sessao_id="sessao_gui", on_status_change=self._atualizar_indicadores_status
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
            rv = ResultsViewer(
                frame,
                self.resultados_dir,
                on_aprendizado_atualizado=self._on_documento_processado,
            )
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
            command=self.exportar_csv_historico,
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
        self.texto_historico = DarkScrolledText(
            alvo,
            font=("Consolas", 11),
            bg=PALETA["console_bg"],
            fg=PALETA["texto_principal"],
            insertbackground=PALETA["accent"],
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

    def _exibir_previa_csv_modal(self, caminho_csv: str, titulo: str):
        """Exibe o conteúdo de um CSV/Planilha KIE em janela escura tabular com botões de abrir."""
        import csv
        import subprocess

        linhas_fmt = []
        total_regs = 0
        try:
            with open(caminho_csv, "r", encoding="utf-8-sig", errors="replace") as f:
                amostra = f.read(4096)
                f.seek(0)
                delim = ";" if amostra.count(";") >= amostra.count(",") else ","
                rows = list(csv.reader(f, delimiter=delim))
            if rows:
                cab = rows[0]
                dados = rows[1:]
                total_regs = len(dados)
                larguras = [
                    min(28, max(len(str(r[c] if c < len(r) else "")) for r in rows[:120]))
                    for c in range(len(cab))
                ]
                def _fmt(row):
                    celulas = []
                    for idx, w in enumerate(larguras):
                        v = str(row[idx] if idx < len(row) else "").replace("\n", " ")
                        if len(v) > w:
                            v = v[: max(1, w - 1)] + "…"
                        celulas.append(v.ljust(w))
                    return " | ".join(celulas)

                linhas_fmt.append(_fmt(cab))
                linhas_fmt.append("-" * len(linhas_fmt[0]))
                for r in dados:
                    linhas_fmt.append(_fmt(r))
            else:
                linhas_fmt.append("(Arquivo vazio)")
        except Exception as e:
            linhas_fmt.append(f"Erro ao ler CSV: {e}")

        win = ctk.CTkToplevel(self.root)
        win.title(titulo)
        win.geometry("980x560")
        win.configure(fg_color=PALETA["fundo_escuro"])
        try:
            win.transient(self.root)
        except Exception:
            pass

        top_m = ctk.CTkFrame(win, fg_color="transparent")
        top_m.pack(fill="x", padx=14, pady=(12, 6))
        ctk.CTkLabel(
            top_m,
            text=f"{titulo} ({total_regs} registro(s))",
            font=("Segoe UI", 13, "bold"),
            text_color=PALETA["accent"],
        ).pack(side="left")
        ctk.CTkLabel(
            top_m,
            text=caminho_csv,
            font=("Consolas", 9),
            text_color=PALETA["texto_terciario"],
        ).pack(side="right")

        box = DarkScrolledText(
            win,
            font=("Consolas", 9),
            bg=PALETA["console_bg"],
            fg=PALETA["texto_principal"],
            wrap="none",
            padx=8,
            pady=8,
        )
        box.pack(fill="both", expand=True, padx=14, pady=(0, 10))
        box.insert("1.0", "\n".join(linhas_fmt))
        box.config(state="disabled")

        foot = ctk.CTkFrame(win, fg_color="transparent")
        foot.pack(fill="x", padx=14, pady=(0, 12))

        def _abrir_arq():
            try:
                if sys.platform == "win32":
                    os.startfile(caminho_csv)  # type: ignore[attr-defined]
                else:
                    subprocess.Popen(["xdg-open", caminho_csv])
            except Exception as ex:
                messagebox.showerror("Erro", str(ex))

        def _abrir_dir():
            try:
                pasta = os.path.dirname(os.path.abspath(caminho_csv))
                if sys.platform == "win32":
                    subprocess.Popen(f'explorer "{pasta}"')
                else:
                    subprocess.Popen(["xdg-open", pasta])
            except Exception as ex:
                messagebox.showerror("Erro", str(ex))

        ctk.CTkButton(
            foot, text="Abrir Arquivo", command=_abrir_arq,
            fg_color=PALETA["botao_primario"], hover_color=PALETA["botao_hover"],
            text_color=PALETA["texto_branco"], width=120, height=30, corner_radius=5,
        ).pack(side="left", padx=(0, 6))
        ctk.CTkButton(
            foot, text="Abrir Pasta", command=_abrir_dir,
            fg_color=PALETA["botao_secundario"], hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_principal"], border_width=1, border_color=PALETA["borda_aero"],
            width=110, height=30, corner_radius=5,
        ).pack(side="left")
        ctk.CTkButton(
            foot, text="Fechar", command=win.destroy,
            fg_color=PALETA["botao_secundario"], hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_principal"], border_width=1, border_color=PALETA["borda_aero"],
            width=95, height=30, corner_radius=5,
        ).pack(side="right")

    def exportar_csv_historico(self):
        """Exporta histórico para CSV e exibe prévia legível na tela."""
        try:
            caminho = exportar_para_csv(self.gerenciador, self.resultados_dir)
            if not caminho or not os.path.exists(caminho):
                messagebox.showinfo("Aviso", "Nenhum documento no histórico para exportar.")
                return
            self._exibir_previa_csv_modal(caminho, titulo="Exportação do Histórico (CSV)")
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao exportar CSV: {e}")

    def exportar_planilha_kie(self):
        """Exporta planilha CSV consolidada com campos KIE e exibe prévia na tela."""
        try:
            from .exportacao import exportar_lote_planilha

            os.makedirs(self.resultados_dir, exist_ok=True)
            destino = os.path.join(self.resultados_dir, "planilha_kie_consolidada.csv")
            db_path = getattr(getattr(self.gerenciador, "db", None), "db_path", None)
            res = exportar_lote_planilha(destino, db_path=db_path)
            self._exibir_previa_csv_modal(
                res["caminho"],
                titulo=f"Planilha KIE Consolidada ({res['total_linhas']} docs)",
            )
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao exportar planilha KIE: {e}")

    def organizar_pastas_por_classe(self):
        """Organiza cópias dos documentos de entrada e textos em subpastas pela classe detectada."""
        try:
            from .exportacao import organizar_por_classe

            destino = filedialog.askdirectory(
                initialdir=self.imagens_dir,
                title="Selecione a pasta de destino para organizar os arquivos por classe",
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
    
    def _destacar_botao_update(self, result: dict):
        """Atualiza visualmente o botão do topo e exibe toast quando há nova versão no GitHub."""
        ver = result.get("latest_version") or ""
        em_build = bool(result.get("building_release"))
        try:
            if em_build:
                self.update_btn.configure(
                    state="normal",
                    text=f"Compilando v{ver}...",
                    fg_color=PALETA["atencao"],
                    text_color="#0F172A",
                    border_color=PALETA["atencao"],
                    width=165,
                )
                self.lbl_footer_right.configure(
                    text=f"GitHub compilando v{ver}",
                    text_color=PALETA["atencao"],
                )
                if self._ultimo_update_notificado != f"build:{ver}":
                    self._ultimo_update_notificado = f"build:{ver}"
                    self.mostrar_toast(
                        titulo=f"Versão v{ver} detectada no GitHub",
                        subtitulo="Pacote portátil em compilação (~3 min). O botão ficará verde assim que liberar.",
                        cor=PALETA["atencao"],
                        duracao_ms=7000,
                    )
            else:
                self.update_btn.configure(
                    state="normal",
                    text=f"Atualizar p/ v{ver}",
                    fg_color=PALETA["sucesso"],
                    text_color="#FFFFFF",
                    border_color=PALETA["sucesso"],
                    width=165,
                )
                self.lbl_footer_right.configure(
                    text=f"Atualização v{ver} pronta",
                    text_color=PALETA["sucesso"],
                )
                if self._ultimo_update_notificado != f"ready:{ver}":
                    self._ultimo_update_notificado = f"ready:{ver}"
                    self.mostrar_toast(
                        titulo=f"Atualização v{ver} disponível!",
                        subtitulo="Clique em 'Atualizar' no canto superior direito para baixar e instalar.",
                        cor=PALETA["sucesso"],
                        duracao_ms=8500,
                    )
        except Exception:
            pass

    def _verificar_atualizacao_automatica(self):
        """Checagem silenciosa periódica em background (na abertura e a cada 5 min; 45s se compilando)."""
        def _bg():
            prox_ms = 300_000
            try:
                checker = UpdateChecker()
                res = checker.check_for_updates(timeout=6)
                if res.get("available"):
                    if res.get("building_release"):
                        prox_ms = 45_000
                    self.root.after(0, lambda r=res: self._destacar_botao_update(r))
            except Exception:
                pass
            try:
                self.root.after(prox_ms, self._verificar_atualizacao_automatica)
            except Exception:
                pass

        threading.Thread(target=_bg, daemon=True).start()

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
    
    def _restaurar_botao_update_padrao(self):
        self.update_btn.configure(
            state="normal",
            text="Verificar Atualizações",
            fg_color=PALETA["botao_secundario"],
            text_color=PALETA["texto_principal"],
            border_color=PALETA["borda_aero"],
            width=150,
        )

    def _mostrar_resultado_update(self, result, checker):
        """Mostra resultado da verificação de atualização"""
        if result.get('error'):
            self._restaurar_botao_update_padrao()
            messagebox.showwarning(
                "Erro ao Verificar Atualização",
                f"Não foi possível verificar atualizações:\n\n{result['error']}\n\n"
                "Verifique sua conexão com a internet."
            )
            return
        
        if result.get('available'):
            self._destacar_botao_update(result)
            if result.get("building_release") or not result.get("download_url"):
                abrir = messagebox.askyesno(
                    "Pacote em Compilação no GitHub",
                    f"A nova versão v{result['latest_version']} já foi detectada no GitHub!\n\n"
                    f"Versão instalada: v{result['current_version']}\n"
                    f"Status: {result.get('release_notes') or 'Compilando pacote portátil...'}\n\n"
                    "O próprio programa avisará automaticamente assim que o ZIP terminar de compilar (~3 min).\n"
                    "Deseja abrir a página do GitHub Releases no navegador?"
                )
                if abrir:
                    checker.open_releases_page()
                return

            # Nova versão disponível e pronta para baixar
            notas = (result.get('release_notes') or '').strip()
            resumo_notas = (notas[:300] + "...") if len(notas) > 300 else notas
            mensagem = (
                f"Nova versão disponível!\n\n"
                f"Versão atual: v{result['current_version']}\n"
                f"Nova versão: v{result['latest_version']}\n\n"
                f"Novidades:\n{resumo_notas}\n\n"
                f"Deseja baixar e atualizar automaticamente agora?"
            )
            
            resposta = messagebox.askyesno(
                "Atualização Disponível",
                mensagem
            )
            
            if resposta:
                self._baixar_e_aplicar_update(result['download_url'], checker)
        else:
            self._restaurar_botao_update_padrao()
            messagebox.showinfo(
                "Sistema Atualizado",
                f"Você já está usando a versão mais recente!\n\n"
                f"Versão atual: v{result['current_version']}"
            )
    
    def _mostrar_erro_update(self, erro):
        """Mostra erro na verificação"""
        self._restaurar_botao_update_padrao()
        messagebox.showerror("Erro", f"Erro ao verificar atualizações:\n{erro}")
    
    def _baixar_e_aplicar_update(self, download_url, checker):
        """Baixa e aplica a atualização com indicador percentual"""
        self.update_btn.configure(state="disabled", text="Baixando 0%...")
        
        def _on_progress(baixado: int, total: int):
            if total > 0:
                pct = min(100, int(baixado * 100 / total))
                self.root.after(0, lambda p=pct: self.update_btn.configure(text=f"Baixando {p}%..."))

        def download_thread():
            try:
                caminho = checker.download_update(download_url, progress_callback=_on_progress, timeout=180)
                
                if caminho:
                    self.root.after(0, lambda: self._confirmar_instalacao(caminho, checker))
                else:
                    self.root.after(0, lambda: messagebox.showerror(
                        "Erro no Download",
                        "Falha ao baixar a atualização. Tente novamente."
                    ))
                    self.root.after(0, self._restaurar_botao_update_padrao)
            except Exception as e:
                self.root.after(0, lambda: messagebox.showerror(
                    "Erro no Download",
                    f"Erro ao baixar atualização:\n{e}"
                ))
                self.root.after(0, self._restaurar_botao_update_padrao)
        
        threading.Thread(target=download_thread, daemon=True).start()
    
    def _confirmar_instalacao(self, caminho_arquivo, checker):
        """Confirma instalação da atualização"""
        self._restaurar_botao_update_padrao()
        
        mensagem = (
            f"Download concluído com sucesso!\n\n"
            f"Deseja aplicar a atualização e reiniciar o programa agora?\n"
            f"(Seu banco de dados, documentos e configurações serão preservados)"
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

