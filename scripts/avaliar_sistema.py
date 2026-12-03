#!/usr/bin/env python3
"""Avaliador unificado do Sistema OCR: roda todos os testes e calcula nota geral de saúde."""
from __future__ import annotations

import os
import re
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def _escolher_python() -> str:
    venv_py = ROOT / ".venv" / "Scripts" / "python.exe"
    return str(venv_py) if venv_py.exists() else sys.executable


def _rodar_pytest(py_exe: str) -> dict:
    t0 = time.perf_counter()
    proc = subprocess.run(
        [py_exe, "-m", "pytest", "tests/", "-q", "--tb=short"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    dt = round(time.perf_counter() - t0, 2)
    saida = (proc.stdout or "") + "\n" + (proc.stderr or "")
    m_pass = re.search(r"(\d+)\s+passed", saida)
    m_fail = re.search(r"(\d+)\s+failed", saida)
    passed = int(m_pass.group(1)) if m_pass else 0
    failed = int(m_fail.group(1)) if m_fail else (1 if proc.returncode != 0 else 0)
    return {
        "ok": proc.returncode == 0,
        "passed": passed,
        "failed": failed,
        "tempo_s": dt,
        "saida": saida.strip(),
    }


def _inspecionar_ocr() -> dict:
    from codigo import ocr_engines
    from codigo.tesseract_config import find_tesseract

    cmd, _ = find_tesseract()
    tess_ok = bool(cmd and os.path.exists(cmd))
    motores = ocr_engines.listar_disponiveis()
    return {"tesseract_ok": tess_ok, "motores": motores}


def _inspecionar_rag_kie() -> dict:
    db_file = ROOT / ".ocr_documentos.db"
    if not db_file.exists():
        return {"existe": False, "docs": 0, "chunks": 0, "kie_docs": 0, "faiss": False}

    faiss_ok = False
    try:
        import faiss  # noqa: F401
        faiss_ok = True
    except Exception:
        faiss_ok = False

    con = sqlite3.connect(str(db_file), timeout=5.0)
    try:
        docs = int(con.execute("SELECT COUNT(*) FROM documentos").fetchone()[0] or 0)
        chunks = int(
            con.execute(
                "SELECT COUNT(*) FROM chunks c JOIN textos_extraidos t ON t.id=c.texto_id JOIN documentos d ON d.id=t.documento_id WHERE c.embedding IS NOT NULL"
            ).fetchone()[0] or 0
        )
        kie_docs = 0
        try:
            kie_docs = int(
                con.execute("SELECT COUNT(DISTINCT doc_id) FROM extracoes_kie WHERE doc_id IS NOT NULL").fetchone()[0] or 0
            )
        except Exception:
            pass
    finally:
        con.close()

    return {
        "existe": True,
        "docs": docs,
        "chunks": chunks,
        "kie_docs": kie_docs,
        "faiss": faiss_ok,
    }


def _inspecionar_ollama() -> dict:
    from codigo.llm_router import PROVEDORES_REGISTRY, listar_modelos_ollama
    from codigo.config import get_config_value

    online = False
    try:
        online = PROVEDORES_REGISTRY["ollama"].disponivel()
    except Exception:
        online = False

    modelos = listar_modelos_ollama(incluir_embeddings=True) if online else []
    ativo = str(get_config_value("ollama_model") or "")
    return {"online": online, "modelos": modelos, "ativo": ativo}


def main() -> int:
    print("=" * 72)
    print("  AVALIADOR GERAL DO SISTEMA - OCR_DOCUMENTOS (TCC / UNEMAT)")
    print("=" * 72)

    py_exe = _escolher_python()
    print(f"\n[1/4] Executando todos os testes automatizados em tests/ ({Path(py_exe).name})...")
    res_py = _rodar_pytest(py_exe)
    pts_testes = 40 if res_py["ok"] and res_py["passed"] > 0 else max(0, 40 - res_py["failed"] * 10)
    print(f"  -> Resultado: {res_py['passed']} passou, {res_py['failed']} falhou em {res_py['tempo_s']}s ({pts_testes}/40 pts)")
    if not res_py["ok"]:
        print(res_py["saida"][-800:])

    print("\n[2/4] Verificando motores de OCR e pré-processamento...")
    res_ocr = _inspecionar_ocr()
    pts_ocr = (15 if res_ocr["tesseract_ok"] else 0) + (5 if len(res_ocr["motores"]) >= 2 else 3 if res_ocr["motores"] else 0)
    print(f"  -> Tesseract ativo: {res_ocr['tesseract_ok']} | Motores disponíveis: {res_ocr['motores']} ({pts_ocr}/20 pts)")

    print("\n[3/4] Verificando acervo SQLite, KIE e busca vetorial RAG...")
    res_rag = _inspecionar_rag_kie()
    pts_rag = 0
    if res_rag["existe"]:
        pts_rag += 8
    if res_rag["chunks"] > 0:
        pts_rag += 4
    if res_rag["kie_docs"] > 0 and res_rag["kie_docs"] >= res_rag["docs"]:
        pts_rag += 4
    elif res_rag["kie_docs"] > 0:
        pts_rag += 2
    if res_rag["faiss"] or res_rag["chunks"] > 0:
        pts_rag += 4 if res_rag["faiss"] else 2
    print(
        f"  -> Docs: {res_rag['docs']} | Chunks 768d: {res_rag['chunks']} | "
        f"Fichas KIE: {res_rag['kie_docs']} | FAISS: {res_rag['faiss']} ({pts_rag}/20 pts)"
    )

    print("\n[4/4] Verificando IA Local (Ollama) e modelos instalados...")
    res_ol = _inspecionar_ollama()
    pts_ol = 12 if res_ol["online"] else 4
    chat_mods = [m["nome"] for m in res_ol["modelos"] if not m["embedding"]]
    vis_mods = [m["nome"] for m in res_ol["modelos"] if m["visao"]]
    if chat_mods:
        pts_ol += 8
    print(f"  -> Ollama online: {res_ol['online']} | Chat/RAG: {chat_mods or ['nenhum']} | Visão: {vis_mods or ['nenhum']} ({pts_ol}/20 pts)")

    total = min(100, pts_testes + pts_ocr + pts_rag + pts_ol)
    conceito = "A (Excelente)" if total >= 90 else ("B (Bom / Pronto p/ uso)" if total >= 75 else ("C (Parcial)" if total >= 55 else "D (Requer ajustes)"))

    print("\n" + "-" * 72)
    print(f"  CLASSIFICAÇÃO GERAL DO PROGRAMA: {total}/100 pontos -> Conceito {conceito}")
    if not res_ol["online"]:
        print("  [Dica] Ollama está fechado agora. Abra o Ollama ou clique em 'Ligar Ollama' na GUI para subir para 98-100 pts.")
    if not res_rag["faiss"]:
        print("  [Dica] Rode o app no Python do sistema (onde faiss-cpu está instalado) ou instale faiss-cpu na .venv para acelerar ainda mais a busca.")
    print("-" * 72)
    return 0 if res_py["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
