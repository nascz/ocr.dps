#!/usr/bin/env python3
"""
Script Automatizado de Build & Empacotamento Portátil (Self-Contained).

Gera:
1. Pasta de distribuição completa: dist/OCR_Documentos/
   - OCR_Documentos.exe + dependências Python enxutas
   - tesseract/ portátil embutido (tesseract.exe + DLLs + por/eng/osd.traineddata)
   - 1_DIAGNOSTICO_AMBIENTE.bat e 2_ABRIR_SISTEMA_OCR.bat
   - imagens/ com exemplos prontos para demonstração
   - resultados/textos_extraidos/
2. Pacote ZIP único pronto para outro PC: dist/OCR_Documentos_Portatil_v1.1.zip
"""

import os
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


def _embutir_tesseract_portatil(dist_folder: Path) -> bool:
    """Copia binários essenciais do Tesseract local para dist/OCR_Documentos/tesseract/."""
    sys.path.insert(0, str(ROOT))
    try:
        from codigo.tesseract_config import find_tesseract
        cmd, tessdata_src = find_tesseract()
    except Exception:
        cmd, tessdata_src = None, None

    if not cmd or not os.path.exists(cmd):
        print("[AVISO] Tesseract nao encontrado na maquina atual; o pacote exigira Tesseract instalado no destino.")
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


def _criar_scripts_launcher(dist_folder: Path) -> None:
    """Cria scripts .bat numerados para diagnóstico rápido e abertura sem complicação."""
    bat_diag = dist_folder / "1_DIAGNOSTICO_AMBIENTE.bat"
    bat_diag_conteudo = (
        "@echo off\r\n"
        "chcp 65001 >nul\r\n"
        "cd /d \"%~dp0\"\r\n"
        "echo =====================================================================\r\n"
        "echo        DIAGNOSTICO DE AMBIENTE - SISTEMA OCR DOCUMENTOS v1.1         \r\n"
        "echo =====================================================================\r\n"
        "echo.\r\n"
        "if exist \"OCR_Documentos.exe\" (\r\n"
        "    echo [OK] Executavel principal encontrado: OCR_Documentos.exe\r\n"
        ") else (\r\n"
        "    echo [ERRO] OCR_Documentos.exe nao encontrado nesta pasta!\r\n"
        ")\r\n"
        "if exist \"tesseract\\tesseract.exe\" (\r\n"
        "    echo [OK] Motor OCR portatil embutido encontrado (zero instalacao necessaria).\r\n"
        "    \"tesseract\\tesseract.exe\" --version | findstr /i \"tesseract\"\r\n"
        ") else (\r\n"
        "    where tesseract >nul 2>&1 && echo [OK] Tesseract encontrado no PATH do Windows. || echo [AVISO] Tesseract nao detectado.\r\n"
        ")\r\n"
        "echo.\r\n"
        "echo Verificando IA Local opcional (Ollama em 127.0.0.1:11434)...\r\n"
        "curl -s -m 2 http://127.0.0.1:11434/api/tags >nul 2>&1\r\n"
        "if %errorlevel%==0 (\r\n"
        "    echo [OK] Ollama local detectado ONLINE! Recursos completos de Chat RAG e IA ativos.\r\n"
        ") else (\r\n"
        "    echo [INFO] Ollama local nao detectado. O sistema funcionara normalmente em Modo Base\r\n"
        "    echo        ^(OCR OpenCV + 32 Classes + Auditoria KIE Deterministica + Busca Lexical^).\r\n"
        ")\r\n"
        "echo.\r\n"
        "echo =====================================================================\r\n"
        "echo Configuracao minima atendida! Use '2_ABRIR_SISTEMA_OCR.bat' para iniciar.\r\n"
        "echo =====================================================================\r\n"
        "pause\r\n"
    )
    bat_diag.write_bytes(bat_diag_conteudo.encode("utf-8"))

    bat_run = dist_folder / "2_ABRIR_SISTEMA_OCR.bat"
    bat_run_conteudo = (
        "@echo off\r\n"
        "cd /d \"%~dp0\"\r\n"
        "start \"\" \"%~dp0OCR_Documentos.exe\"\r\n"
    )
    bat_run.write_bytes(bat_run_conteudo.encode("utf-8"))


