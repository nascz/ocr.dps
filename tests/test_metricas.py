"""Testes unitários para codigo/metricas.py e codigo/db_metricas.py."""
import os
import tempfile
import threading
from unittest.mock import patch

import pytest

from codigo import db_metricas, metricas


@pytest.fixture
def temp_db(tmp_path):
    db_file = str(tmp_path / "test_metricas.db")
    db_metricas.inicializar_db(db_file)
    return db_file


def test_inserir_e_consultar_execucao(temp_db):
    row_id = db_metricas.inserir_execucao(
        etapa="ocr",
        provedor="tesseract",
        modelo="por+eng",
        doc_id=42,
        latencia_ms=120.5,
        tokens_in=0,
        tokens_out=0,
        status="ok",
        db_path=temp_db,
    )
    assert row_id > 0

    resumo = db_metricas.resumo_por_provedor(db_path=temp_db)
    assert "tesseract" in resumo
    info = resumo["tesseract"]
    assert info["total_execucoes"] == 1
    assert info["sucessos"] == 1
    assert info["falhas"] == 0
    assert info["latencia_media_ms"] == 120.5
    assert info["latencia_mediana_ms"] == 120.5


def test_resumo_por_provedor_multiplas_execucoes(temp_db):
    # Provedor local
    db_metricas.inserir_execucao("ocr", "tesseract", latencia_ms=100.0, status="ok", db_path=temp_db)
    db_metricas.inserir_execucao("ocr", "tesseract", latencia_ms=200.0, status="ok", db_path=temp_db)
    db_metricas.inserir_execucao("ocr", "tesseract", latencia_ms=300.0, status="falha", db_path=temp_db)

    # Provedor llm
    db_metricas.inserir_execucao("llm", "ollama", latencia_ms=500.0, tokens_in=50, tokens_out=25, status="ok", db_path=temp_db)
    db_metricas.inserir_execucao("llm", "ollama", latencia_ms=700.0, tokens_in=60, tokens_out=35, status="ok", db_path=temp_db)

    resumo = db_metricas.resumo_por_provedor(db_path=temp_db)
    assert resumo["tesseract"]["total_execucoes"] == 3
    assert resumo["tesseract"]["falhas"] == 1
    assert resumo["tesseract"]["latencia_media_ms"] == 200.0
    assert resumo["tesseract"]["latencia_mediana_ms"] == 200.0

    assert resumo["ollama"]["total_execucoes"] == 2
    assert resumo["ollama"]["falhas"] == 0
    assert resumo["ollama"]["tokens_in_total"] == 110
    assert resumo["ollama"]["tokens_out_total"] == 60
    assert resumo["ollama"]["tokens_total"] == 170
    assert resumo["ollama"]["latencia_mediana_ms"] == 600.0


def test_exportar_csv(temp_db, tmp_path):
    db_metricas.inserir_execucao("ocr", "tesseract", latencia_ms=150.0, status="ok", db_path=temp_db)
    csv_file = str(tmp_path / "saida_metricas.csv")
    ret = db_metricas.exportar_csv(csv_file, db_path=temp_db)
    assert os.path.exists(ret)

    with open(ret, "r", encoding="utf-8") as f:
        linhas = f.readlines()
    assert len(linhas) == 2  # header + 1 linha
    assert "tesseract" in linhas[1]


def test_registrar_nunca_lanca_excecao():
    # Deve executar perfeitamente sem levantar exceção mesmo se houver falha de DB
    with patch("codigo.db_metricas.inserir_execucao", side_effect=RuntimeError("Falha simulada de banco")):
        metricas.registrar(etapa="ocr", provedor="tesseract", latencia_ms=50.0)


def test_thread_safety(temp_db):
    def registrar_lote(thread_id: int):
        for i in range(10):
            db_metricas.inserir_execucao(
                etapa="teste",
                provedor=f"prov_{thread_id}",
                latencia_ms=float(i * 10),
                db_path=temp_db,
            )

    threads = [threading.Thread(target=registrar_lote, args=(t,)) for t in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    resumo = db_metricas.resumo_por_provedor(db_path=temp_db)
    assert len(resumo) == 5
    for prov, info in resumo.items():
        assert info["total_execucoes"] == 10
