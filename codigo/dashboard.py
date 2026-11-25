"""
Dashboard para exibir estatísticas do OCR na GUI.

Classes:
  StatsPanel: Painel de estatísticas em CustomTkinter
"""

import customtkinter as ctk
from typing import Optional

from .database import Database
from .theme import PALETA


class StatsPanel(ctk.CTkFrame):
    """Painel de estatísticas para exibir na GUI."""
    
    def __init__(self, parent, db: Optional[Database] = None, **kwargs):
        """
        Inicializa painel de estatísticas.
        
        Args:
            parent: Frame pai
            db: Instância do banco de dados
        """
        kwargs.setdefault("fg_color", PALETA["card_bg"])
        kwargs.setdefault("corner_radius", 6)
        kwargs.setdefault("border_width", 1)
        kwargs.setdefault("border_color", PALETA["borda_aero"])
        super().__init__(parent, **kwargs)
        self.db = db
        
        # Header com título e botões de ação
        header = ctk.CTkFrame(self, fg_color="transparent")
        header.pack(fill="x", padx=12, pady=(10, 8))

        titulo = ctk.CTkLabel(
            header,
            text="📊 Estatísticas & Dashboard",
            font=("Segoe UI", 13, "bold"),
            text_color=PALETA["accent"]
        )
        titulo.pack(side="left")

        btn_refresh = ctk.CTkButton(
            header,
            text="🔄 Atualizar",
            font=("Segoe UI", 10, "bold"),
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_principal"],
            border_width=1,
            border_color=PALETA["borda_aero"],
            corner_radius=5,
            command=self.refresh,
            width=95,
            height=28
        )
        btn_refresh.pack(side="right", padx=4)

        btn_relatorio = ctk.CTkButton(
            header,
            text="📄 Relatório",
            font=("Segoe UI", 10, "bold"),
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_principal"],
            border_width=1,
            border_color=PALETA["borda_aero"],
            corner_radius=5,
            command=self._gerar_relatorio,
            width=95,
            height=28
        )
        btn_relatorio.pack(side="right", padx=4)

        # Frame para estatísticas
        self.frame_stats = ctk.CTkFrame(self, fg_color="transparent")
        self.frame_stats.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        
        self.atualizar_stats()

    def _gerar_relatorio(self) -> None:
        """Gera relatório estatístico e exibe em pop-up."""
        try:
            from tkinter import messagebox
            from .history import GerenciadorDocumentos, gerar_relatorio_estatisticas
            db_path = getattr(self.db, "db_path", None)
            gerenciador = GerenciadorDocumentos(resultados_dir="", db_path=db_path)
            relatorio = gerar_relatorio_estatisticas(gerenciador)
            messagebox.showinfo("Relatório Estatístico", relatorio)
        except Exception as e:
            from tkinter import messagebox
            messagebox.showerror("Erro", f"Erro ao gerar relatório: {e}")
    
    def atualizar_stats(self) -> None:
        """Atualiza estatísticas do banco de dados."""
        # Limpar frame anterior
        for widget in self.frame_stats.winfo_children():
            widget.destroy()
        
        if not self.db:
            label = ctk.CTkLabel(
                self.frame_stats,
                text="Banco de dados não inicializado",
                text_color=PALETA["erro"]
            )
            label.pack(pady=10)
            return
        
        try:
            stats = self.db.obter_estatisticas()
            
            # Total de documentos
            total = stats.get('total_documentos', 0)
            label_total = ctk.CTkLabel(
                self.frame_stats,
                text=f"📁 Total: {total} documentos",
                text_color=PALETA["texto_principal"],
                font=("Segoe UI", 10)
            )
            label_total.pack(anchor="w", pady=2)
            
            # Por tipo
            por_tipo = stats.get('por_tipo', {})
            if por_tipo:
                label_tipo = ctk.CTkLabel(
                    self.frame_stats,
                    text="Por tipo:",
                    text_color=PALETA["texto_secundario"],
                    font=("Segoe UI", 9)
                )
                label_tipo.pack(anchor="w", pady=(5, 2))
                
                for tipo, count in por_tipo.items():
                    label_item = ctk.CTkLabel(
                        self.frame_stats,
                        text=f"  • {tipo}: {count}",
                        text_color=PALETA["texto_principal"],
                        font=("Segoe UI", 9)
                    )
                    label_item.pack(anchor="w", pady=1)
            
            # Tamanho total
            tamanho_mb = stats.get('tamanho_total_mb', 0)
            label_size = ctk.CTkLabel(
                self.frame_stats,
                text=f"💾 Tamanho: {tamanho_mb:.2f} MB",
                text_color=PALETA["texto_principal"],
                font=("Segoe UI", 10)
            )
            label_size.pack(anchor="w", pady=(5, 2))
            
            # Precisão média
            precisao = stats.get('precisao_media', 0)
            label_prec = ctk.CTkLabel(
                self.frame_stats,
                text=f"🎯 Precisão média: {precisao:.1%}",
                text_color=PALETA["sucesso"] if precisao > 0.8 else PALETA["atencao"],
                font=("Segoe UI", 10)
            )
            label_prec.pack(anchor="w", pady=2)
            
        except Exception as e:
            label_erro = ctk.CTkLabel(
                self.frame_stats,
                text=f"Erro ao carregar: {str(e)[:50]}",
                text_color=PALETA["erro"],
                font=("Segoe UI", 9)
            )
            label_erro.pack(pady=10)
    
    def refresh(self) -> None:
        """Atualiza painel de estatísticas."""
        self.atualizar_stats()
