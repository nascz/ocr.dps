"""Seletor leve e responsivo de documentos (tk.Listbox nativo, zero lag no redimensionamento)."""
import os
import subprocess
import sys
import tkinter as tk
from tkinter import messagebox
import customtkinter as ctk

try:
    from .ocr_funcoes import listar_imagens
except (ImportError, ModuleNotFoundError):
    from ocr_funcoes import listar_imagens

from .theme import PALETA


class ImageSelector(ctk.CTkFrame):
    def __init__(self, parent, imagens_dir, on_select_change=None, **kwargs):
        super().__init__(parent, fg_color="transparent", **kwargs)
        self.imagens_dir = imagens_dir
        self.on_select_change = on_select_change
        self.imagens_selecionadas = set()
        self.imagens_lista = []
        self._visiveis_lista = []
        self._item_widgets = {}

        # 1. Header com título e contador
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", pady=(0, 6))

        self.label_title = ctk.CTkLabel(
            header,
            text="ARQUIVOS NA PASTA",
            font=("Segoe UI", 11, "bold"),
            text_color=PALETA["accent"],
        )
        self.label_title.pack(side="left", anchor="w")

        self.label_count = ctk.CTkLabel(
            header,
            text="0 selecionados",
            font=("Consolas", 10),
            text_color=PALETA["texto_secundario"],
        )
        self.label_count.pack(side="right", anchor="e")

        # 2. Barra de filtro rápido
        self.filtro_var = ctk.StringVar(value="")
        self.entry_filtro = ctk.CTkEntry(
            self,
            textvariable=self.filtro_var,
            placeholder_text="Filtrar arquivos por nome...",
            font=("Segoe UI", 10),
            fg_color=PALETA["console_bg"],
            text_color=PALETA["texto_principal"],
            border_width=1,
            border_color=PALETA["borda_aero"],
            corner_radius=5,
            height=28,
        )
        self.entry_filtro.pack(fill="x", pady=(0, 6))
        self.entry_filtro.bind("<KeyRelease>", lambda e: self._renderizar_lista())

        # 3. Lista nativa leve (1 único widget vs centenas de canvas arredondados -> drag/resize fluido)
        list_container = ctk.CTkFrame(
            self,
            fg_color=PALETA["console_bg"],
            corner_radius=6,
            border_color=PALETA["borda_aero"],
            border_width=1,
        )
        list_container.pack(fill="both", expand=True, pady=(0, 8))

        self.listbox = tk.Listbox(
            list_container,
            selectmode=tk.MULTIPLE,
            exportselection=False,
            font=("Consolas", 9),
            bg=PALETA["console_bg"],
            fg=PALETA["texto_principal"],
            selectbackground=PALETA["botao_primario"],
            selectforeground=PALETA["texto_branco"],
            activestyle="none",
            relief="flat",
            bd=0,
            highlightthickness=0,
        )
        scroll = ctk.CTkScrollbar(list_container, command=self.listbox.yview)
        self.listbox.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y", padx=(0, 3), pady=4)
        self.listbox.pack(side="left", fill="both", expand=True, padx=(6, 2), pady=4)

        self.listbox.bind("<<ListboxSelect>>", self._on_listbox_select)

        # 4. Botões de Ação Superiores
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(fill="x", pady=(0, 4))

        ctk.CTkButton(
            btn_frame,
            text="Atualizar Lista",
            font=("Segoe UI", 9, "bold"),
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_principal"],
            border_width=1,
            border_color=PALETA["borda_aero"],
            command=self.refresh,
            height=28,
            corner_radius=5,
        ).pack(side="left", padx=(0, 3), fill="x", expand=True)

        ctk.CTkButton(
            btn_frame,
            text="Abrir Pasta",
            font=("Segoe UI", 9, "bold"),
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_principal"],
            border_width=1,
            border_color=PALETA["borda_aero"],
            command=self.open_folder,
            height=28,
            corner_radius=5,
        ).pack(side="left", padx=(3, 0), fill="x", expand=True)

        # 5. Botões de Seleção
        select_btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        select_btn_frame.pack(fill="x")

        ctk.CTkButton(
            select_btn_frame,
            text="Selecionar Visíveis",
            font=("Segoe UI", 9),
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["accent"],
            border_width=1,
            border_color=PALETA["borda_aero"],
            command=self.select_all,
            height=26,
            corner_radius=5,
        ).pack(side="left", padx=(0, 3), fill="x", expand=True)

        ctk.CTkButton(
            select_btn_frame,
            text="Limpar Seleção",
            font=("Segoe UI", 9),
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_secundario"],
            border_width=1,
            border_color=PALETA["borda_aero"],
            command=self.clear_selection,
            height=26,
            corner_radius=5,
        ).pack(side="left", padx=(3, 0), fill="x", expand=True)

        self.refresh()

    def refresh(self):
        """Atualiza lista de arquivos mantendo seleções válidas."""
        try:
            self.imagens_lista = listar_imagens(self.imagens_dir)
        except Exception as e:
            print(f"Erro ao listar arquivos: {e}")
            self.imagens_lista = []

        self.imagens_selecionadas = self.imagens_selecionadas.intersection(set(self.imagens_lista))
        self._renderizar_lista()
        self._update_count()
        self._notify_change()

    def _arquivos_filtrados(self):
        termo = (self.filtro_var.get() or "").strip().lower()
        if not termo:
            return list(self.imagens_lista)
        return [img for img in self.imagens_lista if termo in img.lower()]

    def _formatar_tamanho(self, nome_arquivo: str) -> str:
        try:
            caminho = os.path.join(self.imagens_dir, nome_arquivo)
            kb = os.path.getsize(caminho) / 1024.0
            if kb >= 1024.0:
                return f"{kb / 1024.0:.1f} MB"
            return f"{max(1, int(kb))} KB"
        except Exception:
            return ""

    def _renderizar_lista(self):
        self._visiveis_lista = self._arquivos_filtrados()
        self.listbox.configure(state=tk.NORMAL)
        self.listbox.delete(0, tk.END)

        if not self._visiveis_lista:
            msg = "Nenhum arquivo corresponde ao filtro." if self.imagens_lista else "Nenhuma imagem ou PDF na pasta."
            self.listbox.insert(tk.END, msg)
            self.listbox.configure(state=tk.DISABLED)
            return

        for idx, img in enumerate(self._visiveis_lista):
            ext = os.path.splitext(img)[1].lower()
            tag_fmt = "[PDF]" if ext == ".pdf" else "[IMG]"
            tam_str = self._formatar_tamanho(img)
            nome_curto = img if len(img) <= 34 else (img[:31] + "...")
            linha = f" {tag_fmt} {nome_curto}" + (f"  ({tam_str})" if tam_str else "")
            self.listbox.insert(tk.END, linha)
            if img in self.imagens_selecionadas:
                self.listbox.selection_set(idx)

    def _on_listbox_select(self, _event=None):
        if not self._visiveis_lista:
            return
        sel_indices = set(self.listbox.curselection())
        # Atualizar apenas os itens visíveis sem apagar seleções ocultas por filtro
        for idx, img in enumerate(self._visiveis_lista):
            if idx in sel_indices:
                self.imagens_selecionadas.add(img)
            else:
                self.imagens_selecionadas.discard(img)
        self._update_count()
        self._notify_change()

    def select_all(self):
        visiveis = self._arquivos_filtrados()
        self.imagens_selecionadas.update(visiveis)
        if self._visiveis_lista:
            self.listbox.selection_set(0, tk.END)
        self._update_count()
        self._notify_change()

    def clear_selection(self):
        self.imagens_selecionadas.clear()
        self.listbox.selection_clear(0, tk.END)
        self._update_count()
        self._notify_change()

    def get_selected(self):
        return set(self.imagens_selecionadas)

    def open_folder(self):
        try:
            if sys.platform == "win32":
                subprocess.Popen(f'explorer "{self.imagens_dir}"')
            elif sys.platform == "darwin":
                subprocess.Popen(["open", self.imagens_dir])
            else:
                subprocess.Popen(["xdg-open", self.imagens_dir])
            self.after(800, self.refresh)
        except Exception as e:
            messagebox.showerror("Erro", f"Erro ao abrir pasta: {e}")

    def _update_count(self):
        qtd = len(self.imagens_selecionadas)
        total = len(self.imagens_lista)
        self.label_count.configure(text=f"{qtd}/{total} selecionados")

    def _notify_change(self):
        if callable(self.on_select_change):
            try:
                self.on_select_change(set(self.imagens_selecionadas))
            except Exception:
                pass
