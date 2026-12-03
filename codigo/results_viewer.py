"""
Visualizador de Resultados com Ficha Estruturada KIE, Auditoria Óptica Automática
e Detecção de Duplicidade integrada ao acervo SQLite. Sem emojis.
"""
import json
import os
import sqlite3
import subprocess
import sys
import threading
import tkinter as tk
from tkinter import messagebox
from typing import Any, Dict, List, Optional

import customtkinter as ctk

try:
    from codigo.theme import DarkScrolledText, PALETA
except Exception:
    from theme import DarkScrolledText, PALETA


class ResultsViewer(ctk.CTkFrame):
    def __init__(self, parent, resultados_dir, **kwargs):
        kwargs.setdefault("fg_color", PALETA["fundo_claro"])
        kwargs.setdefault("corner_radius", 6)
        super().__init__(parent, **kwargs)
        self.resultados_dir = resultados_dir
        self._itens_catalogo: List[Dict[str, Any]] = []
        self._itens_visiveis: List[Dict[str, Any]] = []
        self._item_atual: Optional[Dict[str, Any]] = None
        self._ultima_ficha_dict: Optional[Dict[str, Any]] = None

        # Barra superior
        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", pady=(0, 8))

        ctk.CTkLabel(
            top,
            text="RESULTADOS, FICHA KIE & AUDITORIA",
            font=("Segoe UI", 12, "bold"),
            text_color=PALETA["accent"],
        ).pack(side="left")

        ctk.CTkButton(
            top,
            text="Atualizar",
            font=("Segoe UI", 10, "bold"),
            command=lambda: self.refresh(force=True),
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_principal"],
            border_width=1,
            border_color=PALETA["borda_aero"],
            corner_radius=5,
            width=90,
            height=28,
        ).pack(side="right")

        # Corpo em 3 colunas proporcionais: Lista (26%) | Texto Bruto (38%) | Ficha KIE & Auditoria (36%)
        body = ctk.CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True)
        body.grid_rowconfigure(0, weight=1)
        body.grid_columnconfigure(0, weight=26)
        body.grid_columnconfigure(1, weight=38)
        body.grid_columnconfigure(2, weight=36)

        # --- COLUNA 0: LISTA FILTRÁVEL (SQLite + Pasta .txt) ---
        left = ctk.CTkFrame(
            body,
            fg_color=PALETA["card_bg"],
            corner_radius=6,
            border_width=1,
            border_color=PALETA["borda_aero"],
        )
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 5), pady=2)

        self.filtro_var = ctk.StringVar(value="")
        entry_busca = ctk.CTkEntry(
            left,
            textvariable=self.filtro_var,
            placeholder_text="Buscar documento...",
            font=("Segoe UI", 10),
            fg_color=PALETA["console_bg"],
            text_color=PALETA["texto_principal"],
            border_width=1,
            border_color=PALETA["borda_aero"],
            corner_radius=5,
            height=28,
        )
        entry_busca.pack(fill="x", padx=6, pady=(6, 4))
        entry_busca.bind("<KeyRelease>", lambda e: self._aplicar_filtro())

        tk_container = ctk.CTkFrame(left, fg_color=PALETA["console_bg"], corner_radius=5, border_width=1, border_color=PALETA["borda_aero"])
        tk_container.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        tk_container.grid_rowconfigure(0, weight=1)
        tk_container.grid_columnconfigure(0, weight=1)

        self.scrollbar = ctk.CTkScrollbar(
            tk_container,
            orientation="vertical",
            fg_color="transparent",
            button_color=PALETA["borda_aero"],
            button_hover_color=PALETA["botao_primario"],
            width=12,
        )
        self.listbox = tk.Listbox(
            tk_container,
            selectmode="extended",
            yscrollcommand=self.scrollbar.set,
            bg=PALETA["console_bg"],
            fg=PALETA["texto_principal"],
            selectbackground=PALETA["botao_primario"],
            selectforeground=PALETA["texto_branco"],
            activestyle="none",
            highlightthickness=0,
            bd=0,
            exportselection=False,
            font=("Consolas", 9),
        )
        self.scrollbar.configure(command=self.listbox.yview)
        self.listbox.grid(row=0, column=0, sticky="nsew", padx=(4, 0), pady=4)
        self.scrollbar.grid(row=0, column=1, sticky="ns", padx=(2, 2), pady=4)
        self.listbox.bind("<<ListboxSelect>>", lambda e: self.on_select())

        # --- COLUNA 1: TEXTO EXTRAÍDO BRUTO ---
        mid = ctk.CTkFrame(
            body,
            fg_color=PALETA["card_bg"],
            corner_radius=6,
            border_width=1,
            border_color=PALETA["borda_aero"],
        )
        mid.grid(row=0, column=1, sticky="nsew", padx=5, pady=2)

        ctk.CTkLabel(
            mid,
            text="Texto Extraído (OCR / PDF)",
            font=("Segoe UI", 10, "bold"),
            text_color=PALETA["texto_secundario"],
        ).pack(anchor="w", padx=8, pady=(6, 2))

        self.preview = DarkScrolledText(
            mid,
            font=("Consolas", 10),
            bg=PALETA["console_bg"],
            fg=PALETA["texto_principal"],
            insertbackground=PALETA["accent"],
            highlightthickness=1,
            highlightbackground=PALETA["borda_aero"],
            highlightcolor=PALETA["borda_ativa"],
            padx=8,
            pady=8,
            wrap="word",
            height=14,
        )
        self.preview.pack(fill="both", expand=True, padx=6, pady=(2, 4))

        btns_mid = ctk.CTkFrame(mid, fg_color="transparent")
        btns_mid.pack(fill="x", padx=6, pady=(2, 6))

        ctk.CTkButton(
            btns_mid,
            text="Abrir Pasta",
            command=self.open_folder,
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_principal"],
            border_width=1,
            border_color=PALETA["borda_aero"],
            corner_radius=5,
            height=28,
        ).pack(side="left", padx=(0, 4))

        ctk.CTkButton(
            btns_mid,
            text="Remover .txt",
            command=self.remove_selected,
            fg_color=PALETA["botao_danger"],
            hover_color=PALETA["botao_danger_hover"],
            text_color=PALETA["texto_principal"],
            corner_radius=5,
            height=28,
        ).pack(side="right", padx=(4, 0))

        # --- COLUNA 2: FICHA ESTRUTURADA KIE & AUDITORIA ---
        right = ctk.CTkFrame(
            body,
            fg_color=PALETA["card_bg"],
            corner_radius=6,
            border_width=1,
            border_color=PALETA["borda_aero"],
        )
        right.grid(row=0, column=2, sticky="nsew", padx=(5, 0), pady=2)

        ctk.CTkLabel(
            right,
            text="Ficha Estruturada & Auditoria (KIE)",
            font=("Segoe UI", 10, "bold"),
            text_color=PALETA["accent_violet"],
        ).pack(anchor="w", padx=8, pady=(6, 2))

        self.ficha_box = DarkScrolledText(
            right,
            font=("Consolas", 9),
            bg=PALETA["console_bg"],
            fg=PALETA["texto_principal"],
            insertbackground=PALETA["accent"],
            highlightthickness=1,
            highlightbackground=PALETA["borda_aero"],
            padx=8,
            pady=8,
            wrap="word",
            height=14,
        )
        self.ficha_box.pack(fill="both", expand=True, padx=6, pady=(2, 4))

        self.ficha_box.tag_config("secao", foreground=PALETA["accent"], font=("Consolas", 9, "bold"))
        self.ficha_box.tag_config("ok", foreground=PALETA["sucesso"], font=("Consolas", 9, "bold"))
        self.ficha_box.tag_config("alerta", foreground=PALETA["atencao"], font=("Consolas", 9, "bold"))
        self.ficha_box.tag_config("erro", foreground=PALETA["erro"], font=("Consolas", 9, "bold"))
        self.ficha_box.tag_config("rotulo", foreground=PALETA["texto_secundario"])
        self.ficha_box.tag_config("valor", foreground=PALETA["texto_principal"])

        btns_right = ctk.CTkFrame(right, fg_color="transparent")
        btns_right.pack(fill="x", padx=6, pady=(2, 6))

        self.btn_kie_ia = ctk.CTkButton(
            btns_right,
            text="Refinar com IA",
            command=self._refinar_ficha_ia,
            fg_color=PALETA["botao_primario"],
            hover_color=PALETA["botao_hover"],
            text_color=PALETA["texto_branco"],
            corner_radius=5,
            height=28,
        )
        self.btn_kie_ia.pack(side="left", padx=(0, 4), fill="x", expand=True)

        ctk.CTkButton(
            btns_right,
            text="Exportar JSON",
            command=self._exportar_ficha_json,
            fg_color=PALETA["botao_secundario"],
            hover_color=PALETA["borda_aero"],
            text_color=PALETA["texto_principal"],
            border_width=1,
            border_color=PALETA["borda_aero"],
            corner_radius=5,
            height=28,
        ).pack(side="right", padx=(4, 0), fill="x", expand=True)

        self._dirty = True
        self.refresh(force=True)

    def marcar_sujo(self):
        self._dirty = True

    def _get_db_path(self) -> str:
        try:
            from .config import obter_raiz_projeto
            raiz = obter_raiz_projeto()
        except Exception:
            raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        return os.path.join(raiz, ".ocr_documentos.db")

    def _carregar_catalogo(self) -> List[Dict[str, Any]]:
        itens: List[Dict[str, Any]] = []
        nomes_vistos = set()

        # 1. Carregar apenas metadados no catalogo (texto completo sob demanda no clique)
        db_path = self._get_db_path()
        if os.path.exists(db_path):
            try:
                conn = sqlite3.connect(db_path, timeout=5.0)
                conn.row_factory = sqlite3.Row
                cur = conn.cursor()
                cur.execute(
                    """
                    SELECT d.id, d.nome_arquivo, d.tipo, COALESCE(d.confianca_ocr, d.precisao, 0.0) AS conf_ocr
                    FROM documentos d
                    JOIN textos_extraidos t ON d.id = t.documento_id
                    WHERE length(trim(t.texto)) > 0
                    ORDER BY d.id DESC
                    """
                )
                for r in cur.fetchall():
                    nome = r["nome_arquivo"] or f"doc_{r['id']}"
                    stem = os.path.splitext(nome)[0].lower()
                    nomes_vistos.add(stem)
                    caminho_txt = os.path.join(self.resultados_dir, f"{os.path.splitext(nome)[0]}_texto.txt")
                    itens.append({
                        "doc_id": int(r["id"]),
                        "label": f"[{r['id']}] {nome}",
                        "nome_arquivo": nome,
                        "tipo": r["tipo"] or "outros",
                        "conf_ocr": float(r["conf_ocr"] or 0.0),
                        "texto": None,
                        "caminho_txt": caminho_txt if os.path.exists(caminho_txt) else None,
                    })
                conn.close()
            except Exception:
                pass

        # 2. Carregar eventuais arquivos .txt avulsos na pasta resultados_dir
        try:
            if os.path.isdir(self.resultados_dir):
                for f in sorted(os.listdir(self.resultados_dir)):
                    if not f.lower().endswith(".txt"):
                        continue
                    stem_txt = os.path.splitext(f)[0].lower().removesuffix("_texto")
                    if stem_txt in nomes_vistos:
                        continue
                    caminho_f = os.path.join(self.resultados_dir, f)
                    itens.append({
                        "doc_id": None,
                        "label": f"[TXT] {f}",
                        "nome_arquivo": f,
                        "tipo": None,
                        "texto": None,
                        "caminho_txt": caminho_f,
                    })
        except Exception:
            pass

        return itens

    def _list_results(self):
        return [it["label"] for it in self._itens_visiveis]

    def refresh(self, force: bool = False):
        if not force and not getattr(self, "_dirty", True) and self._itens_catalogo:
            return
        self._itens_catalogo = self._carregar_catalogo()
        self._dirty = False
        self._aplicar_filtro()

    def _aplicar_filtro(self):
        termo = (self.filtro_var.get() or "").strip().lower()
        if not termo:
            self._itens_visiveis = list(self._itens_catalogo)
        else:
            self._itens_visiveis = [
                it for it in self._itens_catalogo
                if termo in it["label"].lower() or termo in (it.get("tipo") or "").lower()
            ]

        self.listbox.config(state=tk.NORMAL)
        self.listbox.delete(0, tk.END)
        if not self._itens_visiveis:
            self.listbox.insert(tk.END, "(Nenhum resultado encontrado)")
            self.listbox.config(state=tk.DISABLED)
            self.preview.delete("1.0", "end")
            self._limpar_ficha("Selecione um documento à esquerda para auditar campos e duplicidades.")
            return

        for it in self._itens_visiveis:
            self.listbox.insert(tk.END, it["label"])

        if self._item_atual is not None:
            rot_atual = self._item_atual.get("label")
            if not any(it.get("label") == rot_atual for it in self._itens_visiveis):
                self._item_atual = None
                self.preview.delete("1.0", "end")
                self._limpar_ficha("Selecione um documento à esquerda para auditar campos e duplicidades.")

    def _limpar_ficha(self, mensagem: str = ""):
        self.ficha_box.config(state=tk.NORMAL)
        self.ficha_box.delete("1.0", "end")
        if mensagem:
            self.ficha_box.insert("1.0", mensagem, "rotulo")
        self.ficha_box.config(state=tk.DISABLED)

    def _ler_texto_item(self, item: Dict[str, Any]) -> str:
        if item.get("texto"):
            return str(item["texto"])
        doc_id = item.get("doc_id")
        if doc_id is not None:
            try:
                db_path = self._get_db_path()
                if os.path.exists(db_path):
                    conn = sqlite3.connect(db_path, timeout=5.0)
                    row = conn.execute(
                        "SELECT texto FROM textos_extraidos WHERE documento_id = ?", (int(doc_id),)
                    ).fetchone()
                    conn.close()
                    if row and row[0]:
                        item["texto"] = str(row[0])
                        return item["texto"]
            except Exception:
                pass
        caminho = item.get("caminho_txt")
        if caminho and os.path.exists(caminho):
            for enc in ("utf-8", "latin-1"):
                try:
                    with open(caminho, "r", encoding=enc) as f:
                        item["texto"] = f.read()
                        return item["texto"]
                except Exception:
                    continue
        return ""

    def _computar_ficha_dados(self, item: Dict[str, Any], usar_llm: bool = False) -> Optional[Dict[str, Any]]:
        """Calcula KIE e duplicidade fora ou dentro da UI (seguro para executar em thread)."""
        texto = self._ler_texto_item(item)
        if not texto.strip():
            return None

        try:
            from .document_classifier import classificar_documento, obter_macro_categoria
            from .duplicidade import verificar_duplicidade
            from .kie import extrair_campos
        except ImportError:
            from document_classifier import classificar_documento, obter_macro_categoria
            from duplicidade import verificar_duplicidade
            from kie import extrair_campos

        tipo_doc = item.get("tipo")
        if not tipo_doc or tipo_doc in ("outros", "desconhecido"):
            tipo_doc, _ = classificar_documento(texto, nome_arquivo=item.get("nome_arquivo", ""), usar_ia_local=False)
        macro = obter_macro_categoria(tipo_doc)

        res_kie = extrair_campos(
            texto=texto,
            tipo=tipo_doc,
            doc_id=item.get("doc_id"),
            usar_llm=usar_llm,
        )
        res_dup = verificar_duplicidade(
            texto=texto,
            nome_arquivo_atual=item.get("nome_arquivo", ""),
            doc_id_atual=item.get("doc_id"),
        )
        return {
            "item": item,
            "tipo_doc": tipo_doc,
            "macro": macro,
            "conf_ocr": float(item.get("conf_ocr") or 0.0),
            "res_kie": res_kie,
            "res_dup": res_dup,
        }

    def _renderizar_ficha_dados(self, dados: Optional[Dict[str, Any]]) -> None:
        if not dados:
            self._limpar_ficha("Documento sem texto extraído.")
            return

        item = dados["item"]
        tipo_doc = dados["tipo_doc"]
        macro = dados["macro"]
        conf_ocr = dados["conf_ocr"]
        res_kie = dados["res_kie"]
        res_dup = dados["res_dup"]

        self._ultima_ficha_dict = {
            "arquivo": item.get("nome_arquivo"),
            "doc_id": item.get("doc_id"),
            "classe_detectada": tipo_doc,
            "macro_categoria": macro,
            "confianca_ocr": conf_ocr,
            "kie": res_kie.to_dict(),
            "duplicidade": res_dup,
        }

        self.ficha_box.config(state=tk.NORMAL)
        self.ficha_box.delete("1.0", "end")

        # 1. Cabeçalho de Status
        self.ficha_box.insert("end", "CLASSIFICAÇÃO & CONFIABILIDADE\n", "secao")
        self.ficha_box.insert("end", "Classe   : ", "rotulo")
        self.ficha_box.insert("end", f"{tipo_doc.upper()}\n", "valor")
        self.ficha_box.insert("end", "Categoria: ", "rotulo")
        self.ficha_box.insert("end", f"{macro}\n", "valor")
        if conf_ocr > 0:
            self.ficha_box.insert("end", "OCR Conf.: ", "rotulo")
            self.ficha_box.insert("end", f"{conf_ocr:.1f}%\n", "ok" if conf_ocr >= 75 else "alerta")
        self.ficha_box.insert("end", "Extrator : ", "rotulo")
        self.ficha_box.insert("end", f"{res_kie.provedor} ({res_kie.latencia_ms:.0f} ms)\n", "valor")
        self.ficha_box.insert("end", "Status   : ", "rotulo")
        if res_kie.precisa_revisao:
            self.ficha_box.insert("end", f"[REVISÃO RECOMENDADA] (score {res_kie.score_confiabilidade:.2f})\n\n", "alerta")
        else:
            self.ficha_box.insert("end", f"[VALIDADO] (score {res_kie.score_confiabilidade:.2f})\n\n", "ok")

        # 2. Campos Extraídos
        self.ficha_box.insert("end", "CAMPOS IDENTIFICADOS\n", "secao")
        nomes_amigaveis = [
            ("aluno_nome", "Nome/Titular"),
            ("cpf", "CPF"),
            ("data_nascimento", "Nascimento"),
            ("data_emissao", "Emissão/Exp."),
            ("instituicao", "Órgão/Inst."),
            ("curso", "Curso"),
            ("periodo_letivo", "Período"),
        ]
        algum_campo = False
        for chave, rotulo in nomes_amigaveis:
            info_c = res_kie.campos.get(chave, {})
            val = info_c.get("valor")
            if val is None or str(val).strip() == "":
                continue
            algum_campo = True
            self.ficha_box.insert("end", f"{rotulo:<13}: ", "rotulo")
            self.ficha_box.insert("end", f"{val}", "valor")

            valido = info_c.get("valido")
            ancorado = info_c.get("ancorado", True)
            if not ancorado:
                self.ficha_box.insert("end", " [NÃO ANCORADO]", "erro")
            elif valido is True:
                self.ficha_box.insert("end", " [VÁLIDO]", "ok")
            elif valido is False:
                self.ficha_box.insert("end", " [INVÁLIDO]", "erro")
            self.ficha_box.insert("end", "\n")

        # Extras civis (RG, CNS, Matrícula Cartório, Naturalidade)
        mapa_extras = {
            "rg": "RG",
            "cns_sus": "Cartão SUS",
            "matricula_cartorio": "Matrícula",
            "naturalidade": "Naturalidade",
        }
        for k_ex, rot_ex in mapa_extras.items():
            v_ex = res_kie.extras_civis.get(k_ex)
            if v_ex:
                algum_campo = True
                self.ficha_box.insert("end", f"{rot_ex:<13}: ", "rotulo")
                self.ficha_box.insert("end", f"{v_ex}\n", "valor")

        if not algum_campo:
            self.ficha_box.insert("end", "Nenhum campo estruturado padrão identificado.\n", "rotulo")

        if res_kie.disciplinas:
            self.ficha_box.insert("end", f"\nDisciplinas ({len(res_kie.disciplinas)}):\n", "rotulo")
            for d in res_kie.disciplinas[:8]:
                nm = d.get("nome", {}).get("valor", "-")
                nt = d.get("nota", {}).get("valor", "-")
                self.ficha_box.insert("end", f"  - {nm}: nota {nt}\n", "valor")

        # 3. Alertas de Auditoria Óptica
        self.ficha_box.insert("end", "\nAUDITORIA DE ERROS ÓPTICOS\n", "secao")
        if res_kie.alertas_auditoria:
            for al in res_kie.alertas_auditoria:
                self.ficha_box.insert("end", f"! {al}\n", "erro")
        else:
            self.ficha_box.insert("end", "Nenhuma anomalia determinística em datas ou CPFs.\n", "ok")

        # 4. Cruzamento de Duplicidade no Acervo
        self.ficha_box.insert("end", "\nAUDITORIA DE DUPLICIDADE\n", "secao")
        ocorrencias = res_dup.get("ocorrencias", [])
        if not ocorrencias:
            self.ficha_box.insert("end", "Documento único no acervo (sem duplicatas).\n", "ok")
        else:
            for oc in ocorrencias:
                tag_d = "erro" if oc.get("categoria_duplicidade") == "duplicata_exata" else "alerta"
                prefixo = "[DUPLICATA]" if tag_d == "erro" else "[MESMO TITULAR]"
                self.ficha_box.insert(
                    "end",
                    f"{prefixo} ID {oc['doc_id']} - {oc['nome_arquivo']}\n  Motivo: {oc['motivo']}\n",
                    tag_d,
                )

        self.ficha_box.config(state=tk.DISABLED)

    def on_select(self):
        sel = self.listbox.curselection()
        if not sel or not self._itens_visiveis:
            self.preview.delete("1.0", "end")
            self._limpar_ficha()
            return
        idx = sel[0]
        if idx >= len(self._itens_visiveis):
            return
        item = self._itens_visiveis[idx]
        self._item_atual = item
        conteudo = self._ler_texto_item(item)
        self.preview.delete("1.0", "end")
        self.preview.insert("1.0", conteudo)
        self._renderizar_ficha(item, usar_llm=False)

    def preview_selected(self):
        self.on_select()

    def _renderizar_ficha(self, item: Dict[str, Any], usar_llm: bool = False):
        dados = self._computar_ficha_dados(item, usar_llm=usar_llm)
        self._renderizar_ficha_dados(dados)

    def _refinar_ficha_ia(self):
        if not self._item_atual:
            messagebox.showinfo("Aviso", "Selecione um documento na lista primeiro.")
            return
        item_alvo = dict(self._item_atual)
        self.btn_kie_ia.configure(state="disabled", text="Extraindo IA...")

        def _worker():
            dados = None
            erro = None
            try:
                dados = self._computar_ficha_dados(item_alvo, usar_llm=True)
            except Exception as e:
                erro = str(e)

            def _apply():
                try:
                    if erro:
                        self._limpar_ficha(f"Falha ao refinar com IA: {erro[:120]}")
                    else:
                        self._renderizar_ficha_dados(dados)
                finally:
                    self.btn_kie_ia.configure(state="normal", text="Refinar com IA")

            try:
                self.after(0, _apply)
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def _exportar_ficha_json(self):
        if not self._ultima_ficha_dict:
            messagebox.showinfo("Aviso", "Selecione um documento para exportar a ficha.")
            return
        try:
            os.makedirs(self.resultados_dir, exist_ok=True)
            nome_base = os.path.splitext(self._ultima_ficha_dict.get("arquivo") or "documento")[0]
            caminho = os.path.join(self.resultados_dir, f"{nome_base}_ficha_kie.json")
            with open(caminho, "w", encoding="utf-8") as f:
                json.dump(self._ultima_ficha_dict, f, ensure_ascii=False, indent=2)
            messagebox.showinfo("Ficha Exportada", f"Ficha JSON salva em:\n{caminho}")
        except Exception as e:
            messagebox.showerror("Erro", f"Falha ao exportar ficha: {e}")

    def open_folder(self):
        try:
            if sys.platform == "win32":
                subprocess.Popen(f'explorer "{self.resultados_dir}"')
            elif sys.platform == "darwin":
                subprocess.Popen(["open", self.resultados_dir])
            else:
                subprocess.Popen(["xdg-open", self.resultados_dir])
        except Exception as e:
            messagebox.showerror("Erro", str(e))

    def remove_selected(self):
        sel = self.listbox.curselection()
        if not sel:
            messagebox.showinfo("Info", "Nenhum item selecionado.")
            return

        arquivos_txt = []
        for i in sel:
            if i < len(self._itens_visiveis):
                c_txt = self._itens_visiveis[i].get("caminho_txt")
                if c_txt and os.path.exists(c_txt):
                    arquivos_txt.append(c_txt)

        if not arquivos_txt:
            messagebox.showinfo("Info", "Os itens selecionados estão apenas no banco SQLite (sem arquivo .txt avulso na pasta).")
            return

        if not messagebox.askyesno("Confirmar", f"Remover {len(arquivos_txt)} arquivo(s) .txt da pasta de resultados?"):
            return

        erros = []
        for fp in arquivos_txt:
            try:
                os.remove(fp)
            except Exception as e:
                erros.append(f"{os.path.basename(fp)}: {e}")

        self.refresh(force=True)
        if erros:
            messagebox.showerror("Erro", "\n".join(erros))
        else:
            messagebox.showinfo("Sucesso", f"{len(arquivos_txt)} arquivo(s) .txt removido(s).")
