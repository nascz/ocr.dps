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
            text="Estatísticas & Dashboard",
            font=("Segoe UI", 13, "bold"),
            text_color=PALETA["accent"]
        )
        titulo.pack(side="left")

        btn_refresh = ctk.CTkButton(
            header,
            text="Atualizar",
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
            text="Relatório",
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

        btn_reclass = ctk.CTkButton(
            header,
            text="Reclassificar Base",
            font=("Segoe UI", 10, "bold"),
            fg_color=PALETA["botao_primario"],
            hover_color=PALETA["botao_hover"],
            text_color=PALETA["texto_branco"],
            corner_radius=5,
            command=self._reclassificar_base,
            width=135,
            height=28
        )
        btn_reclass.pack(side="right", padx=4)

        btn_dup = ctk.CTkButton(
            header,
            text="Auditar Duplicidades",
            font=("Segoe UI", 10, "bold"),
            fg_color=PALETA["botao_cyan"],
            hover_color=PALETA["botao_cyan_hover"],
            text_color=PALETA["texto_branco"],
            corner_radius=5,
            command=self._auditar_duplicidades,
            width=152,
            height=30
        )
        btn_dup.pack(side="right", padx=4)

        btn_limpar_db = ctk.CTkButton(
            header,
            text="Limpar Banco",
            font=("Segoe UI", 10, "bold"),
            fg_color=PALETA["botao_danger"],
            hover_color=PALETA["botao_danger_hover"],
            text_color=PALETA["texto_branco"],
            corner_radius=5,
            command=self._limpar_banco_dados,
            width=112,
            height=30
        )
        btn_limpar_db.pack(side="right", padx=4)

        # Frame para estatísticas
        self.frame_stats = ctk.CTkFrame(self, fg_color="transparent")
        self.frame_stats.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        
        self.atualizar_stats()

    def _gerar_relatorio(self) -> None:
        """Gera relatório estatístico e exibe em janela dedicada."""
        try:
            import os
            from .history import GerenciadorDocumentos, gerar_relatorio_estatisticas
            db_path = getattr(self.db, "db_path", None)
            from .config import obter_raiz_projeto
            raiz = obter_raiz_projeto()
            res_dir = os.path.join(raiz, "resultados", "textos_extraidos")
            gerenciador = GerenciadorDocumentos(resultados_dir=res_dir, db_path=db_path)
            relatorio = gerar_relatorio_estatisticas(gerenciador)

            win = ctk.CTkToplevel(self)
            win.title("Relatório Estatístico do Sistema OCR")
            win.geometry("620x460")
            win.configure(fg_color=PALETA["fundo_escuro"])
            try:
                win.transient(self.winfo_toplevel())
                win.grab_set()
            except Exception:
                pass

            box = ctk.CTkTextbox(
                win,
                font=("Consolas", 11),
                fg_color=PALETA["console_bg"],
                text_color=PALETA["texto_principal"],
                border_width=1,
                border_color=PALETA["borda_aero"],
                corner_radius=6,
            )
            box.pack(fill="both", expand=True, padx=14, pady=(14, 10))
            box.insert("1.0", relatorio)
            box.configure(state="disabled")

            ctk.CTkButton(
                win,
                text="Fechar",
                font=("Segoe UI", 10, "bold"),
                fg_color=PALETA["botao_secundario"],
                hover_color=PALETA["borda_aero"],
                text_color=PALETA["texto_principal"],
                border_width=1,
                border_color=PALETA["borda_aero"],
                corner_radius=5,
                command=win.destroy,
                width=100,
                height=30,
            ).pack(pady=(0, 12))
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

            # Consultar contagem de chunks/textos e precisão real (ignorando registros legados com 0.0)
            total_chunks = 0
            total_textos = 0
            docs_com_prec = 0
            prec_media_positiva = 0.0
            try:
                import sqlite3
                conn = sqlite3.connect(self.db.db_path)
                cur = conn.cursor()
                cur.execute("SELECT COUNT(*) FROM textos_extraidos")
                total_textos = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM chunks")
                total_chunks = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*), AVG(precisao) FROM documentos WHERE precisao > 0")
                row_p = cur.fetchone()
                if row_p and row_p[0]:
                    docs_com_prec = int(row_p[0])
                    prec_media_positiva = float(row_p[1] or 0.0)
                conn.close()
            except Exception:
                pass

            # Consultar métricas de execução (OCR + LLM)
            resumo_prov = {}
            total_execs = 0
            try:
                from .metricas import resumo_por_provedor
                resumo_prov = resumo_por_provedor() or {}
                total_execs = sum(v.get("total_execucoes", 0) for v in resumo_prov.values())
            except Exception:
                pass

            total_docs = stats.get("total_documentos", 0)
            tamanho_mb = stats.get("tamanho_total_mb", 0.0)
            if docs_com_prec > 0:
                prec_pct = prec_media_positiva if prec_media_positiva > 1.0 else (prec_media_positiva * 100.0)
                sub_prec = f"em {docs_com_prec} medidos ({total_textos} textos)"
            else:
                precisao = float(stats.get("precisao_media", 0.0) or 0.0)
                prec_pct = precisao if precisao > 1.0 else (precisao * 100.0)
                sub_prec = f"{total_textos} textos extraídos"

            # Linha 1: 4 Cards KPI
            kpi_row = ctk.CTkFrame(self.frame_stats, fg_color="transparent")
            kpi_row.pack(fill="x", pady=(0, 10))
            for col in range(4):
                kpi_row.grid_columnconfigure(col, weight=1)

            kpis = [
                ("Documentos", str(total_docs), f"{tamanho_mb:.2f} MB em disco", PALETA["accent"]),
                ("Precisão OCR", f"{prec_pct:.1f}%", sub_prec, PALETA["sucesso"] if prec_pct >= 80.0 else PALETA["atencao"]),
                ("Base Vetorial (RAG)", str(total_chunks), "chunks indexados", PALETA["accent_violet"]),
                ("Execuções (OCR/LLM)", str(total_execs), f"{len(resumo_prov)} provedor(es)", PALETA["texto_destaque"]),
            ]

            for idx, (titulo_kpi, valor_kpi, sub_kpi, cor_kpi) in enumerate(kpis):
                card = ctk.CTkFrame(
                    kpi_row,
                    fg_color=PALETA["fundo_claro"],
                    corner_radius=6,
                    border_width=1,
                    border_color=PALETA["borda_aero"],
                )
                card.grid(row=0, column=idx, sticky="nsew", padx=5)
                ctk.CTkLabel(card, text=titulo_kpi, font=("Segoe UI", 11, "bold"), text_color=PALETA["texto_secundario"]).pack(anchor="w", padx=14, pady=(10, 2))
                ctk.CTkLabel(card, text=valor_kpi, font=("Segoe UI", 26, "bold"), text_color=cor_kpi).pack(anchor="w", padx=14)
                ctk.CTkLabel(card, text=sub_kpi, font=("Segoe UI", 10), text_color=PALETA["texto_terciario"]).pack(anchor="w", padx=14, pady=(2, 10))

            # Linha 2: 2 painéis (Tipos de Documentos | Métricas por Provedor)
            bottom = ctk.CTkFrame(self.frame_stats, fg_color="transparent")
            bottom.pack(fill="both", expand=True)
            bottom.grid_rowconfigure(0, weight=1)
            bottom.grid_columnconfigure(0, weight=1)
            bottom.grid_columnconfigure(1, weight=2)

            # Painel Esquerdo: Distribuição por tipo
            painel_tipos = ctk.CTkFrame(
                bottom,
                fg_color=PALETA["console_bg"],
                corner_radius=6,
                border_width=1,
                border_color=PALETA["borda_aero"],
            )
            painel_tipos.grid(row=0, column=0, sticky="nsew", padx=(4, 6))
            ctk.CTkLabel(painel_tipos, text="Documentos por Tipo", font=("Segoe UI", 12, "bold"), text_color=PALETA["texto_principal"]).pack(anchor="w", padx=12, pady=(10, 6))

            por_tipo = stats.get("por_tipo", {})
            if por_tipo:
                linhas_tipo = "\n".join(f"  {str(t):<28} {c:>4}" for t, c in sorted(por_tipo.items(), key=lambda x: -x[1])[:16])
            else:
                linhas_tipo = "  Nenhum documento classificado."
            txt_tipos = ctk.CTkTextbox(
                painel_tipos,
                font=("Consolas", 11),
                fg_color=PALETA["console_bg"],
                text_color=PALETA["texto_principal"],
                border_width=0,
            )
            txt_tipos.pack(fill="both", expand=True, padx=8, pady=(0, 8))
            txt_tipos.insert("1.0", linhas_tipo)
            txt_tipos.configure(state="disabled")

            # Painel Direito: Métricas por Provedor / Motor
            painel_prov = ctk.CTkFrame(
                bottom,
                fg_color=PALETA["console_bg"],
                corner_radius=6,
                border_width=1,
                border_color=PALETA["borda_aero"],
            )
            painel_prov.grid(row=0, column=1, sticky="nsew", padx=(6, 4))
            ctk.CTkLabel(painel_prov, text="Desempenho por Provedor / Motor", font=("Segoe UI", 12, "bold"), text_color=PALETA["texto_principal"]).pack(anchor="w", padx=12, pady=(10, 6))

            if resumo_prov:
                cab = f"{'Provedor':<18} {'Exec':>6} {'Falha':>6} {'Med(ms)':>10} {'Tokens':>9}\n" + ("-" * 54)
                linhas_p = [cab]
                for prov, info in resumo_prov.items():
                    linhas_p.append(
                        f"{prov[:18]:<18} {info.get('total_execucoes', 0):>6} "
                        f"{info.get('falhas', 0):>6} {info.get('latencia_mediana_ms', 0.0):>10.1f} "
                        f"{info.get('tokens_total', 0):>9}"
                    )
                texto_prov = "\n".join(linhas_p)
            else:
                texto_prov = "Nenhuma execução registrada ainda.\nProcesse um documento ou use o Chat IA para popular as métricas."

            txt_prov = ctk.CTkTextbox(
                painel_prov,
                font=("Consolas", 11),
                fg_color=PALETA["console_bg"],
                text_color=PALETA["texto_principal"],
                border_width=0,
            )
            txt_prov.pack(fill="both", expand=True, padx=8, pady=(0, 8))
            txt_prov.insert("1.0", texto_prov)
            txt_prov.configure(state="disabled")

        except Exception as e:
            label_erro = ctk.CTkLabel(
                self.frame_stats,
                text=f"Erro ao carregar: {str(e)[:80]}",
                text_color=PALETA["erro"],
                font=("Segoe UI", 9)
            )
            label_erro.pack(pady=10)
    
    def refresh(self) -> None:
        """Atualiza painel de estatísticas."""
        self.atualizar_stats()

    def _reclassificar_base(self) -> None:
        """Reclassifica todos os documentos do banco usando a taxonomia multiclasse expandida."""
        try:
            import os
            from tkinter import messagebox
            from .history import GerenciadorDocumentos
            db_path = getattr(self.db, "db_path", None)
            from .config import obter_raiz_projeto
            raiz = obter_raiz_projeto()
            res_dir = os.path.join(raiz, "resultados", "textos_extraidos")
            gerenciador = GerenciadorDocumentos(resultados_dir=res_dir, db_path=db_path)
            res = gerenciador.reclassificar_todos(usar_ia_local=False)
            self.atualizar_stats()
            messagebox.showinfo(
                "Reclassificação Concluída",
                f"Total analisado: {res['total']} documento(s)\n"
                f"Classes atualizadas: {res['alterados']} documento(s)",
            )
        except Exception as e:
            from tkinter import messagebox
            messagebox.showerror("Erro", f"Falha ao reclassificar base: {e}")

    def _auditar_duplicidades(self) -> None:
        """Varre o acervo em busca de documentos duplicados ou múltiplos cadastros do mesmo CPF/CNS."""
        try:
            from .duplicidade import auditar_duplicidades_acervo
            db_path = getattr(self.db, "db_path", None)
            res = auditar_duplicidades_acervo(db_path=db_path)

            exatas = res.get("duplicatas_exatas", [])
            vinculos = res.get("vinculos_titular", [])
            linhas = [
                "=" * 68,
                "AUDITORIA DE DUPLICIDADE E VÍNCULO DE TITULAR NO ACERVO",
                "=" * 68,
                f"Documentos com texto analisados : {res.get('total_analisado', 0)}",
                f"Duplicatas exatas detectadas    : {len(exatas)}",
                f"Vínculos de mesmo CPF/Cartão SUS: {len(vinculos)}",
                "",
            ]

            if exatas:
                linhas.append("--- DUPLICATAS EXATAS / MESMO DOCUMENTO ---")
                for idx, item in enumerate(exatas, start=1):
                    linhas.append(f"{idx}. {item['doc_a']}")
                    linhas.append(f"   <-> {item['doc_b']}  [{item['motivo']}]")
                linhas.append("")
            else:
                linhas.append("Nenhuma duplicata exata encontrada.")
                linhas.append("")

            if vinculos:
                linhas.append("--- DOCUMENTOS VINCULADOS AO MESMO TITULAR (CPF / CNS) ---")
                for idx, item in enumerate(vinculos, start=1):
                    linhas.append(f"{idx}. {item['doc_a']}")
                    linhas.append(f"   <-> {item['doc_b']}  [{item['motivo']}]")

            win = ctk.CTkToplevel(self)
            win.title("Auditoria de Duplicidade Documental")
            win.geometry("680x480")
            win.configure(fg_color=PALETA["fundo_escuro"])
            try:
                win.transient(self.winfo_toplevel())
                win.grab_set()
            except Exception:
                pass

            box = ctk.CTkTextbox(
                win,
                font=("Consolas", 10),
                fg_color=PALETA["console_bg"],
                text_color=PALETA["texto_principal"],
                border_width=1,
                border_color=PALETA["borda_aero"],
                corner_radius=6,
            )
            box.pack(fill="both", expand=True, padx=14, pady=(14, 10))
            box.insert("1.0", "\n".join(linhas))
            box.configure(state="disabled")

            ctk.CTkButton(
                win,
                text="Fechar",
                font=("Segoe UI", 10, "bold"),
                fg_color=PALETA["botao_secundario"],
                hover_color=PALETA["borda_aero"],
                text_color=PALETA["texto_principal"],
                border_width=1,
                border_color=PALETA["borda_aero"],
                corner_radius=5,
                command=win.destroy,
                width=100,
                height=30,
            ).pack(pady=(0, 12))
        except Exception as e:
            from tkinter import messagebox
            messagebox.showerror("Erro", f"Falha na auditoria de duplicidades: {e}")

    def _limpar_banco_dados(self) -> None:
        """Zera documentos, chunks, métricas e índice RAG após dupla confirmação."""
        from tkinter import messagebox
        if not self.db:
            return
        resp1 = messagebox.askyesno(
            "Limpar Banco de Dados",
            "Tem certeza que deseja APAGAR todos os documentos, textos extraídos, "
            "chunks do RAG, histórico de chat e métricas do banco SQLite?\n\n"
            "(Os arquivos originais da pasta 'imagens' NÃO serão apagados.)",
        )
        if not resp1:
            return
        resp2 = messagebox.askyesno(
            "Confirmação Final",
            "Esta ação limpa completamente o banco '.ocr_documentos.db' e não pode ser desfeita.\n"
            "Deseja prosseguir?",
        )
        if not resp2:
            return
        try:
            removidos = self.db.limpar_banco_dados(
                limpar_metricas=True,
                limpar_chat=True,
                limpar_indice_rag=True,
            )
            self.atualizar_stats()
            total_docs = removidos.get("documentos", 0)
            total_chunks = removidos.get("chunks", 0)
            messagebox.showinfo(
                "Banco Limpo",
                f"Banco de dados zerado com sucesso!\n"
                f"- Documentos removidos: {total_docs}\n"
                f"- Chunks RAG removidos: {total_chunks}\n"
                f"- Índice vetorial reiniciado.",
            )
        except Exception as e:
            messagebox.showerror("Erro", f"Falha ao limpar banco de dados: {e}")
