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
        super().__init__(parent, **kwargs)
        self.db = db
        
        # Titulo
        titulo = ctk.CTkLabel(
            self,
            text="📊 Estatísticas",
            font=("Segoe UI", 12, "bold"),
            text_color=PALETA["accent"]
        )
        titulo.pack(anchor="w", pady=(0, 10))
        
        # Frame para estatísticas
        self.frame_stats = ctk.CTkFrame(self, fg_color="transparent")
        self.frame_stats.pack(fill="both", expand=True)
        
        self.atualizar_stats()
    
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
                text_color=PALETA["sucesso"] if precisao > 0.8 else PALETA["aviso"],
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
