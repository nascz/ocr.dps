"""Módulo de persistência SQLite para métricas de execução e KIE.

Gerencia as tabelas 'execucoes' e 'extracoes_kie' no arquivo '.ocr_documentos.db'.
Todas as operações utilizam conexões independentes por chamada (thread-safe, timeout=10).
"""
from __future__ import annotations

import csv
import json
import logging
import os
import sqlite3
import statistics
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


def get_db_path() -> str:
    """Retorna o caminho do banco de dados SQLite unificado."""
    from .config import obter_raiz_projeto
    base = obter_raiz_projeto()
    return os.path.join(base, ".ocr_documentos.db")


def _conectar(db_path: Optional[str] = None) -> sqlite3.Connection:
    """Abre uma nova conexão SQLite com timeout de 10 segundos."""
    caminho = db_path or get_db_path()
    conn = sqlite3.connect(caminho, timeout=10.0)
    conn.row_factory = sqlite3.Row
    return conn


def inicializar_db(db_path: Optional[str] = None) -> None:
    """Cria tabelas e índices se não existirem."""
    conn = _conectar(db_path)
    try:
        with conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS execucoes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts DATETIME DEFAULT CURRENT_TIMESTAMP,
                    doc_id INTEGER NULL,
                    etapa TEXT,
                    provedor TEXT,
                    modelo TEXT,
                    externo INTEGER,
                    latencia_ms REAL,
                    tokens_in INTEGER,
                    tokens_out INTEGER,
                    status TEXT,
                    motivo_fallback TEXT,
                    modo_privado INTEGER,
                    extra_json TEXT
                )
                """
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_execucoes_etapa ON execucoes(etapa)"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_execucoes_provedor ON execucoes(provedor)"
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_execucoes_doc_id ON execucoes(doc_id)"
            )

            # Tabela para KIE (Tarefa A4)
            cursor.execute(
                """
                CREATE TABLE IF NOT EXISTS extracoes_kie (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    doc_id INTEGER NULL,
                    json TEXT,
                    score REAL,
                    precisa_revisao INTEGER,
                    provedor TEXT,
                    modelo TEXT,
                    latencia_ms REAL,
                    ts DATETIME DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            cursor.execute(
                "CREATE INDEX IF NOT EXISTS idx_kie_doc_id ON extracoes_kie(doc_id)"
            )
    finally:
        conn.close()


def inserir_execucao(
    etapa: str,
    provedor: str,
    *,
    modelo: str = "",
    doc_id: Optional[int] = None,
    externo: bool = False,
    latencia_ms: float = 0.0,
    tokens_in: int = 0,
    tokens_out: int = 0,
    status: str = "ok",
    motivo_fallback: str = "",
    modo_privado: int = 0,
    extra_json: Optional[str] = None,
    db_path: Optional[str] = None,
) -> int:
    """Insere uma execução na tabela 'execucoes'."""
    inicializar_db(db_path)
    conn = _conectar(db_path)
    try:
        with conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO execucoes (
                    doc_id, etapa, provedor, modelo, externo,
                    latencia_ms, tokens_in, tokens_out, status,
                    motivo_fallback, modo_privado, extra_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc_id,
                    etapa,
                    provedor,
                    modelo,
                    1 if externo else 0,
                    float(latencia_ms),
                    int(tokens_in),
                    int(tokens_out),
                    status,
                    motivo_fallback,
                    int(modo_privado),
                    extra_json,
                ),
            )
            return cursor.lastrowid
    finally:
        conn.close()


