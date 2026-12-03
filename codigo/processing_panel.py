"""
Painel de Processamento de OCR com Pré-Análise Óptica, Revisão Fiel por IA,
Barra de Progresso e Log Estruturado em Tempo Real. Sem emojis.
"""

import os
import threading
from tkinter import filedialog, messagebox
from typing import Callable, Optional, Set

import customtkinter as ctk

from .theme import DarkScrolledText, PALETA
from .ocr_engines import listar_disponiveis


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
        on_lote_concluido: Optional[Callable[[int, int], None]] = None,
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
        self.on_lote_concluido = on_lote_concluido
        self.parent = parent
        self.processando = False
        self._spinner_job = None
        self._spinner_idx = 0
        self._status_base_txt = "Pronto"

        self.motor_var = ctk.StringVar(value="Tesseract")
        self.colaborar_ia_var = ctk.BooleanVar(value=True)
        self.classif_ia_var = ctk.BooleanVar(value=True)

        self._construir_interface()

    def _construir_interface(self):
        # 1. Header do Painel
        header_frame = ctk.CTkFrame(self, fg_color="transparent")
        header_frame.pack(fill="x", pady=(0, 6))

        title = ctk.CTkLabel(
            header_frame,
            text="PIPELINE OCR & PRÉ-ANÁLISE INTELIGENTE",
            font=("Segoe UI", 11, "bold"),
            text_color=PALETA["accent"],
        )
        title.pack(side="left")

        btn_copy = ctk.CTkButton(
            header_frame,
            text="Copiar Log",
            font=("Segoe UI", 9, "bold"),
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_principal"],
            border_width=1,
            border_color=PALETA["borda_aero"],
            command=self._copiar_texto,
            height=26,
            width=88,
            corner_radius=5,
        )
        btn_copy.pack(side="right", padx=(4, 0))

        btn_limpar = ctk.CTkButton(
            header_frame,
            text="Limpar",
            font=("Segoe UI", 9, "bold"),
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_secundario"],
            border_width=1,
            border_color=PALETA["borda_aero"],
            command=self._limpar_terminal,
            height=26,
            width=68,
            corner_radius=5,
        )
        btn_limpar.pack(side="right")

        # 2. Barra de Opções de Pré-Análise e Fidelidade IA
        opts_bar = ctk.CTkFrame(
            self,
            fg_color=PALETA["card_bg"],
            corner_radius=6,
            border_width=1,
            border_color=PALETA["borda_aero"],
        )
        opts_bar.pack(fill="x", pady=(0, 6))

        ctk.CTkLabel(
            opts_bar,
            text="Motor:",
            font=("Segoe UI", 9, "bold"),
            text_color=PALETA["texto_secundario"],
        ).pack(side="left", padx=(10, 4), pady=6)

        mapa_nomes = {
            "tesseract": "Tesseract",
            "ollama_vision": "Ollama Vision",
            "easyocr": "EasyOCR",
            "paddleocr": "PaddleOCR",
        }
        motores_disp = [mapa_nomes.get(m, m.capitalize()) for m in listar_disponiveis()]
        opcoes_menu = ["Tesseract", "Ollama Vision", "EasyOCR", "PaddleOCR"]
        self.motor_menu = ctk.CTkOptionMenu(
            opts_bar,
            values=opcoes_menu,
            variable=self.motor_var,
            font=("Segoe UI", 9),
            fg_color=PALETA["botao_secundario"],
            button_color=PALETA["borda_aero"],
            button_hover_color=PALETA["botao_primario"],
            dropdown_fg_color=PALETA["fundo_escuro"],
            dropdown_text_color=PALETA["texto_principal"],
            width=130,
            height=24,
            corner_radius=4,
        )
        self.motor_menu.pack(side="left", padx=(0, 12), pady=6)

        self.sw_revisao_ia = ctk.CTkSwitch(
            opts_bar,
            text="Pré-Análise + Revisão Fiel IA",
            variable=self.colaborar_ia_var,
            font=("Segoe UI", 9),
            text_color=PALETA["texto_principal"],
            progress_color=PALETA["accent"],
            button_color=PALETA["texto_branco"],
            switch_width=34,
            switch_height=18,
        )
        self.sw_revisao_ia.pack(side="left", padx=(4, 12), pady=6)

        self.sw_classif_ia = ctk.CTkSwitch(
            opts_bar,
            text="Classificação Híbrida IA",
            variable=self.classif_ia_var,
            font=("Segoe UI", 9),
            text_color=PALETA["texto_principal"],
            progress_color=PALETA["botao_primario"],
            button_color=PALETA["texto_branco"],
            switch_width=34,
            switch_height=18,
        )
        self.sw_classif_ia.pack(side="left", padx=(0, 8), pady=6)

        disp_txt = ", ".join(motores_disp) if motores_disp else "Tesseract"
        ctk.CTkLabel(
            opts_bar,
            text=f"Ativo: {disp_txt}",
            font=("Consolas", 9),
            text_color=PALETA["texto_terciario"],
        ).pack(side="right", padx=10)

        # 3. Terminal de Extração
        terminal_container = ctk.CTkFrame(
            self,
            fg_color=PALETA["console_bg"],
            corner_radius=6,
            border_color=PALETA["borda_aero"],
            border_width=1,
        )
        terminal_container.pack(fill="both", expand=True, pady=(0, 6))

        self.texto_resultado = DarkScrolledText(
            terminal_container,
            font=("Consolas", 10),
            bg=PALETA["console_bg"],
            fg=PALETA["texto_principal"],
            insertbackground=PALETA["accent"],
            borderwidth=0,
            highlightthickness=0,
            wrap="word",
        )
        self.texto_resultado.pack(fill="both", expand=True, padx=10, pady=8)

        self.texto_resultado.tag_config("info", foreground=PALETA["accent"])
        self.texto_resultado.tag_config("sucesso", foreground=PALETA["sucesso"])
        self.texto_resultado.tag_config("erro", foreground=PALETA["erro"])
        self.texto_resultado.tag_config("aviso", foreground=PALETA["atencao"])
        self.texto_resultado.tag_config("detalhe", foreground=PALETA["texto_secundario"])
        self.texto_resultado.tag_config("titulo", foreground=PALETA["accent_violet"], font=("Consolas", 10, "bold"))
        self.texto_resultado.tag_config("resumo", foreground=PALETA["texto_destaque"], font=("Consolas", 10, "bold"))

        self._append("[PRONTO] Selecione documentos à esquerda para iniciar pré-análise óptica e extração.\n", "info")

        # 4. Barra de status vivo + progresso discreta
        status_row = ctk.CTkFrame(self, fg_color="transparent")
        status_row.pack(fill="x", pady=(0, 3))

        self.lbl_pipeline_status = ctk.CTkLabel(
            status_row,
            text="[PRONTO] Aguardando seleção de documentos",
            font=("Consolas", 9),
            text_color=PALETA["texto_secundario"],
        )
        self.lbl_pipeline_status.pack(side="left")

        self.lbl_pipeline_pct = ctk.CTkLabel(
            status_row,
            text="0%",
            font=("Consolas", 9, "bold"),
            text_color=PALETA["accent"],
        )
        self.lbl_pipeline_pct.pack(side="right")

        self.progress = ctk.CTkProgressBar(
            self,
            height=6,
            corner_radius=3,
            fg_color=PALETA["console_bg"],
            progress_color=PALETA["accent"],
        )
        self.progress.pack(fill="x", pady=(0, 8))
        self.progress.set(0.0)

        # 5. Grade de Botões de Ação
        btn_grid = ctk.CTkFrame(self, fg_color="transparent")
        btn_grid.pack(fill="x")
        btn_grid.grid_columnconfigure((0, 1, 2, 3), weight=1, uniform="btn")

        self.btn_selected = ctk.CTkButton(
            btn_grid,
            text="Processar Seleção",
            font=("Segoe UI", 10, "bold"),
            fg_color=PALETA["botao_primario"],
            hover_color=PALETA["botao_hover"],
            text_color=PALETA["texto_branco"],
            border_width=1,
            border_color=PALETA["accent_violet"],
            command=self.process_selected,
            height=34,
            corner_radius=5,
        )
        self.btn_selected.grid(row=0, column=0, padx=(0, 3), sticky="ew")

        self.btn_all = ctk.CTkButton(
            btn_grid,
            text="Processar Pasta Atual",
            font=("Segoe UI", 10, "bold"),
            fg_color=PALETA["botao_cyan"],
            hover_color=PALETA["botao_cyan_hover"],
            text_color=PALETA["texto_branco"],
            border_width=1,
            border_color=PALETA["accent"],
            command=self.process_all,
            height=34,
            corner_radius=5,
        )
        self.btn_all.grid(row=0, column=1, padx=3, sticky="ew")

        ctk.CTkButton(
            btn_grid,
            text="Importar PDF",
            font=("Segoe UI", 10, "bold"),
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_principal"],
            border_width=1,
            border_color=PALETA["borda_aero"],
            command=self.process_pdf_dialog,
            height=34,
            corner_radius=5,
        ).grid(row=0, column=2, padx=3, sticky="ew")

        ctk.CTkButton(
            btn_grid,
            text="Escolher Outra Pasta",
            font=("Segoe UI", 10, "bold"),
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_principal"],
            border_width=1,
            border_color=PALETA["borda_aero"],
            command=self.process_folder_dialog,
            height=34,
            corner_radius=5,
        ).grid(row=0, column=3, padx=(3, 0), sticky="ew")

    def _save_text(self, imagem: str, texto: str):
        nome_salvar = os.path.splitext(imagem)[0] + "_texto.txt"
        caminho_salvar = os.path.join(self.resultados_dir, nome_salvar)
        try:
            with open(caminho_salvar, "w", encoding="utf-8") as f:
                f.write(texto)
        except Exception:
            pass

    def _append_safe(self, txt: str, tag: str = ""):
        self.after(0, lambda t=txt, g=tag: self._append(t, g))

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
                messagebox.showinfo("Copiado", "Log copiado para a área de transferência.")
            else:
                messagebox.showinfo("Vazio", "O terminal está vazio.")
        except Exception as e:
            messagebox.showerror("Erro", str(e))

    def _processar_item_unico(self, nome_arquivo: str) -> bool:
        """Executa pré-análise, OCR completo (ou extração PDF), revisão fiel e indexação RAG."""
        caminho_completo = os.path.join(self.imagens_dir, nome_arquivo)
        ext = os.path.splitext(nome_arquivo)[1].lower()
        usar_colab_ia = bool(self.colaborar_ia_var.get())
        usar_classif_ia = bool(self.classif_ia_var.get())
        motor_escolhido = (self.motor_var.get() or "tesseract").strip().lower().replace(" ", "_")

        tamanho_bytes = os.path.getsize(caminho_completo) if os.path.exists(caminho_completo) else 0

        if ext == ".pdf":
            from .pdf_tools import extract_pdf_text
            texto = extract_pdf_text(caminho_completo)
            if not texto or not texto.strip():
                return False
            conf_ocr = 98.0
            detalhe_str = "  Pré-análise: PDF digital nativo | Confiança: 98.0%"
        else:
            from .ocr_funcoes import processar_imagem_completo
            res_ocr = processar_imagem_completo(
                nome_arquivo,
                self.imagens_dir,
                motor=motor_escolhido,
                colaborar_ia=usar_colab_ia,
            )
            if res_ocr is None or not res_ocr.texto:
                return False

            texto = res_ocr.texto
            conf_ocr = float(res_ocr.confianca_ocr or 0.0)
            diag = res_ocr.diagnostico or {}
            pre = diag.get("pre_analise", {}) if isinstance(diag, dict) else {}
            verif = diag.get("verificacao", {}) if isinstance(diag, dict) else {}
            rev_ia = diag.get("revisao_ia", {}) if isinstance(diag, dict) else {}
            tempo_s = (res_ocr.tempos_ms.get("total", 0.0) or 0.0) / 1000.0

            perfil = pre.get("perfil", "padrao")
            cand = diag.get("candidato_escolhido", "binaria")
            autorot = diag.get("auto_rotacao", {}) if isinstance(diag, dict) else {}
            ang_auto = autorot.get("angulo", 0) if isinstance(autorot, dict) else 0
            sc_verif = verif.get("score", 0.0)
            status_int = verif.get("integridade_status", "")
            int_tag = f" [{status_int}]" if status_int else ""
            rot_info = f" | auto_rot={ang_auto} graus" if ang_auto else ""
            detalhe_str = (
                f"  Pré-análise: perfil={perfil} (nitidez={pre.get('nitidez', '-')}, filtro={cand}{rot_info})\n"
                f"  Métricas   : confiança={conf_ocr:.1f}% | integridade={sc_verif:.2f}{int_tag} | tempo={tempo_s:.2f}s"
            )
            if rev_ia and (rev_ia.get("linhas_corrigidas", 0) > 0 or rev_ia.get("rejeitadas_guardiao", 0) > 0):
                detalhe_str += (
                    f" | revisão_IA={rev_ia.get('linhas_corrigidas', 0)} corrigida(s)"
                    f" (guardião bloqueou {rev_ia.get('rejeitadas_guardiao', 0)})"
                )

        self._save_text(nome_arquivo, texto)

        # Classificação multiclasse (padrão + IA local se ambíguo e habilitado)
        from .document_classifier import classificar_documento
        tipo_det, conf_tipo = classificar_documento(
            texto=texto,
            nome_arquivo=nome_arquivo,
            usar_ia_local=usar_classif_ia,
        )

        # Verificar duplicidade antes de gravar para alertar o operador em tempo real
        alerta_dup_str = ""
        try:
            from .duplicidade import verificar_duplicidade
            dup_res = verificar_duplicidade(texto=texto, nome_arquivo_atual=nome_arquivo)
            ocorrencias_dup = dup_res.get("ocorrencias", [])
            if ocorrencias_dup:
                oc0 = ocorrencias_dup[0]
                tipo_alerta = "DUPLICATA EXATA" if oc0.get("categoria_duplicidade") == "duplicata_exata" else "MESMO TITULAR"
                alerta_dup_str = (
                    f"  [ALERTA {tipo_alerta}] Já consta em '{oc0['nome_arquivo']}' (ID {oc0['doc_id']}) - {oc0['motivo']}\n"
                )
        except Exception:
            pass

        self.gerenciador.adicionar_documento(
            nome_arquivo=nome_arquivo,
            tipo_documento=tipo_det,
            precisao=conf_ocr,
            texto_conteudo=texto,
            confianca_ocr=conf_ocr,
            caminho_arquivo=caminho_completo,
            tamanho_bytes=tamanho_bytes,
        )

        pct_tipo = int(conf_tipo * 100)
        self._append_safe(detalhe_str + "\n", "detalhe")
        if alerta_dup_str:
            self._append_safe(alerta_dup_str, "aviso")
        self._append_safe(f"  Classificado: [{tipo_det.upper()}] ({pct_tipo}%) -> Salvo e indexado no RAG\n\n", "sucesso")
        return True

    def _iniciar_spinner_status(self, msg: str):
        self._status_base_txt = msg
        self._spinner_idx = 0

        def _tick():
            if not self.processando:
                self._spinner_job = None
                return
            quadros = ("|", "/", "-", "\\")
            simb = quadros[self._spinner_idx % len(quadros)]
            self._spinner_idx += 1
            try:
                self.lbl_pipeline_status.configure(
                    text=f"[{simb}] {self._status_base_txt}",
                    text_color=PALETA["accent"],
                )
            except Exception:
                return
            self._spinner_job = self.after(140, _tick)

        if self._spinner_job is not None:
            try:
                self.after_cancel(self._spinner_job)
            except Exception:
                pass
        _tick()

    def _executar_lote(self, lista_arquivos):
        self._limpar_terminal()
        total = len(lista_arquivos)
        self._append(f"Iniciando pipeline para {total} documento(s)...\n\n", "titulo")
        motor_key = (self.motor_var.get() or "tesseract").strip().lower().replace(" ", "_")
        disp_set = set(listar_disponiveis())
        if motor_key == "ollama_vision" and "ollama_vision" not in disp_set:
            self._append(
                "[AVISO] Motor Ollama Vision indisponivel (nenhum modelo de visao instalado). "
                "Rode no terminal: ollama pull qwen2.5vl:3b — usando fallback Tesseract.\n\n",
                "aviso",
            )
        elif motor_key in ("easyocr", "paddleocr") and motor_key not in disp_set:
            self._append(
                f"[AVISO] Motor opcional '{self.motor_var.get()}' não instalado neste ambiente "
                "(veja requirements-ocr-extra.txt) — usando fallback Tesseract.\n\n",
                "aviso",
            )
        self.processando = True
        self.progress.set(0.0)
        try:
            self.lbl_pipeline_pct.configure(text="0%", text_color=PALETA["accent"])
        except Exception:
            pass
        self._iniciar_spinner_status(f"Processando 0/{total}...")
        self.btn_selected.configure(state="disabled")
        self.btn_all.configure(state="disabled")

        def _worker():
            processadas = 0
            erros = 0
            for idx, arq in enumerate(lista_arquivos, start=1):
                self._status_base_txt = f"Processando [{idx}/{total}]: {arq[:34]}"
                self._append_safe(f"[{idx}/{total}] Processando: {arq}\n", "info")
                try:
                    ok = self._processar_item_unico(arq)
                    if ok:
                        processadas += 1
                        if callable(self.on_documento_processado):
                            self.after(0, self.on_documento_processado)
                    else:
                        self._append_safe(f"  Falha: nenhum texto legível extraído de {arq}\n\n", "erro")
                        erros += 1
                except Exception as e:
                    self._append_safe(f"  Erro em {arq}: {e}\n\n", "erro")
                    erros += 1
                prog = idx / float(total)
                pct_val = int(prog * 100)
                self.after(0, lambda p=prog, pc=pct_val: (self.progress.set(p), self.lbl_pipeline_pct.configure(text=f"{pc}%")))

            self._append_safe("-" * 58 + "\n", "detalhe")
            self._append_safe(f"CONCLUÍDO: {processadas} extraído(s) com sucesso | {erros} falha(s)\n", "resumo")
            self.after(0, lambda: self._finalizar_processamento(processadas, erros))

        threading.Thread(target=_worker, daemon=True).start()

    def process_selected(self):
        if self.processando:
            messagebox.showinfo("Ocupado", "Processamento em andamento...")
            return

        selected = sorted(self.get_selected_fn() or [])
        if not selected:
            messagebox.showwarning("Aviso", "Nenhum arquivo selecionado na lista à esquerda.")
            return

        self._executar_lote(selected)

    def process_all(self):
        if self.processando:
            messagebox.showinfo("Ocupado", "Processamento em andamento...")
            return

        imagens = list(self.listar_images_fn(self.imagens_dir) or [])
        if not imagens:
            messagebox.showwarning("Aviso", "Nenhum documento encontrado na pasta atual.")
            return

        self._executar_lote(imagens)

    def _finalizar_processamento(self, ok: int, err: int):
        self.processando = False
        if getattr(self, "_spinner_job", None) is not None:
            try:
                self.after_cancel(self._spinner_job)
            except Exception:
                pass
            self._spinner_job = None
        try:
            self.btn_selected.configure(state="normal")
            self.btn_all.configure(state="normal")
            cor_fim = PALETA["sucesso"] if ok > 0 and err == 0 else (PALETA["atencao"] if ok > 0 else PALETA["erro"])
            self.lbl_pipeline_status.configure(
                text=f"[CONCLUÍDO] {ok} extraído(s) | {err} falha(s)",
                text_color=cor_fim,
            )
            self.lbl_pipeline_pct.configure(text="100%", text_color=cor_fim)
        except Exception:
            pass
        if callable(self.on_lote_concluido):
            self.on_lote_concluido(ok, err)
        elif ok > 0:
            messagebox.showinfo(
                "Processamento Concluído",
                f"{ok} documento(s) extraído(s), classificado(s) e indexado(s) no RAG."
                + (f"\nFalhas: {err}" if err else ""),
            )

    def process_pdf_dialog(self):
        pdf_path = filedialog.askopenfilename(filetypes=[("Arquivos PDF", "*.pdf")])
        if not pdf_path:
            return

        traduzir = messagebox.askyesno("Traduzir PDF", "Deseja gerar também uma cópia traduzida para português?")
        target_lang = "pt" if traduzir else None

        self._limpar_terminal()
        self._append(f"Processando PDF: {os.path.basename(pdf_path)}...\n", "info")
        self.progress.set(0.2)

        def _worker_pdf():
            try:
                from .pdf_tools import process_pdf
                from .document_classifier import classificar_documento
                texto_path, _ = process_pdf(pdf_path, self.resultados_dir, target_lang=target_lang)
                with open(texto_path, "r", encoding="utf-8") as f:
                    conteudo = f.read()

                nome_arq = os.path.basename(pdf_path)
                tipo_det, conf_t = classificar_documento(
                    conteudo, nome_arquivo=nome_arq, usar_ia_local=bool(self.classif_ia_var.get())
                )
                self.gerenciador.adicionar_documento(
                    nome_arquivo=nome_arq,
                    tipo_documento=tipo_det,
                    precisao=98.0,
                    texto_conteudo=conteudo,
                    confianca_ocr=98.0,
                    caminho_arquivo=pdf_path,
                    tamanho_bytes=os.path.getsize(pdf_path),
                )

                self.after(0, lambda: self.progress.set(1.0))
                self._append_safe(
                    f"PDF classificado como [{tipo_det.upper()}] ({int(conf_t*100)}%) e indexado no RAG!\n\n{conteudo[:650]}...\n",
                    "sucesso",
                )
                if callable(self.on_documento_processado):
                    self.after(0, self.on_documento_processado)
            except Exception as e:
                self._append_safe(f"Erro ao processar PDF: {e}\n", "erro")

        threading.Thread(target=_worker_pdf, daemon=True).start()

    def process_folder_dialog(self):
        if not self.processar_pasta_fn:
            messagebox.showwarning("Aviso", "Funcionalidade não disponível.")
            return

        pasta = filedialog.askdirectory(title="Selecione a pasta de documentos", initialdir=self.imagens_dir)
        if not pasta:
            return

        self.set_dirs(imagens_dir=os.path.abspath(pasta))
        imagens = list(self.listar_images_fn(self.imagens_dir) or [])
        if not imagens:
            messagebox.showwarning("Aviso", "Nenhum documento suportado encontrado nessa pasta.")
            return
        self._executar_lote(imagens)

    def set_dirs(self, imagens_dir=None, resultados_dir=None):
        if imagens_dir:
            self.imagens_dir = imagens_dir
        if resultados_dir:
            self.resultados_dir = resultados_dir

    def update_gerenciador(self, gerenciador):
        self.gerenciador = gerenciador
