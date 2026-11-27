"""
Detector de Duplicidade Documental e Vínculo de Titular no Acervo SQLite.

Cruza documentos por:
1. Identificadores únicos (CPF, Cartão SUS de 15 dígitos, Matrícula Cartorial de 32 dígitos).
2. Similaridade textual normalizada (rapidfuzz) para capturar fotos repetidas de WhatsApp
   (ex.: 'arquivo.jpg' e 'arquivo(1).jpg' ou duas fotos do mesmo documento).
"""
from __future__ import annotations

import os
import re
import sqlite3
import unicodedata
from typing import Any, Dict, List, Optional

from .kie import validar_cpf

_REGEX_CPF = re.compile(r"\b\d{3}[.,\s]?\d{3}[.,\s]?\d{3}[\-\s]?\d{2}\b")
_REGEX_CNS = re.compile(r"\b[12789]\d{2}\s+\d{4}\s+\d{4}\s+\d{4}\b")
_REGEX_MATRICULA_CARTORIO = re.compile(r"\b\d{6}\s+\d{2}\s+\d{2}\s+\d{4}\s+\d\s+\d{5}\s+\d{3}\s+\d{7}\s*\d{0,2}\b")


def _norm_texto(texto: str) -> str:
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", str(texto))
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    limpo = re.sub(r"[^\w\s]", " ", sem_acento.lower())
    return re.sub(r"\s+", " ", limpo).strip()


def _apenas_digitos(s: str) -> str:
    return re.sub(r"\D", "", s or "")


def extrair_identificadores_unicos(texto: str) -> Dict[str, List[str]]:
    """Extrai CPFs válidos, números de CNS (SUS) e matrículas cartoriais de um texto."""
    cpfs: List[str] = []
    cns_list: List[str] = []
    matriculas: List[str] = []

    if not texto:
        return {"cpfs": cpfs, "cns": cns_list, "matriculas": matriculas}

    for m in _REGEX_CPF.findall(texto):
        dig = _apenas_digitos(m)
        if len(dig) == 11 and validar_cpf(dig) is True and dig not in cpfs:
            cpfs.append(dig)

    for m in _REGEX_CNS.findall(texto):
        dig = _apenas_digitos(m)
        if len(dig) == 15 and dig not in cns_list:
            cns_list.append(dig)

    for m in _REGEX_MATRICULA_CARTORIO.findall(texto):
        dig = _apenas_digitos(m)
        if len(dig) >= 30 and dig not in matriculas:
            matriculas.append(dig[:30])

    return {"cpfs": cpfs, "cns": cns_list, "matriculas": matriculas}


def _get_default_db_path() -> str:
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(raiz, ".ocr_documentos.db")


def _similaridade_textos(t1_norm: str, t2_norm: str) -> float:
    if not t1_norm or not t2_norm:
        return 0.0
    if t1_norm == t2_norm:
        return 100.0
    # Atalho de proporção de tamanho: se um texto for 3x maior que o outro, não é a mesma foto
    len1, len2 = len(t1_norm), len(t2_norm)
    if min(len1, len2) / float(max(len1, len2)) < 0.45:
        return 0.0
    try:
        from rapidfuzz import fuzz
        return float(fuzz.ratio(t1_norm[:1500], t2_norm[:1500]))
    except ImportError:
        import difflib
        return difflib.SequenceMatcher(None, t1_norm[:1000], t2_norm[:1000]).ratio() * 100.0


