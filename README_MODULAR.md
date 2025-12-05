Resumo das alterações de modularização e uso

Arquivos principais modificados
- `cdigo/theme.py`: paleta e helper de theme
- `cdigo/image_selector.py`: widget que lista e seleciona imagens
- `cdigo/processing_panel.py`: painel que exibe resultado e processa imagens
- `cdigo/history.py`: gerencia histórico e exportação para CSV
- `cdigo/config.py`: persistência de configurações (salva em %APPDATA%/OCR_Documentos/config.json no Windows)

Como executar
1. Ative seu virtualenv.
2. Inicie a GUI a partir da pasta `cdigo`:
```powershell
cd cdigo
<venv_path>\Scripts\python.exe gui_ocr.py
```

Onde os arquivos são salvos
- Resultados (arquivos `*_texto.txt` e `historico_documentos.csv`) são salvos na pasta `Resultados` atual mostrada na aba Processar.
- O CSV de exportação padrão é `exportacao_documentos.csv` dentro da pasta de resultados, ou você pode usar `Exportar Para...` na aba Relatório para escolher outra pasta.

Persistência de caminhos
- As pastas escolhidas são salvas em `%APPDATA%/OCR_Documentos/config.json` no Windows (ou `~/.config/OCR_Documentos/config.json` em Unix).
- Se não for possível escrever em APPDATA, o config é salvo em `<repo>/.ocr_config.json`.

Notas
- Ao criar o EXE, o comportamento de leitura/escrita do config usará `%APPDATA%` por padrão, então o EXE e a execução via `python gui_ocr.py` compartilharão a mesma configuração.