def build() -> bool:
    print("=" * 68)
    print("[*] INICIANDO BUILD PORTATIL DO SISTEMA OCR DOCUMENTOS v1.1")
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

    # 2. Copiar imagens de demonstração (sem dados reais pessoais)
    origem_teste = ROOT / "imagens" / "documento_teste.png"
    if origem_teste.exists():
        shutil.copy2(str(origem_teste), str(imagens_dir / "documento_teste.png"))

    dataset_limpas = ROOT / "dataset" / "imagens"
    if dataset_limpas.exists():
        for arq_demo in sorted(dataset_limpas.glob("doc_01_*.jpg"))[:2]:
            shutil.copy2(str(arq_demo), str(imagens_dir / arq_demo.name))

    # 3. Embutir Tesseract Portátil
    tess_embutido = _embutir_tesseract_portatil(dist_folder)

    # 4. Gerar scripts .bat de diagnóstico e abertura
    _criar_scripts_launcher(dist_folder)

    # 5. Guia rápido atualizado
    readme_dist = dist_folder / "LEIA-ME_COMO_USAR.txt"
    readme_content = f"""=====================================================================
                    SISTEMA OCR DOCUMENTOS v1.1 (PORTATIL)
      Extracao Optica, Classificacao Multiclasse, KIE e Busca RAG
=====================================================================

REQUISITOS MINIMOS PARA RODAR EM OUTRO COMPUTADOR:
  - Sistema Operacional: Windows 10 ou Windows 11 (64-bit)
  - Memoria RAM: 4 GB (8 GB recomendado se usar IA local Ollama)
  - Instalacoes obrigatorias: NENHUMA!
    * Python embutido: SIM
    * Motor Tesseract OCR embutido: {"SIM (pasta ./tesseract)" if tess_embutido else "Instalar separadamente"}

COMO INICIAR (EM 2 PASSOS):
  1. Extraia TODO o conteudo do arquivo ZIP para uma pasta qualquer (ex.: Area de Trabalho).
  2. Clique duas vezes em '2_ABRIR_SISTEMA_OCR.bat' (ou direto em 'OCR_Documentos.exe').
     - Se quiser testar o ambiente antes, rode '1_DIAGNOSTICO_AMBIENTE.bat'.

FUNCIONAMENTO EM COMPUTADORES SEM IA (MODO BASE AUTOMATICO):
  Mesmo sem placa de video e sem instalar Ollama, o programa executa 100% localmente:
  - Pre-analise optica OpenCV (nitidez, perspectiva, sombra, auto-rotacao 0/90/180/270)
  - Extracao OCR em Portugues e Ingles
  - Classificacao automatica em 32 tipos de documentos (Escolares, Civis, Fiscais, Saude)
  - Ficha Estruturada KIE com validacao de CPF e auditoria de datas invalidas
  - Detector de Duplicidade no acervo e Busca Lexical/IDF nos documentos

COMO ATIVAR O CHAT COM IA LOCAL (OPCIONAL):
  - Instale o Ollama (https://ollama.com) e rode no terminal:
      ollama pull qwen2.5:3b
      ollama pull nomic-embed-text
  - O Sistema OCR detectara o Ollama automaticamente na abertura!
=====================================================================
"""
    readme_dist.write_text(readme_content, encoding="utf-8")

    # 6. Gerar pacote ZIP portátil
    zip_path = ROOT / "dist" / "OCR_Documentos_Portatil_v1.1.zip"
    if zip_path.exists():
        zip_path.unlink()
    print(f"[ZIP] Compactando distribuicao completa em: {zip_path.name}...")

    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zipf:
        for file in dist_folder.rglob("*"):
            if file.is_file():
                arcname = file.relative_to(dist_folder.parent)
                zipf.write(file, arcname)

    zip_mb = zip_path.stat().st_size / (1024 * 1024)
    pasta_mb = sum(f.stat().st_size for f in dist_folder.rglob("*") if f.is_file()) / (1024 * 1024)

    print("\n" + "=" * 68)
    print("[SUCESSO] PACOTE PORTATIL GERADO E PRONTO PARA OUTRO COMPUTADOR!")
    print("=" * 68)
    print(f"Pasta descompactada : {dist_folder} ({pasta_mb:.1f} MB)")
    print(f"Arquivo ZIP unico   : {zip_path} ({zip_mb:.1f} MB)")
    print("=" * 68)
    return True


if __name__ == "__main__":
    ok = build()
    sys.exit(0 if ok else 1)
