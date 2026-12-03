#!/usr/bin/env python3
"""
Script Automatizado de Build & Empacotamento Portátil (Self-Contained).
Lê dinamicamente a versão de codigo/version.py para nomear o pacote e scripts.

Gera:
1. Pasta de distribuição completa: dist/OCR_Documentos/
   - OCR_Documentos.exe + interpretador Python e dependências embutidas
   - tesseract/ portátil embutido (tesseract.exe + DLLs + por/eng/osd.traineddata)
   - 0_INSTALAR_DEPENDENCIAS.bat (prepara VC++ / Tesseract / Ollama em PC limpo sem Python)
   - 1_DIAGNOSTICO_AMBIENTE.bat e 2_ABRIR_SISTEMA_OCR.bat
   - imagens/ com exemplos sintéticos prontos para demonstração
   - resultados/textos_extraidos/
2. Pacote ZIP único nomeado automaticamente pela versão atual:
   dist/OCR_Documentos_Portatil_v<__version__>.zip
"""

import os
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = Path(__file__).resolve().parent


def _ler_versao_atual() -> str:
    """Obtém __version__ diretamente de codigo/version.py (fonte única da verdade)."""
    ver_file = ROOT / "codigo" / "version.py"
    if ver_file.exists():
        txt = ver_file.read_text(encoding="utf-8", errors="replace")
        m = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', txt)
        if m:
            return m.group(1).strip().lstrip("v")
    return "1.0.0"


def _embutir_tesseract_portatil(dist_folder: Path) -> bool:
    """Copia binários essenciais do Tesseract local para dist/OCR_Documentos/tesseract/."""
    sys.path.insert(0, str(ROOT))
    try:
        from codigo.tesseract_config import find_tesseract
        cmd, tessdata_src = find_tesseract()
    except Exception:
        cmd, tessdata_src = None, None

    if not cmd or not os.path.exists(cmd):
        print("[AVISO] Tesseract nao encontrado na maquina atual; o script 0_INSTALAR_DEPENDENCIAS.bat instalara no destino.")
        return False

    src_dir = Path(cmd).parent
    dest_dir = dist_folder / "tesseract"
    dest_tessdata = dest_dir / "tessdata"
    dest_tessdata.mkdir(parents=True, exist_ok=True)

    copiados = 0
    for item in src_dir.iterdir():
        if item.is_file() and (item.name.lower() == "tesseract.exe" or item.suffix.lower() == ".dll"):
            shutil.copy2(str(item), str(dest_dir / item.name))
            copiados += 1

    modelos_essenciais = ("por.traineddata", "eng.traineddata", "osd.traineddata")
    if tessdata_src and os.path.isdir(tessdata_src):
        for m_name in modelos_essenciais:
            m_src = Path(tessdata_src) / m_name
            if m_src.exists():
                shutil.copy2(str(m_src), str(dest_tessdata / m_name))

    print(f"[OK] Motor Tesseract portatil embutido ({copiados} binarios + idiomas por/eng/osd).")
    return True


