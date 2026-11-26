"""
Seletor moderno de documentos e imagens com busca instantânea, rolagem suave nativa
e indicadores de formato/tamanho. Sem emojis.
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

        # 3. Lista rolável nativa do CustomTkinter (largura total + scroll do mouse)
        self.scrollable_frame = ctk.CTkScrollableFrame(
            self,
            fg_color=PALETA["console_bg"],
            corner_radius=6,
            border_color=PALETA["borda_aero"],
            border_width=1,
            scrollbar_button_color=PALETA["botao_secundario"],
            scrollbar_button_hover_color=PALETA["borda_aero"],
        )
        self.scrollable_frame.pack(fill="both", expand=True, pady=(0, 8))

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
        self.imagens_lista = listar_imagens(self.imagens_dir)
        # Remover da seleção itens que não existem mais
        existentes = set(self.imagens_lista)
        self.imagens_selecionadas.intersection_update(existentes)
        self._renderizar_lista()
        self._update_count()
        self._notify_change()

    def _arquivos_filtrados(self):
        termo = (self.filtro_var.get() or "").strip().lower()
        if not termo:
            return list(self.imagens_lista)
        return [img for img in self.imagens_lista if termo in img.lower()]

    def _renderizar_lista(self):
        for w in self.scrollable_frame.winfo_children():
            w.destroy()
        self._item_widgets.clear()

        filtrados = self._arquivos_filtrados()
        if not filtrados:
            msg = "Nenhum arquivo corresponde ao filtro." if self.imagens_lista else "Nenhuma imagem ou PDF na pasta."
            label = ctk.CTkLabel(
                self.scrollable_frame,
                text=msg,
                font=("Segoe UI", 10),
                text_color=PALETA["texto_secundario"],
            )
            label.pack(pady=28)
            return

        for img in filtrados:
            self._create_item(img)

    def _formatar_tamanho(self, nome_arquivo: str) -> str:
        try:
            caminho = os.path.join(self.imagens_dir, nome_arquivo)
            kb = os.path.getsize(caminho) / 1024.0
            if kb >= 1024.0:
                return f"{kb / 1024.0:.1f} MB"
            return f"{max(1, int(kb))} KB"
        except Exception:
            return ""

    def _create_item(self, imagem: str):
        selecionada = imagem in self.imagens_selecionadas
        ext = os.path.splitext(imagem)[1].lower()
        tag_fmt = "[PDF]" if ext == ".pdf" else "[IMG]"
        tam_str = self._formatar_tamanho(imagem)

        item_frame = ctk.CTkFrame(
            self.scrollable_frame,
            fg_color=PALETA["fundo_container"] if selecionada else "transparent",
            corner_radius=5,
            border_width=1 if selecionada else 0,
            border_color=PALETA["accent"] if selecionada else PALETA["borda_aero"],
        )
        item_frame.pack(fill="x", padx=2, pady=2)

        nome_curto = imagem if len(imagem) <= 32 else (imagem[:29] + "...")
        texto_item = f"{tag_fmt} {nome_curto}"
        if tam_str:
            texto_item = f"{texto_item}  ({tam_str})"

        btn = ctk.CTkButton(
            item_frame,
            text=texto_item,
            font=("Consolas", 9),
            fg_color="transparent",
            hover_color=PALETA["fundo_claro"],
            text_color=PALETA["accent"] if selecionada else PALETA["texto_principal"],
            anchor="w",
            height=28,
            corner_radius=4,
        )

        def toggle(img=imagem, frame=item_frame, b=btn):
            if img in self.imagens_selecionadas:
                self.imagens_selecionadas.remove(img)
                frame.configure(fg_color="transparent", border_width=0)
                b.configure(text_color=PALETA["texto_principal"])
            else:
                self.imagens_selecionadas.add(img)
                frame.configure(fg_color=PALETA["fundo_container"], border_color=PALETA["accent"], border_width=1)
                b.configure(text_color=PALETA["accent"])
            self._update_count()
            self._notify_change()

        btn.configure(command=toggle)
        btn.pack(fill="both", expand=True, padx=2, pady=1)
        self._item_widgets[imagem] = (item_frame, btn)

    def select_all(self):
        visiveis = self._arquivos_filtrados()
        self.imagens_selecionadas.update(visiveis)
        self._renderizar_lista()
        self._update_count()
        self._notify_change()

    def clear_selection(self):
        self.imagens_selecionadas.clear()
        self._renderizar_lista()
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
