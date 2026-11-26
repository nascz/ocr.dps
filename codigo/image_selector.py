"""
Image selector widget: encapsula a lista de imagens, seleção e botões de ação.
Estética: Dark Tech-Punk Organizado.
"""
import os
import subprocess
import sys
import customtkinter as ctk
from tkinter import messagebox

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

        # Header com título e contador
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", pady=(0, 6))
        
        self.label_title = ctk.CTkLabel(
            header,
            text="DOCUMENTOS & IMAGENS",
            font=("Segoe UI", 11, "bold"),
            text_color=PALETA["accent"]
        )
        self.label_title.pack(side="left", anchor="w")
        
        self.label_count = ctk.CTkLabel(
            header,
            text="[0 selecionados]",
            font=("Consolas", 10),
            text_color=PALETA["texto_secundario"]
        )
        self.label_count.pack(side="right", anchor="e")

        # Container lista com borda discreta
        self.list_frame = ctk.CTkFrame(
            self,
            fg_color=PALETA["console_bg"],
            corner_radius=6,
            border_color=PALETA["borda_aero"],
            border_width=1
        )
        self.list_frame.pack(fill="both", expand=True, pady=(0, 8))

        # Canvas + scrollbar
        self.canvas = ctk.CTkCanvas(self.list_frame, bg=PALETA["console_bg"], highlightthickness=0, height=220)
        self.scrollbar = ctk.CTkScrollbar(self.list_frame, command=self.canvas.yview)
        self.scrollable_frame = ctk.CTkFrame(self.canvas, fg_color=PALETA["console_bg"])

        self.scrollable_frame.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True, padx=2, pady=2)
        self.scrollbar.pack(side="right", fill="y", padx=2, pady=2)

        # Botões de Ação Superiores
        btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        btn_frame.pack(fill="x", pady=(0, 4))

        ctk.CTkButton(
            btn_frame,
            text="Atualizar",
            font=("Segoe UI", 9, "bold"),
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_principal"],
            command=self.refresh,
            height=28,
            corner_radius=4
        ).pack(side="left", padx=2, fill="x", expand=True)

        ctk.CTkButton(
            btn_frame,
            text="Abrir Pasta",
            font=("Segoe UI", 9, "bold"),
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_principal"],
            command=self.open_folder,
            height=28,
            corner_radius=4
        ).pack(side="left", padx=2, fill="x", expand=True)

        # Botões de Seleção
        select_btn_frame = ctk.CTkFrame(self, fg_color="transparent")
        select_btn_frame.pack(fill="x")

        ctk.CTkButton(
            select_btn_frame,
            text="Marcar Todos",
            font=("Segoe UI", 9),
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["accent"],
            command=self.select_all,
            height=26,
            corner_radius=4
        ).pack(side="left", padx=2, fill="x", expand=True)

        ctk.CTkButton(
            select_btn_frame,
            text="Desmarcar",
            font=("Segoe UI", 9),
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_secundario"],
            command=self.clear_selection,
            height=26,
            corner_radius=4
        ).pack(side="left", padx=2, fill="x", expand=True)

        # Carga inicial
        self.refresh()

    def refresh(self):
        for w in self.scrollable_frame.winfo_children():
            w.destroy()

        self.imagens_lista = listar_imagens(self.imagens_dir)
        if not self.imagens_lista:
            label = ctk.CTkLabel(
                self.scrollable_frame,
                text="Nenhuma imagem ou PDF na pasta.",
                font=("Segoe UI", 10),
                text_color=PALETA["texto_secundario"]
            )
            label.pack(pady=30)
            self.imagens_selecionadas.clear()
            self._notify_change()
            self._update_count()
            return

        for img in self.imagens_lista:
            self._create_item(img)

        self._update_count()

    def _create_item(self, imagem):
        selecionada = imagem in self.imagens_selecionadas
        bg_color = PALETA["fundo_container"] if selecionada else "transparent"

        item_kwargs = {
            "fg_color": bg_color,
            "corner_radius": 4,
            "border_width": 1 if selecionada else 0
        }
        if selecionada:
            item_kwargs["border_color"] = PALETA["accent"]

        item_frame = ctk.CTkFrame(self.scrollable_frame, **item_kwargs)
        item_frame.pack(fill="x", padx=4, pady=2)

        def toggle(img=imagem, frame=item_frame, btn_ref=None):
            if img in self.imagens_selecionadas:
                self.imagens_selecionadas.remove(img)
                frame.configure(fg_color="transparent", border_width=0)
                btn_ref.configure(text=f" {img}", text_color=PALETA["texto_principal"])
            else:
                self.imagens_selecionadas.add(img)
                frame.configure(fg_color=PALETA["fundo_container"], border_color=PALETA["accent"], border_width=1)
                btn_ref.configure(text=f" {img}", text_color=PALETA["accent"])
            self._update_count()
            self._notify_change()

        icon_text = f" {imagem}" if selecionada else f" {imagem}"
        text_col = PALETA["accent"] if selecionada else PALETA["texto_principal"]

        btn = ctk.CTkButton(
            item_frame,
            text=icon_text,
            font=("Segoe UI", 9),
            fg_color="transparent",
            hover_color=PALETA["fundo_claro"],
            text_color=text_col,
            anchor="w",
            height=28,
            corner_radius=4
        )
        btn.configure(command=lambda i=imagem, f=item_frame, b=btn: toggle(i, f, b))
        btn.pack(fill="both", expand=True, padx=4, pady=2)

    def select_all(self):
        self.imagens_selecionadas = set(self.imagens_lista)
        self.refresh()
        self._notify_change()

    def clear_selection(self):
        self.imagens_selecionadas.clear()
        self.refresh()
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
        self.label_count.configure(text=f"[{qtd} selecionado{'s' if qtd != 1 else ''}]")

    def _notify_change(self):
        if callable(self.on_select_change):
            try:
                self.on_select_change(set(self.imagens_selecionadas))
            except Exception:
                pass
