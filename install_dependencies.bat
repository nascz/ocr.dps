@echo off
chcp 65001 >nul
cd /d "%~dp0"
title Instalador Automatico de Dependencias - OCR_Documentos

echo.
echo ============================================================================
echo   PREPARACAO E INSTALACAO DE DEPENDENCIAS - OCR_Documentos
echo ============================================================================
echo.

REM ----------------------------------------------------------------------------
REM MODO 1: Pacote Portatil Compilado (OCR_Documentos.exe presente - sem Python)
REM ----------------------------------------------------------------------------
if exist "OCR_Documentos.exe" (
    echo [MODO PORTATIL DETECTADO] O Python ja vem embutido em OCR_Documentos.exe!
    echo Nao e necessario instalar Python neste computador.
    echo.

    REM Verifica Microsoft Visual C++ Runtime (necessario em Windows recem-formatado)
    if not exist "%SystemRoot%\System32\vcruntime140.dll" (
        echo [AVISO] Biblioteca basica do Windows ^(VC++ Redistributable x64^) ausente.
        echo Baixando e instalando automaticamente da Microsoft...
        winget --version >nul 2>&1
        if %ERRORLEVEL% EQU 0 (
            winget install -e --id Microsoft.VCRedist.2015+.x64 --accept-package-agreements --accept-source-agreements
        ) else (
            powershell -NoProfile -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri 'https://aka.ms/vs/17/release/vc_redist.x64.exe' -OutFile '%TEMP%\vc_redist.x64.exe'"
            if exist "%TEMP%\vc_redist.x64.exe" (
                "%TEMP%\vc_redist.x64.exe" /install /quiet /norestart
                del /f /q "%TEMP%\vc_redist.x64.exe" >nul 2>&1
            )
        )
    ) else (
        echo [OK] Microsoft Visual C++ Runtime detectado no Windows.
    )

    if exist "tesseract\tesseract.exe" (
        echo [OK] Motor Tesseract OCR portatil ja embutido na pasta .\tesseract
    ) else (
        tesseract --version >nul 2>&1
        if %ERRORLEVEL% NEQ 0 (
            echo [AVISO] Tesseract OCR nao encontrado. Instalando via winget/download...
            winget --version >nul 2>&1
            if %ERRORLEVEL% EQU 0 (
                winget install -e --id UB-Mannheim.TesseractOCR --accept-package-agreements --accept-source-agreements
            ) else (
                powershell -NoProfile -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri 'https://github.com/UB-Mannheim/tesseract/releases/download/v5.4.0.20240606/tesseract-ocr-w64-setup-5.4.0.20240606.exe' -OutFile '%TEMP%\tesseract-setup.exe'"
                if exist "%TEMP%\tesseract-setup.exe" (
                    "%TEMP%\tesseract-setup.exe" /S /D=C:\Program Files\Tesseract-OCR
                    del /f /q "%TEMP%\tesseract-setup.exe" >nul 2>&1
                )
            )
        ) else (
            echo [OK] Tesseract OCR detectado no sistema.
        )
    )

    echo.
    echo [OPCIONAL] Deseja instalar/verificar tambem o Ollama para Chat IA Local? ^(S/N^)
    set /p inst_ollama="Resposta [N]: "
    if /i "%inst_ollama%"=="S" (
        ollama --version >nul 2>&1
        if %ERRORLEVEL% NEQ 0 (
            winget install -e --id Ollama.Ollama --accept-package-agreements --accept-source-agreements
        )
        echo Baixando modelos leves recomendados ^(qwen2.5:3b e nomic-embed-text^)...
        ollama pull qwen2.5:3b
        ollama pull nomic-embed-text
    )

    echo.
    echo ============================================================================
    echo  TUDO PRONTO! Iniciando o Sistema OCR...
    echo ============================================================================
    start "" "%~dp0OCR_Documentos.exe"
    exit /b 0
)

REM ----------------------------------------------------------------------------
REM MODO 2: Codigo-Fonte (instala Python 3.12 automaticamente se nao existir!)
REM ----------------------------------------------------------------------------
python --version >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [AVISO] Python nao encontrado neste computador!
    echo Instalando Python 3.12 automaticamente...
    winget --version >nul 2>&1
    if %ERRORLEVEL% EQU 0 (
        winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
    ) else (
        echo Baixando instalador oficial do Python 3.12.8 ^(64-bit^)...
        powershell -NoProfile -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.12.8/python-3.12.8-amd64.exe' -OutFile '%TEMP%\python-installer.exe'"
        if exist "%TEMP%\python-installer.exe" (
            "%TEMP%\python-installer.exe" /quiet InstallAllUsers=0 PrependPath=1 Include_test=0
            del /f /q "%TEMP%\python-installer.exe" >nul 2>&1
        )
    )
    set "PATH=%LOCALAPPDATA%\Programs\Python\Python312;%LOCALAPPDATA%\Programs\Python\Python312\Scripts;%ProgramFiles%\Python312;%ProgramFiles%\Python312\Scripts;%PATH%"
)

python --version >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
    echo [ERRO] Nao foi possivel localizar o Python apos a tentativa automatica.
    echo Feche e abra esta janela novamente ou instale em https://www.python.org ^(marcando Add Python to PATH^).
    pause
    exit /b 1
)

echo [OK] Python ativo:
python --version
echo.

if not exist ".venv\Scripts\python.exe" (
    echo Criando ambiente virtual isolado ^(.venv^)...
    python -m venv .venv
)

set "PY_CMD=.venv\Scripts\python.exe"
if not exist "%PY_CMD%" set "PY_CMD=python"

echo Passo 1/2: Instalando bibliotecas Python ^(requirements.txt^)...
"%PY_CMD%" -m pip install --upgrade pip -q
"%PY_CMD%" -m pip install -r requirements.txt
if %ERRORLEVEL% NEQ 0 (
    echo [ERRO] Falha ao instalar pacotes Python. Verifique sua conexao com a internet.
    pause
    exit /b 1
)

echo.
echo Passo 2/2: Verificando Tesseract OCR...
if exist "C:\Program Files\Tesseract-OCR\tesseract.exe" (
    echo [OK] Tesseract OCR encontrado em C:\Program Files\Tesseract-OCR
) else (
    tesseract --version >nul 2>&1
    if %ERRORLEVEL% EQU 0 (
        echo [OK] Tesseract OCR encontrado no PATH.
    ) else (
        echo Instalando Tesseract OCR automaticamente...
        winget --version >nul 2>&1
        if %ERRORLEVEL% EQU 0 (
            winget install -e --id UB-Mannheim.TesseractOCR --accept-package-agreements --accept-source-agreements
        ) else (
            powershell -NoProfile -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -Uri 'https://github.com/UB-Mannheim/tesseract/releases/download/v5.4.0.20240606/tesseract-ocr-w64-setup-5.4.0.20240606.exe' -OutFile '%TEMP%\tesseract-setup.exe'"
            if exist "%TEMP%\tesseract-setup.exe" (
                "%TEMP%\tesseract-setup.exe" /S /D=C:\Program Files\Tesseract-OCR
                del /f /q "%TEMP%\tesseract-setup.exe" >nul 2>&1
            )
        )
    )
)

echo.
echo ============================================================================
echo  SUCESSO! Ambiente pronto. Iniciando o Sistema OCR...
echo ============================================================================
start "" "%PY_CMD%" run_gui.py
pause
