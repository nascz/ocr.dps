"""Painel de processamento: encapsula área de resultado e botões para processar imagens.

API:
  ProcessingPanel(parent, imagens_dir, resultados_dir, process_image_fn, listar_images_fn, gerenciador, get_selected_fn, processar_pasta_fn=None)
"""
import os
import threading
from tkinter import filedialog, messagebox, scrolledtext

import customtkinter as ctk

from .theme import PALETA


class ProcessingPanel(ctk.CTkFrame):
    def __init__(self, parent, imagens_dir, resultados_dir, process_image_fn, listar_images_fn, gerenciador, get_selected_fn, processar_pasta_fn=None, **kwargs):
        super().__init__(parent, **kwargs)
        self.imagens_dir = imagens_dir
        self.resultados_dir = resultados_dir
        self.process_image_fn = process_image_fn
        self.listar_images_fn = listar_images_fn
        self.gerenciador = gerenciador
        self.get_selected_fn = get_selected_fn
        self.processar_pasta_fn = processar_pasta_fn
        self.parent = parent

        title_right = ctk.CTkLabel(self, text="✅ Resultado da Extração", font=("Segoe UI", 12, "bold"), text_color=PALETA["accent"])
        title_right.pack(anchor="w", pady=(0, 10))

        # Slightly smaller detector area: compact font and reasonable height
        self.texto_resultado = scrolledtext.ScrolledText(self, font=("Consolas", 10), height=12, bg=PALETA["fundo_escuro"], fg=PALETA["sucesso"], insertbackground=PALETA["accent"])
        self.texto_resultado.pack(fill="both", expand=True, pady=(0, 10))

        process_btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        process_btn_frame.pack(fill="x")

        ctk.CTkButton(process_btn_frame, text="▶️ Processar Selecionadas", font=("Segoe UI", 10, "bold"), fg_color=PALETA["botao_primario"], hover_color=PALETA["botao_hover"], text_color=PALETA["texto_principal"], command=self.process_selected, height=34).pack(side="left", padx=5, fill="x", expand=True)
        ctk.CTkButton(process_btn_frame, text="⚡ Processar Tudo", font=("Segoe UI", 10, "bold"), fg_color=PALETA["botao_primario"], hover_color=PALETA["botao_hover"], text_color=PALETA["texto_principal"], command=self.process_all, height=34).pack(side="left", padx=5, fill="x", expand=True)
        ctk.CTkButton(process_btn_frame, text="📄 PDF → TXT/Trad", font=("Segoe UI", 10, "bold"), fg_color=PALETA["botao_primario"], hover_color=PALETA["botao_hover"], text_color=PALETA["texto_principal"], command=self.process_pdf_dialog, height=34).pack(side="left", padx=5, fill="x", expand=True)
        ctk.CTkButton(process_btn_frame, text="📁 Selecionar Pasta", font=("Segoe UI", 10, "bold"), fg_color=PALETA["botao_primario"], hover_color=PALETA["botao_hover"], text_color=PALETA["texto_principal"], command=self.process_folder_dialog, height=34).pack(side="left", padx=5, fill="x", expand=True)

    def _save_text(self, imagem, texto):
        nome_salvar = imagem.split('.')[0] + "_texto.txt"
        caminho_salvar = os.path.join(self.resultados_dir, nome_salvar)
        try:
            with open(caminho_salvar, "w", encoding="utf-8") as f:
                f.write(texto)
        except (IOError, OSError):
            pass

    def _append(self, txt):
        try:
            self.texto_resultado.insert("end", txt)
            self.texto_resultado.see("end")
            try:
                self.parent.update()
            except (AttributeError, RuntimeError):
                pass
        except (AttributeError, RuntimeError):
            pass

    def process_selected(self):
        selected = set()
        try:
            selected = set(self.get_selected_fn() or [])
        except (AttributeError, TypeError):
            selected = set()

        if not selected:
            messagebox.showwarning("Aviso", "Nenhuma imagem selecionada!")
            return

        # Run synchronously but keep UI responsive
        processadas = 0
        erros = 0
        self.texto_resultado.delete("1.0", "end")
        self._append(f"⏳ Processando {len(selected)} imagem(ns)...\n\n")

        for imagem in sorted(selected):
            self._append(f"🔄 {imagem}...\n")
            try:
                resultado = self.process_image_fn(imagem, self.imagens_dir)
                if resultado:
                    self._save_text(imagem, resultado)
                    try:
                        # Passar conteúdo para classificação automática
                        tipo_detectado, confianca = self.gerenciador.adicionar_documento(
                            nome_arquivo=imagem,
                            texto_conteudo=resultado  # Passa texto para classificar
                        )
                        self._append(f"✅ OK ({tipo_detectado})\n\n")
                    except Exception as e:
                        self._append(f"⚠️ Erro ao classificar: {e}\n\n")
                        self._append("✅ OK (genérico)\n\n")
                    processadas += 1
                else:
                    self._append("❌ FALHA\n\n")
                    erros += 1
            except Exception as e:
                self._append(f"❌ ERRO: {e}\n\n")
                erros += 1

        self._append("\n" + '='*50 + "\n")
        self._append(f"📊 RESUMO: {processadas} processadas, {erros} erros\n")
        messagebox.showinfo("Sucesso", f"✅ {processadas} imagem(ns) processada(s)!")

    def process_all(self):
        imagens = []
        try:
            imagens = list(self.listar_images_fn(self.imagens_dir) or [])
        except Exception:
            imagens = []

        if not imagens:
            messagebox.showwarning("Aviso", "Nenhuma imagem encontrada!")
            return

        self.texto_resultado.delete("1.0", "end")
        processadas = 0
        erros = 0
        for img in imagens:
            self._append(f"🔄 {img}...\n")
            try:
                resultado = self.process_image_fn(img, self.imagens_dir)
                if resultado:
                    self._save_text(img, resultado)
                    try:
                        self.gerenciador.adicionar_documento(img, "genérico")
                    except Exception:
                        pass
                    self._append("✅ OK\n")
                    processadas += 1
                else:
                    self._append("❌ FALHA\n")
                    erros += 1
            except Exception as e:
                self._append(f"❌ ERRO: {e}\n")
                erros += 1

        self._append("\n" + '='*50 + "\n")
        self._append(f"📊 RESUMO: {processadas} processadas, {erros} erros\n")
        messagebox.showinfo("Sucesso", "⚡ Processamento concluído!")

    def process_pdf_dialog(self):
        """Permite escolher um PDF, extrair texto e opcionalmente traduzir."""
        pdf_path = filedialog.askopenfilename(filetypes=[("PDF", "*.pdf")])
        if not pdf_path:
            return

        traduzir = messagebox.askyesno("Traduzir PDF", "Deseja traduzir o texto para português (pt)?")
        target_lang = "pt" if traduzir else None

        try:
            from .pdf_tools import process_pdf

            texto_path, traducao_path = process_pdf(pdf_path, self.resultados_dir, target_lang=target_lang)

            # Exibir resumo
            self.texto_resultado.delete("1.0", "end")
            with open(texto_path, "r", encoding="utf-8") as f:
                self.texto_resultado.insert("end", f.read())

            msg_parts = [f"✅ Texto salvo em: {texto_path}"]
            if traducao_path:
                msg_parts.append(f"✅ Tradução salva em: {traducao_path}")
            messagebox.showinfo("PDF processado", "\n".join(msg_parts))
        except Exception as e:
            messagebox.showerror("Erro", f"Falha ao processar PDF: {e}")

    def set_dirs(self, imagens_dir=None, resultados_dir=None):
        """Atualiza os diretórios usados pelo painel."""
        if imagens_dir:
            self.imagens_dir = imagens_dir
        if resultados_dir:
            self.resultados_dir = resultados_dir

    def update_gerenciador(self, gerenciador):
        """Substitui o gerenciador de histórico usado."""
        self.gerenciador = gerenciador

    def process_folder_dialog(self):
        """Permite ao usuário selecionar uma pasta e processar todos os documentos (imagens e PDFs)."""
        if not self.processar_pasta_fn:
            messagebox.showwarning("Aviso", "Funcionalidade não disponível.")
            return
        
        pasta = filedialog.askdirectory(
            title="Selecione a pasta com documentos (imagens e PDFs)",
            initialdir=self.imagens_dir
        )
        
        if not pasta:
            return
        
        # Limpar resultado anterior
        self.texto_resultado.delete("1.0", "end")
        self._append("📁 Processando pasta...\n\n")
        
        # Executar em thread para não travar UI
        def processar():
            try:
                # Usar a função de processamento de pasta
                resultados = self.processar_pasta_fn(pasta, self.resultados_dir)
                
                total = resultados.get('total', 0)
                sucessos = len(resultados.get('sucesso', []))
                erros = len(resultados.get('erro', []))
                
                self._append(f"✅ Imagens e PDFs: {sucessos} sucesso, {erros} erro(s)\n\n")
                
                # Mostrar sucessos
                if sucessos > 0:
                    self._append("✅ SUCESSOS:\n")
                    for arquivo, texto in resultados.get('sucesso', []):
                        # Salvar arquivo
                        nome_salvar = arquivo.rsplit('.', 1)[0] + "_texto.txt"
                        caminho_salvar = os.path.join(self.resultados_dir, nome_salvar)
                        try:
                            with open(caminho_salvar, "w", encoding="utf-8") as f:
                                f.write(texto)
                            self._append(f"  • {arquivo}\n")
                            # Adicionar ao histórico
                            try:
                                self.gerenciador.adicionar_documento(arquivo, "genérico")
                            except Exception:
                                pass
                        except Exception as e:
                            self._append(f"  • {arquivo} (erro ao salvar: {e})\n")
                
                # Mostrar erros
                if erros > 0:
                    self._append("\n❌ ERROS:\n")
                    for arquivo, erro in resultados.get('erro', []):
                        self._append(f"  • {arquivo}: {erro}\n")
                
                self._append("\n" + '='*50 + "\n")
                self._append(f"📊 RESUMO: {sucessos} processado(s), {erros} erro(s) de {total} total\n")
                messagebox.showinfo("Sucesso", f"✅ Pasta processada!\n{sucessos} documento(s) extraído(s), {erros} erro(s)")
                
            except Exception as e:
                self._append(f"\n❌ ERRO: {e}\n")
                messagebox.showerror("Erro", f"Erro ao processar pasta: {e}")
        
        thread = threading.Thread(target=processar, daemon=True)
        thread.start()