def resumo_por_provedor(db_path: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
    """Calcula média/mediana de latência, contagem de falhas e total de tokens por provedor."""
    inicializar_db(db_path)
    conn = _conectar(db_path)
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT provedor, latencia_ms, tokens_in, tokens_out, status
            FROM execucoes
            """
        )
        linhas = cursor.fetchall()
    finally:
        conn.close()

    dados_provedores: Dict[str, Dict[str, Any]] = {}
    for r in linhas:
        prov = r["provedor"] or "desconhecido"
        if prov not in dados_provedores:
            dados_provedores[prov] = {
                "latencias": [],
                "falhas": 0,
                "sucessos": 0,
                "tokens_in": 0,
                "tokens_out": 0,
                "total_execucoes": 0,
            }
        p_dict = dados_provedores[prov]
        p_dict["total_execucoes"] += 1
        p_dict["latencias"].append(float(r["latencia_ms"] or 0.0))
        p_dict["tokens_in"] += int(r["tokens_in"] or 0)
        p_dict["tokens_out"] += int(r["tokens_out"] or 0)
        if r["status"] != "ok":
            p_dict["falhas"] += 1
        else:
            p_dict["sucessos"] += 1

    resumo: Dict[str, Dict[str, Any]] = {}
    for prov, info in dados_provedores.items():
        lats = info["latencias"]
        resumo[prov] = {
            "total_execucoes": info["total_execucoes"],
            "sucessos": info["sucessos"],
            "falhas": info["falhas"],
            "latencia_media_ms": round(statistics.mean(lats), 2) if lats else 0.0,
            "latencia_mediana_ms": round(statistics.median(lats), 2) if lats else 0.0,
            "tokens_in_total": info["tokens_in"],
            "tokens_out_total": info["tokens_out"],
            "tokens_total": info["tokens_in"] + info["tokens_out"],
        }
    return resumo


def exportar_csv(caminho: str, db_path: Optional[str] = None) -> str:
    """Exporta todas as linhas de 'execucoes' para um arquivo CSV."""
    inicializar_db(db_path)
    conn = _conectar(db_path)
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM execucoes ORDER BY id ASC")
        colunas = [desc[0] for desc in cursor.description]
        linhas = cursor.fetchall()
    finally:
        conn.close()

    os.makedirs(os.path.dirname(os.path.abspath(caminho)), exist_ok=True)
    with open(caminho, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(colunas)
        for row in linhas:
            writer.writerow(list(row))
    return caminho


def salvar_extracao_kie(
    doc_id: Optional[int],
    json_dados: str,
    score: float,
    precisa_revisao: bool,
    provedor: str,
    modelo: str,
    latencia_ms: float,
    db_path: Optional[str] = None,
) -> int:
    """Salva o resultado de uma extração KIE na tabela 'extracoes_kie'."""
    inicializar_db(db_path)
    conn = _conectar(db_path)
    try:
        with conn:
            cursor = conn.cursor()
            cursor.execute(
                """
                INSERT INTO extracoes_kie (
                    doc_id, json, score, precisa_revisao, provedor, modelo, latencia_ms
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    doc_id,
                    json_dados,
                    float(score),
                    1 if precisa_revisao else 0,
                    provedor,
                    modelo,
                    float(latencia_ms),
                ),
            )
            return cursor.lastrowid
    finally:
        conn.close()


def obter_extracao_kie(doc_id: int, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Recupera a extração KIE mais recente para o doc_id fornecido."""
    inicializar_db(db_path)
    conn = _conectar(db_path)
    try:
        cursor = conn.cursor()
        cursor.execute(
            """
            SELECT * FROM extracoes_kie
            WHERE doc_id = ?
            ORDER BY id DESC LIMIT 1
            """,
            (doc_id,),
        )
        row = cursor.fetchone()
        if row is None:
            return None
        return dict(row)
    finally:
        conn.close()


def limpar_metricas(db_path: Optional[str] = None) -> None:
    """Remove todos os registros das tabelas execucoes e extracoes_kie."""
    inicializar_db(db_path)
    conn = _conectar(db_path)
    try:
        with conn:
            cursor = conn.cursor()
            cursor.execute("DELETE FROM execucoes")
            cursor.execute("DELETE FROM extracoes_kie")
    finally:
        conn.close()
