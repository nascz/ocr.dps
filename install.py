#!/usr/bin/env python3
"""
Install.py - Instalador inteligente para OCR_Documentos

Funcionalidades:
- Valida Python 3.10+
- Instala dependências de txt/requirements.txt
- Detecta/instala Tesseract OCR
- Valida todas as dependências
- Cria diretórios necessários

Uso:
  python install.py          [modo interativo]
  python install.py --check  [apenas validar]
  python install.py --full   [instalar tudo sem perguntas]
"""

import os
import sys
import subprocess
import platform
import shutil
from pathlib import Path

# Cores para output
class Colors:
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    END = '\033[0m'

def print_ok(msg):
    print(f"{Colors.GREEN}✅ {msg}{Colors.END}")

def print_err(msg):
    print(f"{Colors.RED}❌ {msg}{Colors.END}")

def print_warn(msg):
    print(f"{Colors.YELLOW}⚠️  {msg}{Colors.END}")

def print_info(msg):
    print(f"{Colors.BLUE}ℹ️  {msg}{Colors.END}")

def check_python_version():
    """Valida Python 3.10+"""
    print_info("Verificando Python...")
    version = sys.version_info
    if version.major < 3 or (version.major == 3 and version.minor < 10):
        print_err(f"Python 3.10+ necessário (você tem {version.major}.{version.minor})")
        return False
    print_ok(f"Python {version.major}.{version.minor}.{version.micro} detectado")
    return True

def find_requirements():
    """Localiza requirements.txt"""
    candidates = [
        Path("txt/requirements.txt"),
        Path("requirements.txt"),
        Path("../txt/requirements.txt"),
    ]
    for path in candidates:
        if path.exists():
            print_ok(f"requirements.txt encontrado: {path}")
            return str(path.resolve())
    print_err("requirements.txt não encontrado")
    return None

def install_packages(req_file):
    """Instala pacotes Python"""
    print_info(f"Instalando pacotes de {req_file}...")
    try:
        subprocess.run([sys.executable, "-m", "pip", "install", "--upgrade", "pip"], check=True)
        subprocess.run([sys.executable, "-m", "pip", "install", "-r", req_file], check=True)
        print_ok("Pacotes Python instalados")
        return True
    except Exception as e:
        print_err(f"Erro ao instalar pacotes: {e}")
        return False

def check_tesseract():
    """Verifica se Tesseract está instalado"""
    print_info("Verificando Tesseract OCR...")
    try:
        result = subprocess.run(["tesseract", "--version"], capture_output=True, text=True)
        if result.returncode == 0:
            version = result.stdout.split('\n')[0]
            print_ok(f"Tesseract detectado: {version}")
            return True
    except Exception:
        pass
    print_warn("Tesseract OCR não detectado")
    return False

def install_tesseract_windows():
    """Instala Tesseract no Windows"""
    if platform.system() != "Windows":
        print_warn("Tesseract deve ser instalado manualmente em Linux/Mac")
        return False
    
    print_info("Baixando Tesseract OCR v5.4.1...")
    try:
        import urllib.request
        url = "https://github.com/UB-Mannheim/tesseract/releases/download/v5.4.1/tesseract-ocr-w64-setup-v5.4.1.exe"
        installer = "tesseract-installer.exe"
        urllib.request.urlretrieve(url, installer)
        print_ok("Download completo")
        
        print_info("Executando instalador (aceite os prompts)...")
        subprocess.run([installer, "/S", "/D=C:\\Program Files\\Tesseract-OCR"], check=True)
        os.remove(installer)
        
        print_ok("Tesseract instalado")
        return check_tesseract()
    except Exception as e:
        print_err(f"Erro ao instalar Tesseract: {e}")
        return False

def validate_imports():
    """Valida importações críticas"""
    print_info("Validando importações...")
    packages = {
        "customtkinter": "Interface gráfica",
        "pytesseract": "Wrapper Tesseract",
        "PIL": "Pillow - Processamento de imagens",
        "cv2": "OpenCV",
        "numpy": "NumPy",
        "pypdf": "Extração de PDFs",
        "openai": "Cliente DeepSeek/OpenAI",
        "deep_translator": "Tradução fallback",
    }
    
    failed = []
    for pkg, desc in packages.items():
        try:
            __import__(pkg)
            print_ok(f"{pkg}: {desc}")
        except ImportError:
            print_err(f"{pkg}: {desc} - NÃO INSTALADO")
            failed.append(pkg)
    
    return len(failed) == 0, failed

def create_directories():
    """Cria diretórios necessários"""
    print_info("Criando diretórios...")
    dirs = ["imagens", "resultados/textos_extraidos"]
    for d in dirs:
        Path(d).mkdir(parents=True, exist_ok=True)
        print_ok(f"Diretório criado: {d}")

def main():
    """Fluxo principal"""
    print("=" * 70)
    print("  INSTALADOR - OCR_Documentos v1.0")
    print("=" * 70)
    print()
    
    # Parse argumentos
    check_only = "--check" in sys.argv
    full_install = "--full" in sys.argv
    
    # Passo 1: Python
    if not check_python_version():
        sys.exit(1)
    print()
    
    if check_only:
        print_info("Modo verificação")
        validate_imports()
        check_tesseract()
        sys.exit(0)
    
    # Passo 2: Requirements
    req_file = find_requirements()
    if not req_file:
        sys.exit(1)
    print()
    
    if not full_install:
        resp = input("Instalar pacotes Python? (S/n): ").lower()
        if resp not in ["", "s", "sim"]:
            print_warn("Pulando instalação de pacotes")
    
    if full_install or input == "":
        if not install_packages(req_file):
            sys.exit(1)
    print()
    
    # Passo 3: Tesseract
    if not check_tesseract():
        if full_install or platform.system() == "Windows":
            print_info("Tentando instalar Tesseract...")
            if platform.system() == "Windows":
                if not full_install:
                    resp = input("Instalar Tesseract automaticamente? (S/n): ").lower()
                    if resp in ["", "s", "sim"]:
                        install_tesseract_windows()
                else:
                    install_tesseract_windows()
            else:
                print_warn("Em Linux/Mac, instale com: sudo apt install tesseract-ocr")
        else:
            print_warn("Instale Tesseract manualmente: https://github.com/UB-Mannheim/tesseract/wiki")
    print()
    
    # Passo 4: Diretórios
    create_directories()
    print()
    
    # Passo 5: Validação final
    ok, failed = validate_imports()
    if ok:
        print("=" * 70)
        print_ok("✨ INSTALAÇÃO COMPLETA!")
        print("=" * 70)
        print("\nPróximos passos:")
        print("  1. Execute: python -m codigo.gui_ocr")
        print("  2. Ou: python -m codigo.main")
        print()
    else:
        print_err(f"Pacotes não instalados: {', '.join(failed)}")
        print_info("Tente: python install.py --full")
        sys.exit(1)

if __name__ == "__main__":
    main()
