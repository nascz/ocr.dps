# 📦 Guia de Distribuição - OCR_Documentos

Este documento explica como distribuir e instalar o OCR_Documentos em outra máquina.

---

## ⚡ Instalação Rápida (Recomendado)

### Opção 1: Script Automático (Easiest)

Se a outra máquina tem Windows:

1. **Baixe o arquivo completo** `OCR_Documentos.zip` contendo:
   - `OCR_Documentos.exe`
   - `install_dependencies.bat`
   - `requirements.txt`
   - Todos os arquivos `.md` de documentação

2. **Extraia para um diretório**, ex: `C:\OCR_Documentos\`

3. **Clique 2x em `install_dependencies.bat`**
   - O script vai instalar tudo automaticamente
   - Pode levar 5-10 minutos (inclui download do Tesseract)

4. **Pronto!** Execute `OCR_Documentos.exe`

---

## 🛠️ Instalação Manual

### Pré-requisitos

- **Windows 7+** (testado em Windows 10/11)
- **Internet** (para baixar dependências)
- **1 GB de espaço livre** em disco

### Passo 1: Instalar Python

1. Baixe Python 3.10+ em: https://www.python.org/downloads/
2. Execute o instalador
3. **IMPORTANTE:** Marque ☑️ "Add Python to PATH"
4. Clique "Install Now"
5. Aguarde a instalação (2-3 minutos)

**Validar instalação:**
```cmd
python --version
```

Deve mostrar versão 3.10 ou maior.

---

### Passo 2: Instalar Dependências Python

1. Abra `Command Prompt` (Win+R → `cmd` → Enter)
2. Navegue para a pasta do programa:
   ```cmd
   cd C:\OCR_Documentos
   ```

3. Instale os pacotes:
   ```cmd
   pip install -r requirements.txt
   ```

Espera-se que mostre:
```
Successfully installed customtkinter-5.2.2 pytesseract-0.3.12 ...
```

---

### Passo 3: Instalar Tesseract OCR

O **Tesseract é obrigatório** - é o motor de OCR que extrai texto das imagens.

#### Opção A: Instalação Automática

```cmd
powershell -Command "& {[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; (New-Object System.Net.WebClient).DownloadFile('https://github.com/UB-Mannheim/tesseract/releases/download/v5.4.1/tesseract-ocr-w64-setup-v5.4.1.exe', 'tesseract-installer.exe'); & '.\tesseract-installer.exe'}"
```

Ou...

#### Opção B: Download Manual

1. Acesse: https://github.com/UB-Mannheim/tesseract/wiki
2. Baixe: `tesseract-ocr-w64-setup-v5.x.exe` (a mais recente)
3. Execute e instale em: **`C:\Program Files\Tesseract-OCR`**
4. Deixe a opção de "Additional script data" marcada

**Validar instalação:**
```cmd
tesseract --version
```

Deve mostrar versão 5.x.

---

### Passo 4: Testar o Programa

```cmd
python -c "import customtkinter; import cv2; import pytesseract; print('✅ Tudo OK!')"
```

Agora execute:
```cmd
OCR_Documentos.exe
```

A janela do programa deve abrir.

---

## 🔧 Troubleshooting

### ❌ "Python não foi reconhecido"
**Solução:** Python não está no PATH
1. Reinstale Python 3.10+ marcando "Add Python to PATH"
2. Reinicie o `cmd`

### ❌ "ModuleNotFoundError: No module named 'customtkinter'"
**Solução:** Dependências não foram instaladas
```cmd
pip install -r requirements.txt --force-reinstall
```

### ❌ "Tesseract não foi detectado"
**Solução:** Tesseract não está instalado ou em caminho errado
1. Verifique se está em: `C:\Program Files\Tesseract-OCR\tesseract.exe`
2. Se não: instale seguindo Passo 3 acima
3. Se instalou em outro local:
   - Abra `Command Prompt`
   - `setx TESSDATA_PREFIX "C:\Caminho\Para\tesseract\tessdata"`
   - Reinicie

### ❌ "ImportError: DLL load failed"
**Solução:** OpenCV precisa de Visual C++ Runtime
1. Baixe: https://support.microsoft.com/en-us/help/2977003
2. Instale: `vc_redist.x64.exe`
3. Reinicie

---

## 📋 O que está Incluído

```
OCR_Documentos/
├── OCR_Documentos.exe          # Programa pronto para usar
├── install_dependencies.bat    # Script de instalação automática
├── requirements.txt            # Lista de dependências Python
├── README.md                   # Documentação principal
├── README_MODULAR.md           # Documentação técnica
├── START_HERE.txt              # Guia de início rápido
└── DISTRIBUIR.md              # Este arquivo
```

---

## 💾 Estrutura de Arquivos (Após Usar)

Ao usar o programa, serão criados:

```
OCR_Documentos/
├── imagens/                    # Pasta para suas imagens (vc precisa criar)
├── resultados/
│   ├── textos_extraidos/       # Textos extraídos (automático)
│   └── historico_documentos.csv# Log de processamentos (automático)
└── .ocr_config.json           # Configurações salvas (automático)
```

---

## 🚀 Uso Rápido

1. **Coloque imagens** na pasta `imagens/`
2. **Execute `OCR_Documentos.exe`**
3. **Aba "Processar":** Selecione imagens e clique "Processar"
4. **Aba "Resultados":** Veja os textos extraídos
5. **Aba "Teste":** Teste com imagens de exemplo

---

## 📞 Suporte Técnico

Se algo não funcionar:

1. **Verifique requisitos:**
   ```cmd
   python --version
   tesseract --version
   pip show customtkinter | findstr Version
   ```

2. **Teste isoladamente:**
   ```cmd
   python -c "import pytesseract; print(pytesseract.pytesseract.tesseract_cmd)"
   ```

3. **Reinstale tudo:**
   ```cmd
   pip install -r requirements.txt --force-reinstall
   tesseract-ocr-w64-setup-v5.4.1.exe /S /D=C:\Program Files\Tesseract-OCR
   ```

---

## 📊 Requisitos Mínimos

| Componente | Mínimo | Recomendado |
|-----------|--------|------------|
| Windows | 7 SP1 | 10/11 |
| Python | 3.10 | 3.13 |
| RAM | 2 GB | 4+ GB |
| Disco | 500 MB | 1+ GB |
| Tesseract | 5.0 | 5.4.1 |

---

## 🎯 Próximos Passos

Após a instalação funcionar:

1. **Teste com suas imagens**
   - Coloque em `imagens/`
   - Processe na aba "Processar"

2. **Configure se necessário**
   - A configuração é salva automaticamente
   - Pastas padrão podem ser alteradas na aba "Processar" → "Selecionar Pasta"

3. **Exporte resultados**
   - Clique "Exportar CSV" para gerar relatório
   - O arquivo é salvo em `resultados/`

---

## ✅ Checklist de Instalação

- [ ] Python 3.10+ instalado e no PATH
- [ ] Pacotes Python instalados (`pip install -r requirements.txt`)
- [ ] Tesseract instalado em `C:\Program Files\Tesseract-OCR`
- [ ] `tesseract --version` retorna versão 5.x
- [ ] `python -c "import customtkinter"` sem erros
- [ ] Pasta `imagens/` existe
- [ ] `OCR_Documentos.exe` abre e mostra a GUI

---

**Versão:** 1.0  
**Data:** Dezembro 2025  
**Status:** Pronto para distribuição
