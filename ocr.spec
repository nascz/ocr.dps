# -*- mode: python ; coding: utf-8 -*-
"""Especificação PyInstaller atualizada para distribuição portátil do Sistema OCR."""

import os
from PyInstaller.utils.hooks import collect_all, collect_submodules

block_cipher = None

ctk_datas, ctk_binaries, ctk_hiddenimports = collect_all("customtkinter")
codigo_submodules = collect_submodules("codigo")

datas = list(ctk_datas)
for asset in ("app.ico", "icone_documento.png"):
    if os.path.exists(asset):
        datas.append((asset, "."))
if os.path.exists(os.path.join("assets", "logo_ocr.png")):
    datas.append((os.path.join("assets", "logo_ocr.png"), "assets"))

hiddenimports = (
    list(ctk_hiddenimports)
    + list(codigo_submodules)
    + [
        "PIL",
        "PIL._tkinter_finder",
        "cv2",
        "numpy",
        "pytesseract",
        "sqlite3",
        "tkinter",
        "httpx",
        "openai",
        "rapidfuzz",
        "rapidfuzz.fuzz",
        "fitz",
        "pypdf",
        "deep_translator",
    ]
)

excludedimports = [
    "torch",
    "torchvision",
    "torchaudio",
    "tensorflow",
    "scipy",
    "matplotlib",
    "pandas",
    "sentence_transformers",
    "transformers",
    "pytest",
]

a = Analysis(
    ["run_gui.py"],
    pathex=["."],
    binaries=list(ctk_binaries),
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludedimports,
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

icon_path = "app.ico" if os.path.exists("app.ico") else None

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="OCR_Documentos",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon_path,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="OCR_Documentos",
)