def _criar_scripts_launcher(dist_folder: Path, versao: str) -> None:
    """Cria scripts .bat numerados (instalador para PC limpo, diagnóstico e inicialização)."""
    src_install = ROOT / "install_dependencies.bat"
    bat_install = dist_folder / "0_INSTALAR_DEPENDENCIAS.bat"
    if src_install.exists():
        shutil.copy2(str(src_install), str(bat_install))

    bat_diag = dist_folder / "1_DIAGNOSTICO_AMBIENTE.bat"
    bat_diag_conteudo = (
        "@echo off\r\n"
        "chcp 65001 >nul\r\n"
        "cd /d \"%~dp0\"\r\n"
        "echo =====================================================================\r\n"
        f"echo        DIAGNOSTICO DE AMBIENTE - SISTEMA OCR DOCUMENTOS v{versao}        \r\n"
        "echo =====================================================================\r\n"
        "echo.\r\n"
        "if exist \"OCR_Documentos.exe\" (\r\n"
        "    echo [OK] Executavel autonomo encontrado: OCR_Documentos.exe ^(Python embutido^)\r\n"
        ") else (\r\n"
        "    echo [ERRO] OCR_Documentos.exe nao encontrado! Execute 0_INSTALAR_DEPENDENCIAS.bat\r\n"
        ")\r\n"
        "if exist \"%SystemRoot%\\System32\\vcruntime140.dll\" (\r\n"
        "    echo [OK] Microsoft Visual C++ Runtime detectado no Windows.\r\n"
        ") else (\r\n"
        "    echo [AVISO] VC++ Runtime ausente. Rode '0_INSTALAR_DEPENDENCIAS.bat' para instalar.\r\n"
        ")\r\n"
        "if exist \"tesseract\\tesseract.exe\" (\r\n"
        "    echo [OK] Motor OCR portatil embutido encontrado ^(zero instalacao necessaria^).\r\n"
        "    \"tesseract\\tesseract.exe\" --version | findstr /i \"tesseract\"\r\n"
        ") else (\r\n"
        "    where tesseract >nul 2>&1 && echo [OK] Tesseract encontrado no PATH do Windows. || echo [AVISO] Tesseract nao detectado ^(rode 0_INSTALAR_DEPENDENCIAS.bat^).\r\n"
        ")\r\n"
        "echo.\r\n"
        "echo Verificando IA Local opcional ^(Ollama em 127.0.0.1:11434^)...\r\n"
        "curl -s -m 2 http://127.0.0.1:11434/api/tags >nul 2>&1\r\n"
        "if %errorlevel%==0 (\r\n"
        "    echo [OK] Ollama local detectado ONLINE! Recursos completos de Chat RAG e IA ativos.\r\n"
        ") else (\r\n"
        "    echo [INFO] Ollama local nao detectado. O sistema funcionara normalmente em Modo Base\r\n"
        "    echo        ^(OCR OpenCV + Classificacao Seletiva + Auditoria KIE + Busca Lexical^).\r\n"
        ")\r\n"
        "echo.\r\n"
        "echo =====================================================================\r\n"
        "echo Use '2_ABRIR_SISTEMA_OCR.bat' para iniciar ou '0_INSTALAR_DEPENDENCIAS.bat'\r\n"
        "echo caso este seja um computador recem-formatado.\r\n"
        "echo =====================================================================\r\n"
        "pause\r\n"
    )
    bat_diag.write_bytes(bat_diag_conteudo.encode("utf-8"))

    bat_run = dist_folder / "2_ABRIR_SISTEMA_OCR.bat"
    bat_run_conteudo = (
        "@echo off\r\n"
        "chcp 65001 >nul\r\n"
        "cd /d \"%~dp0\"\r\n"
        "if not exist \"%SystemRoot%\\System32\\vcruntime140.dll\" (\r\n"
        "    echo [AVISO] Preparando bibliotecas basicas do Windows na primeira execucao...\r\n"
        "    call \"%~dp00_INSTALAR_DEPENDENCIAS.bat\"\r\n"
        "    exit /b 0\r\n"
        ")\r\n"
        "if exist \"%~dp0OCR_Documentos.exe\" (\r\n"
        "    start \"\" \"%~dp0OCR_Documentos.exe\"\r\n"
        "    exit /b 0\r\n"
        ")\r\n"
        "if exist \"%~dp0.venv\\Scripts\\python.exe\" (\r\n"
        "    start \"\" \"%~dp0.venv\\Scripts\\python.exe\" \"%~dp0run_gui.py\"\r\n"
        "    exit /b 0\r\n"
        ")\r\n"
        "call \"%~dp00_INSTALAR_DEPENDENCIAS.bat\"\r\n"
    )
    bat_run.write_bytes(bat_run_conteudo.encode("utf-8"))


