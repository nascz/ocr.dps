"""
Painel de Processamento de OCR.
Estética: Dark Tech-Punk Organizado com Ações Compactas e Terminal de Extração em Tempo Real.
"""

import os
import threading
from tkinter import filedialog, messagebox, scrolledtext
from typing import Callable, Optional, Set

import customtkinter as ctk

from .theme import PALETA
from .ocr_engines import MOTORES


class ProcessingPanel(ctk.CTkFrame):
    def __init__(
        self,
        parent,
        imagens_dir: str,
        resultados_dir: str,
        process_image_fn: Callable,
        listar_images_fn: Callable,
        gerenciador,
        get_selected_fn: Callable[[], Set[str]],
        processar_pasta_fn: Optional[Callable] = None,
        on_documento_processado: Optional[Callable] = None,
        **kwargs
    ):
        super().__init__(parent, fg_color="transparent", **kwargs)
        self.imagens_dir = imagens_dir
        self.resultados_dir = resultados_dir
        self.process_image_fn = process_image_fn
        self.listar_images_fn = listar_images_fn
        self.gerenciador = gerenciador
        self.get_selected_fn = get_selected_fn
        self.processar_pasta_fn = processar_pasta_fn
        self.on_documento_processado = on_documento_processado
        self.parent = parent
        self.processando = False
        
        # Seleção de motor OCR
        self.motor_var = ctk.StringVar(value="tesseract")

        self._construir_interface()

    def _construir_interface(self):
        # 1. Header do Painel
        header_frame = ctk.CTkFrame(self, fg_color="transparent")
        header_frame.pack(fill="x", pady=(0, 6))

        title = ctk.CTkLabel(
            header_frame,
            text="EXTRAÇÃO & INGESTÃO OCR",
            font=("Segoe UI", 11, "bold"),
            text_color=PALETA["accent"]
        )
        title.pack(side="left")

        btn_copy = ctk.CTkButton(
            header_frame,
            text="Copiar Texto",
            font=("Segoe UI", 9, "bold"),
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_principal"],
            command=self._copiar_texto,
            height=26,
            width=90,
            corner_radius=4
        )
        btn_copy.pack(side="right", padx=(4, 0))

        btn_limpar = ctk.CTkButton(
            header_frame,
            text="Limpar",
            font=("Segoe UI", 9, "bold"),
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_secundario"],
            command=self._limpar_terminal,
            height=26,
            width=70,
            corner_radius=4
        )
        btn_limpar.pack(side="right")

        # 2. Terminal de Extração com Estilo Tech-Punk
        terminal_container = ctk.CTkFrame(
            self,
            fg_color=PALETA["console_bg"],
            corner_radius=6,
            border_color=PALETA["borda_aero"],
            border_width=1
        )
        terminal_container.pack(fill="both", expand=True, pady=(0, 8))

        self.texto_resultado = scrolledtext.ScrolledText(
            terminal_container,
            font=("Consolas", 9),
            bg=PALETA["console_bg"],
            fg=PALETA["texto_principal"],
            insertbackground=PALETA["accent"],
            relief="flat",
            borderwidth=0,
            highlightthickness=0,
            wrap="word"
        )
        self.texto_resultado.pack(fill="both", expand=True, padx=8, pady=8)

        # Configurar tags do terminal
        self.texto_resultado.tag_config("info", foreground=PALETA["accent"])
        self.texto_resultado.tag_config("sucesso", foreground=PALETA["sucesso"])
        self.texto_resultado.tag_config("erro", foreground=PALETA["erro"])
        self.texto_resultado.tag_config("aviso", foreground=PALETA["atencao"])
        self.texto_resultado.tag_config("titulo", foreground=PALETA["accent_violet"], font=("Consolas", 10, "bold"))
        self.texto_resultado.tag_config("resumo", foreground=PALETA["texto_destaque"], font=("Consolas", 9, "bold"))

        # Mensagem inicial do terminal
        self._append("▶ OCR Nexus Engine pronto. Selecione documentos à esquerda para processar.\n", "info")

        # 3. Grade de Botões de Ação Compacta
        btn_grid = ctk.CTkFrame(self, fg_color="transparent")
        btn_grid.pack(fill="x")
        btn_grid.grid_columnconfigure((0, 1, 2, 3, 4), weight=1, uniform="btn")

        self.btn_selected = ctk.CTkButton(
            btn_grid,
            text="▶ Processar Seleção",
            font=("Segoe UI", 10, "bold"),
            fg_color=PALETA["botao_primario"],
            hover_color=PALETA["botao_hover"],
            text_color=PALETA["texto_branco"],
            command=self.process_selected,
            height=34,
            corner_radius=5
        )
        self.btn_selected.grid(row=0, column=0, padx=2, sticky="ew")

        self.btn_all = ctk.CTkButton(
            btn_grid,
            text="Processar Tudo",
            font=("Segoe UI", 10, "bold"),
            fg_color=PALETA["botao_cyan"],
            hover_color=PALETA["botao_cyan_hover"],
            text_color=PALETA["texto_branco"],
            command=self.process_all,
            height=34,
            corner_radius=5
        )
        self.btn_all.grid(row=0, column=1, padx=2, sticky="ew")

        ctk.CTkButton(
            btn_grid,
            text="PDF → Extrair",
            font=("Segoe UI", 10, "bold"),
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_principal"],
            command=self.process_pdf_dialog,
            height=34,
            corner_radius=5
        ).grid(row=0, column=2, padx=2, sticky="ew")

        ctk.CTkButton(
            btn_grid,
            text="Pasta Completa",
            font=("Segoe UI", 10, "bold"),
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_principal"],
            command=self.process_folder_dialog,
            height=34,
            corner_radius=5
        ).grid(row=0, column=3, padx=2, sticky="ew")

        # Novo: Menu suspenso de seleção de motor OCR
        motor_menu = ctk.CTkOptionMenu(
            btn_grid,
            values=["Tesseract", "EasyOCR", "PaddleOCR"],
            variable=self.motor_var,
            font=("Segoe UI", 9),
            fg_color=PALETA["fundo_claro"],
            dropdown_fg_color=PALETA["fundo_escuro"],
            dropdown_text_color=PALETA["texto_principal"],
        )
        motor_menu.grid(row=0, column=4, padx=(4, 2), sticky="ew")

    def _save_text(self, imagem: str, texto: str):
        nome_salvar = os.path.splitext(imagem)[0] + "_texto.txt"
        caminho_salvar = os.path.join(self.resultados_dir, nome_salvar)
        try:
            with open(caminho_salvar, "w", encoding="utf-8") as f:
                f.write(texto)
        except Exception:
            pass

    def _append(self, txt: str, tag: str = ""):
        try:
            if tag:
                self.texto_resultado.insert("end", txt, tag)
            else:
                self.texto_resultado.insert("end", txt)
            self.texto_resultado.see("end")
        except Exception:
            pass

    def _limpar_terminal(self):
        try:
            self.texto_resultado.delete("1.0", "end")
        except Exception:
            pass

    def _copiar_texto(self):
        try:
            conteudo = self.texto_resultado.get("1.0", "end").strip()
            if conteudo:
                self.clipboard_clear()
                self.clipboard_append(conteudo)
                messagebox.showinfo("Copiado", "Texto do terminal copiado para a área de transferência!")
            else:
                messagebox.showinfo("Vazio", "O terminal está vazio.")
        except Exception as e:
            messagebox.showerror("Erro", str(e))

    def process_selected(self):
        if self.processando:
            messagebox.showinfo("Ocupado", "Processamento em andamento...")
            return

        selected = set(self.get_selected_fn() or [])
        if not selected:
            messagebox.showwarning("Aviso", "Nenhum arquivo selecionado na lista!")
            return

        self._limpar_terminal()
        self._append(f"Iniciando OCR para {len(selected)} documento(s)...\n\n", "titulo")
        self.processando = True
        self.btn_selected.configure(state="disabled")

        def _worker():
            processadas = 0
            erros = 0
            for imagem in sorted(selected):
                self._append(f"Extraindo: {imagem}...\n", "info")
                try:
                    resultado = self.process_image_fn(imagem, self.imagens_dir, motor=self.motor_var.get())
                    if resultado:
                        self._save_text(imagem, resultado)
                        tipo, conf = self.gerenciador.adicionar_documento(
                            nome_arquivo=imagem,
                            texto_conteudo=resultado
                        )
                        pct = int(conf * 100)
                        self._append(f"  Concluído! Tipo: [{tipo.upper()}] ({pct}%) -> Indexado no RAG\n\n", "sucesso")
                        processadas += 1
                        if callable(self.on_documento_processado):
                            self.after(0, self.on_documento_processado)
                    else:
                        self._append(f"  Falha na extração de {imagem}\n\n", "erro")
                        erros += 1
                except Exception as e:
                    self._append(f"  Erro em {imagem}: {e}\n\n", "erro")
                    erros += 1

            self._append("─" * 55 + "\n", "info")
            self._append(f"RESUMO: {processadas} sucesso(s), {erros} falha(s)\n", "resumo")
            self.after(0, lambda: self._finalizar_processamento(processadas, erros))

        threading.Thread(target=_worker, daemon=True).start()

    def process_all(self):
        if self.processando:
            messagebox.showinfo("Ocupado", "Processamento em andamento...")
            return

        imagens = list(self.listar_images_fn(self.imagens_dir) or [])
        if not imagens:
            messagebox.showwarning("Aviso", "Nenhum documento encontrado na pasta atual!")
            return

        self._limpar_terminal()
        self._append(f"Ingestão total iniciada ({len(imagens)} arquivos)...\n\n", "titulo")
        self.processando = True
        self.btn_all.configure(state="disabled")

        def _worker():
            processadas = 0
            erros = 0
            for img in imagens:
                self._append(f"Extraindo: {img}...\n", "info")
                try:
                    resultado = self.process_image_fn(img, self.imagens_dir, motor=self.motor_var.get())
                    if resultado:
                        self._save_text(img, resultado)
                        tipo, conf = self.gerenciador.adicionar_documento(
                            nome_arquivo=img,
                            texto_conteudo=resultado
                        )
                        pct = int(conf * 100)
                        self._append(f"  Concluído! Tipo: [{tipo.upper()}] ({pct}%) -> Indexado no RAG\n\n", "sucesso")
                        processadas += 1
                        if callable(self.on_documento_processado):
                            self.after(0, self.on_documento_processado)
                    else:
                        self._append(f"  Falha em {img}\n\n", "erro")
                        erros += 1
                except Exception as e:
                    self._append(f"  Erro em {img}: {e}\n\n", "erro")
                    erros += 1

            self._append("─" * 55 + "\n", "info")
            self._append(f"RESUMO: {processadas} sucesso(s), {erros} falha(s)\n", "resumo")
            self.after(0, lambda: self._finalizar_processamento(processadas, erros))

        threading.Thread(target=_worker, daemon=True).start()

    def _finalizar_processamento(self, ok: int, err: int):
        self.processando = False
        try:
            self.btn_selected.configure(state="normal")
            self.btn_all.configure(state="normal")
        except Exception:
            pass
        if ok > 0:
            messagebox.showinfo("Concluído", f"Processamento concluído com sucesso!\n{ok} documento(s) extraído(s) e indexados no RAG.")

    def process_pdf_dialog(self):
        pdf_path = filedialog.askopenfilename(filetypes=[("PDF", "*.pdf")])
        if not pdf_path:
            return

        traduzir = messagebox.askyesno("Traduzir PDF", "Deseja traduzir o texto para português (pt)?")
        target_lang = "pt" if traduzir else None

        self._limpar_terminal()
        self._append(f"Processando PDF: {os.path.basename(pdf_path)}...\n", "info")

        def _worker_pdf():
            try:
                from .pdf_tools import process_pdf
                texto_path, traducao_path = process_pdf(pdf_path, self.resultados_dir, target_lang=target_lang)
                with open(texto_path, "r", encoding="utf-8") as f:
                    conteudo = f.read()

                self.gerenciador.adicionar_documento(
                    nome_arquivo=os.path.basename(pdf_path),
                    texto_conteudo=conteudo
                )

                self.after(0, lambda: self._append(f"\nPDF indexado com sucesso no RAG!\n\n{conteudo[:800]}...\n", "sucesso"))
                if callable(self.on_documento_processado):
                    self.after(0, self.on_documento_processado)
            except Exception as e:
                self.after(0, lambda err=e: self._append(f"Erro ao processar PDF: {err}\n", "erro"))

        threading.Thread(target=_worker_pdf, daemon=True).start()

    def process_folder_dialog(self):
        if not self.processar_pasta_fn:
            messagebox.showwarning("Aviso", "Funcionalidade não disponível.")
            return

        pasta = filedialog.askdirectory(title="Selecione a pasta de documentos", initialdir=self.imagens_dir)
        if not pasta:
            return

        self._limpar_terminal()
        self._append(f"Varrendo pasta: {pasta}...\n\n", "info")

        def _worker():
            try:
                resultados = self.processar_pasta_fn(pasta, self.resultados_dir)
                sucessos = len(resultados.get("sucesso", []))
                erros = len(resultados.get("erro", []))

                for arquivo, texto in resultados.get("sucesso", []):
                    nome_salvar = os.path.splitext(arquivo)[0] + "_texto.txt"
                    caminho_salvar = os.path.join(self.resultados_dir, nome_salvar)
                    try:
                        with open(caminho_salvar, "w", encoding="utf-8") as f:
                            f.write(texto)
                    except Exception:
                        pass
                    self.gerenciador.adicionar_documento(nome_arquivo=arquivo, texto_conteudo=texto)

                self.after(0, lambda: self._append(f"Concluído: {sucessos} documento(s) indexados no RAG!\n", "sucesso"))
                if callable(self.on_documento_processado):
                    self.after(0, self.on_documento_processado)
            except Exception as e:
                self.after(0, lambda err=e: self._append(f"Erro na pasta: {err}\n", "erro"))

        threading.Thread(target=_worker, daemon=True).start()

    def set_dirs(self, imagens_dir=None, resultados_dir=None):
        if imagens_dir:
            self.imagens_dir = imagens_dir
        if resultados_dir:
            self.resultados_dir = resultados_dir

    def update_gerenciador(self, gerenciador):
        self.gerenciador = gerenciador
