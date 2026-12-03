# -*- coding: utf-8 -*-
"""Testes para detecção híbrida de atualizações e preparação de pacote portátil."""
from __future__ import annotations

import io
import json
import sys
from pathlib import Path

from codigo.auto_updater import UpdateChecker


class _FakeHTTPResponse:
    def __init__(self, body: str, headers: dict | None = None):
        self._buf = io.BytesIO(body.encode("utf-8"))
        self.headers = headers or {}

    def read(self, n: int = -1) -> bytes:
        return self._buf.read(n)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def test_detecta_release_em_compilacao_quando_main_ja_avancou(monkeypatch):
    """Se o usuário lançou v1.3.2 em main e /releases/latest ainda está em v1.3.1, não deve dizer que está atualizado."""
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    checker = UpdateChecker()
    checker.current_version = "1.3.1"

    def fake_urlopen(req, timeout=5):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if "raw.githubusercontent.com" in url:
            return _FakeHTTPResponse('__version__ = "1.3.2"\n')
        payload = {
            "tag_name": "v1.3.1",
            "body": "Release anterior",
            "assets": [
                {
                    "name": "OCR_Documentos_Portatil_v1.3.1.zip",
                    "browser_download_url": "https://example.com/v1.3.1.zip",
                }
            ],
        }
        return _FakeHTTPResponse(json.dumps(payload))

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    res = checker.check_for_updates(timeout=4)
    assert res["available"] is True
    assert res["building_release"] is True
    assert res["latest_version"] == "1.3.2"
    assert res["download_url"] is None


def test_detecta_release_portatil_pronta(monkeypatch):
    """Assim que a Release v1.3.2 tem o asset .zip publicado, libera download direto."""
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    checker = UpdateChecker()
    checker.current_version = "1.3.1"

    def fake_urlopen(req, timeout=5):
        url = req.full_url if hasattr(req, "full_url") else str(req)
        if "raw.githubusercontent.com" in url:
            return _FakeHTTPResponse('__version__ = "1.3.2"\n')
        payload = {
            "tag_name": "v1.3.2",
            "body": "Melhorias no instalador",
            "assets": [
                {
                    "name": "OCR_Documentos_Portatil_v1.3.2.zip",
                    "browser_download_url": "https://example.com/OCR_Documentos_Portatil_v1.3.2.zip",
                }
            ],
        }
        return _FakeHTTPResponse(json.dumps(payload))

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    res = checker.check_for_updates(timeout=4)
    assert res["available"] is True
    assert res["building_release"] is False
    assert res["latest_version"] == "1.3.2"
    assert res["download_url"] == "https://example.com/OCR_Documentos_Portatil_v1.3.2.zip"


def test_unwrap_extracted_root(tmp_path: Path):
    checker = UpdateChecker()
    nested = tmp_path / "OCR_Documentos"
    nested.mkdir()
    (nested / "OCR_Documentos.exe").write_bytes(b"MZ")
    assert checker._unwrap_extracted_root(tmp_path) == nested