def build() -> bool:
    versao = _ler_versao_atual()
    print("=" * 68)
    print(f"[*] INICIANDO BUILD PORTATIL DO SISTEMA OCR DOCUMENTOS v{versao}")
    print("=" * 68)

    venv_python = ROOT / ".venv" / "Scripts" / "python.exe"
    if not venv_python.exists():
        venv_python = Path(sys.executable)

    spec_file = ROOT / "ocr.spec"
    if not spec_file.exists():
        print(f"[ERRO] Arquivo spec nao encontrado: {spec_file}")
        return False

    print(f"[INFO] Python selecionado: {venv_python}")
    print("[INFO] Executando PyInstaller...")

    cmd = [
        str(venv_python),
        "-m",
        "PyInstaller",
        str(spec_file),
        "--noconfirm",
        "--clean",
    ]

    try:
        subprocess.run(cmd, cwd=str(ROOT), check=True)
    except subprocess.CalledProcessError as e:
        print(f"[ERRO] Falha na compilacao com PyInstaller: {e}")
        return False

    dist_folder = ROOT / "dist" / "OCR_Documentos"
    exe_file = dist_folder / "OCR_Documentos.exe"
    if not exe_file.exists():
        print("[ERRO] Executavel nao gerado em dist/OCR_Documentos!")
        return False

    # 1. Pastas operacionais limpas
    imagens_dir = dist_folder / "imagens"
    resultados_dir = dist_folder / "resultados" / "textos_extraidos"
    imagens_dir.mkdir(parents=True, exist_ok=True)
    resultados_dir.mkdir(parents=True, exist_ok=True)

    # Remover eventual banco residual antigo na pasta dist
    for db_old in dist_folder.glob("*.db*"):
        try:
            db_old.unlink()
        except Exception:
            pass

    # 2. Copiar imagens de demonstração sintéticas (zero dados reais)
    origem_teste = ROOT / "imagens" / "documento_teste.png"
    if origem_teste.exists():
        shutil.copy2(str(origem_teste), str(imagens_dir / "documento_teste.png"))

    dataset_limpas = ROOT / "dataset" / "imagens"
    if dataset_limpas.exists():
        for arq_demo in sorted(dataset_limpas.glob("doc_01_*.jpg"))[:2]:
            shutil.copy2(str(arq_demo), str(imagens_dir / arq_demo.name))

    # 3. Embutir Tesseract Portátil
    tess_embutido = _embutir_tesseract_portatil(dist_folder)

    # 4. Gerar scripts .bat de instalação, diagnóstico e abertura
    _criar_scripts_launcher(dist_folder, versao)

    # 5. Guia rápido atualizado com versão dinâmica
    readme_dist = dist_folder / "LEIA-ME_COMO_USAR.txt"
    readme_content = f"""=====================================================================
                    SISTEMA OCR DOCUMENTOS v{versao} (PORTATIL)
      Extracao Optica, Classificacao Seletiva, KIE e Busca RAG
=====================================================================

FUNCIONA EM COMPUTADORES SEM PYTHON INSTALADO:
  - Sistema Operacional: Windows 10 ou Windows 11 (64-bit)
  - Python 3 e todas as bibliotecas ja estao embutidos no OCR_Documentos.exe!
  - Motor Tesseract OCR embutido: {"SIM (pasta ./tesseract)" if tess_embutido else "Instalado automaticamente por 0_INSTALAR_DEPENDENCIAS.bat"}

COMO USAR EM UM COMPUTADOR NOVO / RECEM-FORMATADO:
  1. Extraia TODO o conteudo do arquivo ZIP para uma pasta (ex.: Area de Trabalho).
  2. Clique duas vezes em '2_ABRIR_SISTEMA_OCR.bat' (ou 'OCR_Documentos.exe').
  3. Se o computador nao tiver nada instalado (nem bibliotecas C++ da Microsoft,
     nem Tesseract, ou se quiser instalar o Ollama), clique em:
       -> '0_INSTALAR_DEPENDENCIAS.bat'
  4. Para testar o ambiente antes de abrir, use '1_DIAGNOSTICO_AMBIENTE.bat'.
=====================================================================
"""
    readme_dist.write_text(readme_content, encoding="utf-8")

    # 6. Remover ZIPs antigos e gerar pacote ZIP nomeado dinamicamente pela versão atual
    for old_zip in (ROOT / "dist").glob("OCR_Documentos_Portatil_v*.zip"):
        try:
            old_zip.unlink()
        except Exception:
            pass

    zip_path = ROOT / "dist" / f"OCR_Documentos_Portatil_v{versao}.zip"
    print(f"[ZIP] Compactando distribuicao completa em: {zip_path.name}...")

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zipf:
        for file in dist_folder.rglob("*"):
            if file.is_file():
                arcname = file.relative_to(dist_folder.parent)
                zipf.write(file, arcname)

    zip_mb = zip_path.stat().st_size / (1024 * 1024)
    pasta_mb = sum(f.stat().st_size for f in dist_folder.rglob("*") if f.is_file()) / (1024 * 1024)

    print("\n" + "=" * 68)
    print(f"[SUCESSO] PACOTE PORTATIL v{versao} GERADO E PRONTO!")
    print("=" * 68)
    print(f"Pasta descompactada : {dist_folder} ({pasta_mb:.1f} MB)")
    print(f"Arquivo ZIP unico   : {zip_path} ({zip_mb:.1f} MB)")
    print("=" * 68)
    return True


if __name__ == "__main__":
    ok = build()
    sys.exit(0 if ok else 1)