def verificar_duplicidade(
    texto: str,
    nome_arquivo_atual: str = "",
    doc_id_atual: Optional[int] = None,
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Verifica se o texto/documento já existe no banco por CPF/CNS/Matrícula ou conteúdo idêntico.

    Retorna dicionário com:
      - tem_duplicata_exata: bool (mesmo documento fotografado/importado 2x)
      - tem_vinculo_titular: bool (outro documento da mesma pessoa pelo CPF/CNS)
      - ocorrencias: lista de dicts {doc_id, nome_arquivo, tipo, motivo, similaridade}
    """
    caminho_db = db_path or _get_default_db_path()
    if not texto or not texto.strip() or not os.path.exists(caminho_db):
        return {
            "tem_duplicata_exata": False,
            "tem_vinculo_titular": False,
            "ocorrencias": [],
        }

    ids_alvo = extrair_identificadores_unicos(texto)
    texto_norm = _norm_texto(texto)

    conn = sqlite3.connect(caminho_db, timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT d.id, d.nome_arquivo, d.tipo, t.texto
            FROM documentos d
            JOIN textos_extraidos t ON d.id = t.documento_id
            ORDER BY d.id DESC
            """
        )
        rows = cur.fetchall()
    except Exception:
        rows = []
    finally:
        conn.close()

    ocorrencias: List[Dict[str, Any]] = []
    tem_exata = False
    tem_vinculo = False

    for r in rows:
        rid = int(r["id"])
        rnome = r["nome_arquivo"] or ""
        if doc_id_atual is not None and rid == int(doc_id_atual):
            continue
        if nome_arquivo_atual and rnome == nome_arquivo_atual and doc_id_atual is None:
            continue

        rtexto = r["texto"] or ""
        if not rtexto.strip():
            continue

        r_ids = extrair_identificadores_unicos(rtexto)
        r_norm = _norm_texto(rtexto)

        sim = _similaridade_textos(texto_norm, r_norm) if len(texto_norm) >= 35 and len(r_norm) >= 35 else 0.0

        cpf_comum = set(ids_alvo["cpfs"]) & set(r_ids["cpfs"])
        cns_comum = set(ids_alvo["cns"]) & set(r_ids["cns"])
        mat_comum = set(ids_alvo["matriculas"]) & set(r_ids["matriculas"])

        motivo = ""
        categoria_dup = ""

        if sim >= 86.0:
            motivo = f"Conteúdo idêntico/quase idêntico ({sim:.0f}%)"
            categoria_dup = "duplicata_exata"
            tem_exata = True
        elif mat_comum:
            motivo = "Mesma matrícula cartorial"
            categoria_dup = "duplicata_exata"
            tem_exata = True
        elif cpf_comum:
            cpf_fmt = next(iter(cpf_comum))
            cpf_mask = f"{cpf_fmt[:3]}.{cpf_fmt[3:6]}.{cpf_fmt[6:9]}-{cpf_fmt[9:]}"
            motivo = f"Mesmo CPF ({cpf_mask})"
            categoria_dup = "vinculo_titular"
            tem_vinculo = True
        elif cns_comum:
            motivo = f"Mesmo Cartão SUS ({next(iter(cns_comum))})"
            categoria_dup = "vinculo_titular"
            tem_vinculo = True

        if motivo:
            ocorrencias.append({
                "doc_id": rid,
                "nome_arquivo": rnome,
                "tipo": r["tipo"] or "outros",
                "categoria_duplicidade": categoria_dup,
                "motivo": motivo,
                "similaridade": round(sim, 1),
            })

    return {
        "tem_duplicata_exata": tem_exata,
        "tem_vinculo_titular": tem_vinculo,
        "ocorrencias": ocorrencias[:8],
    }


def auditar_duplicidades_acervo(db_path: Optional[str] = None) -> Dict[str, Any]:
    """Varre todo o banco SQLite identificando duplicatas exatas e múltiplos documentos do mesmo titular."""
    caminho_db = db_path or _get_default_db_path()
    if not os.path.exists(caminho_db):
        return {"duplicatas_exatas": [], "vinculos_titular": [], "total_analisado": 0}

    conn = sqlite3.connect(caminho_db, timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT d.id, d.nome_arquivo, d.tipo, t.texto
            FROM documentos d
            JOIN textos_extraidos t ON d.id = t.documento_id
            WHERE length(trim(t.texto)) >= 20
            ORDER BY d.id ASC
            """
        )
        rows = cur.fetchall()
    finally:
        conn.close()

    preparados = []
    for r in rows:
        txt = r["texto"] or ""
        preparados.append({
            "id": int(r["id"]),
            "nome": r["nome_arquivo"] or "",
            "tipo": r["tipo"] or "outros",
            "norm": _norm_texto(txt),
            "ids": extrair_identificadores_unicos(txt),
        })

    duplicatas_exatas: List[Dict[str, Any]] = []
    vinculos_titular: List[Dict[str, Any]] = []

    n = len(preparados)
    for i in range(n):
        a = preparados[i]
        for j in range(i + 1, n):
            b = preparados[j]

            sim = _similaridade_textos(a["norm"], b["norm"]) if len(a["norm"]) >= 35 and len(b["norm"]) >= 35 else 0.0
            cpf_c = set(a["ids"]["cpfs"]) & set(b["ids"]["cpfs"])
            cns_c = set(a["ids"]["cns"]) & set(b["ids"]["cns"])
            mat_c = set(a["ids"]["matriculas"]) & set(b["ids"]["matriculas"])

            if sim >= 86.0 or mat_c:
                motivo = f"Similaridade {sim:.0f}%" if sim >= 86.0 else "Mesma matrícula cartorial"
                duplicatas_exatas.append({
                    "doc_a": f"[{a['id']}] {a['nome']} ({a['tipo']})",
                    "doc_b": f"[{b['id']}] {b['nome']} ({b['tipo']})",
                    "motivo": motivo,
                })
            elif cpf_c or cns_c:
                chave = f"CPF {next(iter(cpf_c))}" if cpf_c else f"CNS {next(iter(cns_c))}"
                vinculos_titular.append({
                    "doc_a": f"[{a['id']}] {a['nome']} ({a['tipo']})",
                    "doc_b": f"[{b['id']}] {b['nome']} ({b['tipo']})",
                    "motivo": chave,
                })

    return {
        "total_analisado": n,
        "duplicatas_exatas": duplicatas_exatas,
        "vinculos_titular": vinculos_titular,
    }
