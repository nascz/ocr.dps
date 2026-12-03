"""
Dashboard para exibir estatísticas do OCR na GUI.

Classes:
  StatsPanel: Painel de estatísticas em CustomTkinter
"""

import tkinter as tk
import customtkinter as ctk
from typing import Any, Dict, List, Optional, Tuple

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
            command=lambda: self.refresh(force=True),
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
        
        self._dirty = True
        self.atualizar_stats()

    def marcar_sujo(self) -> None:
        self._dirty = True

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
    
    def _coletar_dados_dashboard(self) -> Dict[str, Any]:
        """Coleta estatísticas do banco, KIE, FAISS e métricas em conexão segura."""
        import os
        import sqlite3

        stats = self.db.obter_estatisticas()
        dados: Dict[str, Any] = {
            "total_docs": int(stats.get("total_documentos", 0) or 0),
            "tamanho_mb": float(stats.get("tamanho_total_mb", 0.0) or 0.0),
            "precisao_media": float(stats.get("precisao_media", 0.0) or 0.0),
            "por_tipo": dict(stats.get("por_tipo", {}) or {}),
            "total_textos": 0,
            "total_chunks": 0,
            "docs_com_prec": 0,
            "prec_media_positiva": 0.0,
            "faixas_ocr": {"alta": 0, "media": 0, "baixa": 0},
            "kie_docs": 0,
            "kie_validos": 0,
            "kie_revisao": 0,
            "kie_score_medio": 0.0,
            "resumo_prov": {},
            "etapas": [],
            "faiss_disponivel": False,
            "privado": False,
            "aprendizado": {
                "total_exemplos": 0,
                "total_termos": 0,
                "total_classes": 0,
                "total_rotulos": 0,
            },
        }

        try:
            from .aprendizado_incremental import obter_estatisticas_aprendizado
            db_ap = getattr(self.db, "db_path", None)
            stats_ap = obter_estatisticas_aprendizado(db_path=db_ap)
            if isinstance(stats_ap, dict):
                dados["aprendizado"].update(stats_ap)
        except Exception:
            pass

        try:
            import faiss  # noqa: F401
            dados["faiss_disponivel"] = True
        except Exception:
            dados["faiss_disponivel"] = False

        try:
            from .llm_router import modo_privado
            dados["privado"] = bool(modo_privado())
        except Exception:
            pass

        try:
            conn = sqlite3.connect(self.db.db_path, timeout=5.0)
            cur = conn.cursor()
            dados["total_textos"] = int(cur.execute("SELECT COUNT(*) FROM textos_extraidos").fetchone()[0] or 0)
            dados["total_chunks"] = int(
                cur.execute(
                    """
                    SELECT COUNT(*) FROM chunks c
                    JOIN textos_extraidos t ON t.id = c.texto_id
                    JOIN documentos d ON d.id = t.documento_id
                    WHERE c.embedding IS NOT NULL
                    """
                ).fetchone()[0] or 0
            )
            row_p = cur.execute("SELECT COUNT(*), AVG(precisao) FROM documentos WHERE precisao > 0").fetchone()
            if row_p and row_p[0]:
                dados["docs_com_prec"] = int(row_p[0])
                dados["prec_media_positiva"] = float(row_p[1] or 0.0)

            faixa_row = cur.execute(
                """
                SELECT
                    SUM(CASE WHEN COALESCE(confianca_ocr, precisao, 0) >= 80 THEN 1 ELSE 0 END),
                    SUM(CASE WHEN COALESCE(confianca_ocr, precisao, 0) >= 60 AND COALESCE(confianca_ocr, precisao, 0) < 80 THEN 1 ELSE 0 END),
                    SUM(CASE WHEN COALESCE(confianca_ocr, precisao, 0) > 0 AND COALESCE(confianca_ocr, precisao, 0) < 60 THEN 1 ELSE 0 END)
                FROM documentos
                """
            ).fetchone()
            if faixa_row:
                dados["faixas_ocr"] = {
                    "alta": int(faixa_row[0] or 0),
                    "media": int(faixa_row[1] or 0),
                    "baixa": int(faixa_row[2] or 0),
                }

            # KIE (último registro por doc_id)
            tbls = {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            if "extracoes_kie" in tbls:
                row_k = cur.execute(
                    """
                    SELECT COUNT(*),
                           SUM(CASE WHEN k.precisa_revisao = 0 THEN 1 ELSE 0 END),
                           SUM(CASE WHEN k.precisa_revisao = 1 THEN 1 ELSE 0 END),
                           AVG(k.score)
                    FROM extracoes_kie k
                    INNER JOIN (
                        SELECT doc_id, MAX(id) AS max_id
                        FROM extracoes_kie
                        WHERE doc_id IS NOT NULL
                        GROUP BY doc_id
                    ) ult ON ult.max_id = k.id
                    """
                ).fetchone()
                if row_k and row_k[0]:
                    dados["kie_docs"] = int(row_k[0] or 0)
                    dados["kie_validos"] = int(row_k[1] or 0)
                    dados["kie_revisao"] = int(row_k[2] or 0)
                    dados["kie_score_medio"] = float(row_k[3] or 0.0)

            if "execucoes" in tbls:
                rows_et = cur.execute(
                    """
                    SELECT etapa, COUNT(*), AVG(latencia_ms), SUM(CASE WHEN status='ok' THEN 1 ELSE 0 END)
                    FROM execucoes
                    GROUP BY etapa
                    ORDER BY AVG(latencia_ms) DESC
                    LIMIT 8
                    """
                ).fetchall()
                dados["etapas"] = [
                    (str(r[0] or "-"), int(r[1] or 0), float(r[2] or 0.0), int(r[3] or 0))
                    for r in rows_et
                ]
            conn.close()
        except Exception:
            pass

        try:
            from .metricas import resumo_por_provedor
            db_m = getattr(self.db, "db_path", None)
            if db_m and os.path.exists(db_m):
                dados["resumo_prov"] = resumo_por_provedor(db_path=db_m) or {}
            else:
                dados["resumo_prov"] = resumo_por_provedor() or {}
        except Exception:
            pass

        return dados

    def _criar_grafico_barras(
        self,
        parent,
        titulo: str,
        itens: List[Tuple[str, float, str, str]],
        vazio_msg: str,
        altura_min: int = 210,
    ) -> ctk.CTkFrame:
        """Cria painel escuro com gráfico de barras horizontais responsivo em Canvas."""
        painel = ctk.CTkFrame(
            parent,
            fg_color=PALETA["console_bg"],
            corner_radius=6,
            border_width=1,
            border_color=PALETA["borda_aero"],
        )
        ctk.CTkLabel(
            painel,
            text=titulo,
            font=("Segoe UI", 11, "bold"),
            text_color=PALETA["texto_principal"],
        ).pack(anchor="w", padx=12, pady=(10, 4))

        if not itens:
            ctk.CTkLabel(
                painel,
                text=vazio_msg,
                font=("Segoe UI", 10),
                text_color=PALETA["texto_terciario"],
                justify="left",
            ).pack(anchor="w", padx=12, pady=(8, 16))
            return painel

        altura = max(altura_min, 16 + len(itens) * 28)
        canvas = tk.Canvas(
            painel,
            bg=PALETA["console_bg"],
            highlightthickness=0,
            bd=0,
            height=altura,
        )
        canvas.pack(fill="both", expand=True, padx=10, pady=(2, 10))

        max_val = max((v for _, v, _, _ in itens), default=1.0) or 1.0

        def _redesenhar(_event=None):
            w = max(canvas.winfo_width(), 320)
            canvas.delete("all")
            rotulo_w = min(168, int(w * 0.36))
            valor_w = min(132, int(w * 0.30))
            bar_x0 = rotulo_w + 8
            bar_max_w = max(48, w - bar_x0 - valor_w - 10)
            y = 10
            for label_txt, val, detalhe_txt, cor in itens:
                cy = y + 9
                canvas.create_text(
                    4, cy, anchor="w",
                    text=label_txt[:22],
                    fill=PALETA["texto_principal"],
                    font=("Segoe UI", 9),
                )
                # Trilho escuro da barra
                canvas.create_rectangle(
                    bar_x0, y + 3, bar_x0 + bar_max_w, y + 15,
                    fill=PALETA["fundo_claro"], outline=PALETA["borda_aero"], width=1,
                )
                larg = int(bar_max_w * min(max(val / max_val, 0.0), 1.0))
                if val > 0 and larg < 4:
                    larg = 4
                if larg > 0:
                    canvas.create_rectangle(
                        bar_x0, y + 3, bar_x0 + larg, y + 15,
                        fill=cor, outline="",
                    )
                canvas.create_text(
                    bar_x0 + bar_max_w + 8, cy, anchor="w",
                    text=detalhe_txt,
                    fill=PALETA["texto_secundario"],
                    font=("Consolas", 9),
                )
                y += 27

        canvas.bind("<Configure>", _redesenhar)
        canvas.after(20, _redesenhar)
        return painel

    def atualizar_stats(self) -> None:
        """Renderiza dashboard visual com KPIs, gráficos de barras e telemetria OCR/KIE/RAG."""
        for widget in self.frame_stats.winfo_children():
            widget.destroy()

        if not self.db:
            ctk.CTkLabel(
                self.frame_stats,
                text="Banco de dados não inicializado",
                text_color=PALETA["erro"],
            ).pack(pady=10)
            return

        try:
            d = self._coletar_dados_dashboard()
            scroll = ctk.CTkScrollableFrame(
                self.frame_stats,
                fg_color="transparent",
                scrollbar_button_color=PALETA["borda_aero"],
                scrollbar_button_hover_color=PALETA["botao_primario"],
            )
            scroll.pack(fill="both", expand=True)

            total_docs = d["total_docs"]
            tamanho_mb = d["tamanho_mb"]
            if d["docs_com_prec"] > 0:
                p_med = d["prec_media_positiva"]
                prec_pct = p_med if p_med > 1.0 else (p_med * 100.0)
                sub_prec = f"em {d['docs_com_prec']} docs | KIE: {d['kie_docs']} fichas"
            else:
                p_med = d["precisao_media"]
                prec_pct = p_med if p_med > 1.0 else (p_med * 100.0)
                sub_prec = f"{d['total_textos']} textos | KIE: {d['kie_docs']} fichas"

            resumo_prov = d["resumo_prov"]
            total_execs = sum(v.get("total_execucoes", 0) for v in resumo_prov.values())
            total_tokens = sum(v.get("tokens_total", 0) for v in resumo_prov.values())
            backend_rag = "FAISS 768d" if d["faiss_disponivel"] else "NumPy 768d"
            modo_txt = "Modo Privado (LGPD)" if d["privado"] else "Local-First + Fallback"
            ap_info = d.get("aprendizado", {}) or {}
            ap_ex = int(ap_info.get("total_exemplos", 0) or 0)
            ap_term = int(ap_info.get("total_termos", 0) or 0)
            ap_cls = int(ap_info.get("total_classes", 0) or 0)
            ap_rot = int(ap_info.get("total_rotulos", 0) or 0)

            # Linha 1: 4 Cards KPI com faixa superior colorida
            kpi_row = ctk.CTkFrame(scroll, fg_color="transparent")
            kpi_row.pack(fill="x", pady=(0, 8))
            for col in range(4):
                kpi_row.grid_columnconfigure(col, weight=1, uniform="kpi")

            kpis = [
                ("ACERVO DOCUMENTAL", str(total_docs), f"{tamanho_mb:.2f} MB | {len(d['por_tipo'])} classes", PALETA["accent"]),
                ("PRECISÃO OCR & KIE", f"{prec_pct:.1f}%", sub_prec, PALETA["sucesso"] if prec_pct >= 75.0 else PALETA["atencao"]),
                ("BASE VETORIAL (RAG)", str(d["total_chunks"]), f"{backend_rag} | {d['total_textos']} textos", PALETA["accent_violet"]),
                ("TELEMETRIA & IA", str(total_execs), f"{total_tokens} tokens | {modo_txt}", PALETA["texto_destaque"]),
            ]

            for idx, (titulo_kpi, valor_kpi, sub_kpi, cor_kpi) in enumerate(kpis):
                card = ctk.CTkFrame(
                    kpi_row,
                    fg_color=PALETA["fundo_claro"],
                    corner_radius=6,
                    border_width=1,
                    border_color=PALETA["borda_aero"],
                )
                card.grid(row=0, column=idx, sticky="nsew", padx=4)
                ctk.CTkFrame(card, height=3, fg_color=cor_kpi, corner_radius=2).pack(fill="x", padx=1, pady=(1, 0))
                ctk.CTkLabel(card, text=titulo_kpi, font=("Segoe UI", 10, "bold"), text_color=PALETA["texto_secundario"]).pack(anchor="w", padx=12, pady=(8, 2))
                ctk.CTkLabel(card, text=valor_kpi, font=("Segoe UI", 24, "bold"), text_color=cor_kpi).pack(anchor="w", padx=12)
                ctk.CTkLabel(card, text=sub_kpi, font=("Segoe UI", 9), text_color=PALETA["texto_terciario"]).pack(anchor="w", padx=12, pady=(2, 10))

            # Faixa de Aprendizado Incremental (Local-First / LGPD)
            aprend_bar = ctk.CTkFrame(
                scroll,
                fg_color=PALETA["console_bg"],
                corner_radius=6,
                border_width=1,
                border_color=PALETA["borda_aero"],
            )
            aprend_bar.pack(fill="x", padx=4, pady=(0, 10))
            ctk.CTkLabel(
                aprend_bar,
                text=(
                    f"Aprendizado Incremental (LGPD): {ap_ex} exemplo(s) anonimizado(s) | "
                    f"{ap_term} termo(s) aprendido(s) | {ap_cls} classe(s) | {ap_rot} rótulo(s) KIE"
                ),
                font=("Consolas", 10, "bold"),
                text_color=PALETA["accent"],
            ).pack(anchor="w", padx=12, pady=7)

            # Linha 2: Gráficos principais (Distribuição por Classe | Latência & Saúde por Provedor)
            row2 = ctk.CTkFrame(scroll, fg_color="transparent")
            row2.pack(fill="x", pady=(0, 10))
            row2.grid_columnconfigure(0, weight=1, uniform="g2")
            row2.grid_columnconfigure(1, weight=1, uniform="g2")

            cores_classes = [PALETA["accent"], PALETA["accent_violet"], PALETA["sucesso"], PALETA["texto_destaque"], PALETA["atencao"]]
            itens_tipos: List[Tuple[str, float, str, str]] = []
            tot_t = max(sum(d["por_tipo"].values()), 1)
            for idx, (nome_t, qtd_t) in enumerate(sorted(d["por_tipo"].items(), key=lambda x: -x[1])[:9]):
                pct = (qtd_t / tot_t) * 100.0
                itens_tipos.append((str(nome_t), float(qtd_t), f"{qtd_t:>3} ({pct:4.1f}%)", cores_classes[idx % len(cores_classes)]))

            g_tipos = self._criar_grafico_barras(
                row2,
                "Distribuição por Classe Documental",
                itens_tipos,
                "Nenhum documento classificado ainda.",
            )
            g_tipos.grid(row=0, column=0, sticky="nsew", padx=(4, 5))

            itens_prov: List[Tuple[str, float, str, str]] = []
            for prov, info in sorted(resumo_prov.items(), key=lambda x: -x[1].get("total_execucoes", 0))[:9]:
                lat_med = float(info.get("latencia_mediana_ms", 0.0) or 0.0)
                ex = int(info.get("total_execucoes", 0) or 0)
                fl = int(info.get("falhas", 0) or 0)
                cor = PALETA["erro"] if fl > ex * 0.3 else (PALETA["atencao"] if fl > 0 else PALETA["sucesso"])
                detalhe = f"{lat_med:>6.0f}ms | {ex}x" + (f" ({fl}!)" if fl else "")
                itens_prov.append((str(prov), lat_med if lat_med > 0 else 1.0, detalhe, cor))

            g_prov = self._criar_grafico_barras(
                row2,
                "Latência Mediana & Saúde por Provedor / Motor",
                itens_prov,
                "Nenhuma execução registrada ainda.\nProcesse imagens ou use o Chat IA.",
            )
            g_prov.grid(row=0, column=1, sticky="nsew", padx=(5, 4))

            # Linha 3: Saúde Óptica / KIE & Latência por Etapa do Pipeline
            row3 = ctk.CTkFrame(scroll, fg_color="transparent")
            row3.pack(fill="x", pady=(0, 6))
            row3.grid_columnconfigure(0, weight=1, uniform="g3")
            row3.grid_columnconfigure(1, weight=1, uniform="g3")

            faixas = d["faixas_ocr"]
            itens_saude: List[Tuple[str, float, str, str]] = []
            if any(faixas.values()) or d["kie_docs"] > 0:
                itens_saude.extend([
                    ("OCR Alta (>=80%)", float(faixas["alta"]), f"{faixas['alta']} doc(s)", PALETA["sucesso"]),
                    ("OCR Média (60-79%)", float(faixas["media"]), f"{faixas['media']} doc(s)", PALETA["atencao"]),
                    ("OCR Baixa (<60%)", float(faixas["baixa"]), f"{faixas['baixa']} doc(s)", PALETA["erro"]),
                    ("KIE Validado", float(d["kie_validos"]), f"{d['kie_validos']}/{d['kie_docs']} fichas", PALETA["accent"]),
                    ("KIE Revisão Pendente", float(d["kie_revisao"]), f"score médio {d['kie_score_medio']:.2f}", PALETA["accent_violet"]),
                ])

            g_saude = self._criar_grafico_barras(
                row3,
                "Qualidade Óptica & Auditoria KIE",
                itens_saude,
                "Processe documentos para exibir faixas de qualidade OCR/KIE.",
                altura_min=165,
            )
            g_saude.grid(row=0, column=0, sticky="nsew", padx=(4, 5))

            itens_etapas: List[Tuple[str, float, str, str]] = []
            for etapa, cnt, lat_avg, ok_cnt in d["etapas"][:7]:
                cor_e = PALETA["accent"] if ok_cnt == cnt else PALETA["atencao"]
                itens_etapas.append((etapa, lat_avg if lat_avg > 0 else 1.0, f"{lat_avg:>6.0f}ms | {cnt}x", cor_e))

            g_etapas = self._criar_grafico_barras(
                row3,
                "Latência Média por Etapa do Pipeline",
                itens_etapas,
                "Aguardando execuções registradas na tabela 'execucoes'.",
                altura_min=165,
            )
            g_etapas.grid(row=0, column=1, sticky="nsew", padx=(5, 4))

            self._dirty = False

        except Exception as e:
            ctk.CTkLabel(
                self.frame_stats,
                text=f"Erro ao carregar: {str(e)[:80]}",
                text_color=PALETA["erro"],
                font=("Segoe UI", 9),
            ).pack(pady=10)
    
    def refresh(self, force: bool = False) -> None:
        """Atualiza painel de estatísticas somente se houver alteração ou força explícita."""
        if not force and not getattr(self, "_dirty", True):
            return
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
            self._dirty = True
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
            self._dirty = True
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
