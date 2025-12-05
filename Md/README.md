# OCR Documentos — How to Run

Quick notes to run this project on Windows:

## 🎯 Versão Recomendada: GUI Moderna

```pwsh
cd cdigo
python .\gui_ocr.py
```

## 📋 Versão Terminal (Alternativa)

```pwsh
python .\main.py
```

Ou diretamente da pasta `cdigo`:

```pwsh
cd cdigo
python .\main.py
```

## ⚙️ Requisitos

- **Tesseract OCR** instalado: https://github.com/tesseract-ocr/tesseract
- **Python 3.13+** com as dependências em `requirements.txt`

## 🔧 Troubleshooting

Se Tesseract não for detectado automaticamente:
- Adicione a pasta do Tesseract ao PATH do Windows, ou
- Configure manualmente em `cdigo/tesseract_config.py`

## 📦 Instalação de Dependências

```pwsh
pip install -r requirements.txt
```

## 🌟 Recursos

- ✅ Extração de texto OCR com suporte a português
- 📸 Processamento em lote de múltiplas imagens
- 📊 Relatórios e estatísticas
- 💾 Exportação para CSV
- 🎨 Interface moderna com tema escuro cozy
