#!/usr/bin/env python3
"""
Script para reconstruir o EXE OCR de forma rápida.
Use: python build_exe.py
"""
import subprocess
import sys
import os
import shutil
from pathlib import Path

# Importa versão do app
sys.path.insert(0, str(Path(__file__).parent))
try:
    from codigo.version import __version__
except ImportError:
    __version__ = "1.0.0"

def build():
    project_root = Path(__file__).parent
    os.chdir(project_root)
    
    venv_activate = project_root / ".venv" / "Scripts" / "activate.bat"
    spec_file = project_root / "ocr.spec"
    
    if not venv_activate.exists():
        print("❌ Ambiente virtual não encontrado")
        return False
    
    print(f"🔨 Construindo EXE - Versão {__version__}...")
    try:
        if sys.platform == "win32":
            subprocess.run([str(venv_activate), "&&", "pyinstaller", str(spec_file), "--noconfirm", "--clean"], shell=True, check=True)
        else:
            subprocess.run([str(venv_activate), "&&", "pyinstaller", str(spec_file), "--noconfirm", "--clean"], shell=True, check=True)
        
        dist_exe = project_root / "codigo" / "dist" / "OCR_Documentos" / "OCR_Documentos.exe"
        root_exe = project_root / "OCR_Documentos.exe"
        versioned_exe = project_root / f"OCR_Documentos_v{__version__}.exe"
        
        if dist_exe.exists():
            # Copia para raiz (padrão)
            shutil.copy2(dist_exe, root_exe)
            print(f"✅ EXE criado: {root_exe}")
            
            # Cria cópia versionada (para release)
            shutil.copy2(dist_exe, versioned_exe)
            print(f"✅ EXE versionado: {versioned_exe}")
            
            # Mostra tamanhos
            size_mb = root_exe.stat().st_size / 1024 / 1024
            print(f"📁 Tamanho: {size_mb:.1f} MB")
            
            print(f"\n📦 Para fazer release no GitHub:")
            print(f"   1. Anexe o arquivo: {versioned_exe.name}")
            print(f"   2. Use a tag: v{__version__}")
            
            return True
        else:
            print("❌ EXE não encontrado após build")
            return False
    except Exception as e:
        print(f"❌ Erro: {e}")
        return False

if __name__ == "__main__":
    success = build()
    sys.exit(0 if success else 1)
