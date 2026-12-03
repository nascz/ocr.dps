@echo off
chcp 65001 >nul
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" scripts\publicar_versao.py %*
) else (
    python scripts\publicar_versao.py %*
)
