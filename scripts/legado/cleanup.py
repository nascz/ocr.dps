#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Script de limpeza automatica do projeto OCR_Documentos.

Executa:
1. Remove arquivos .md duplicados
2. Remove codigo Python nao usado
3. Organiza estrutura de pastas
4. Cria backup de arquivos historicos
"""

import os
import shutil
from pathlib import Path

# Cores para output
class Color:
    HEADER = '\033[95m'
    BLUE = '\033[94m'
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    END = '\033[0m'
    BOLD = '\033[1m'


def print_step(msg):
    print(f"\n{Color.BOLD}{Color.CYAN}[{msg}]{Color.END}")


def print_success(msg):
    print(f"  {Color.GREEN}[OK]{Color.END} {msg}")


def print_warning(msg):
    print(f"  {Color.YELLOW}[AVISO]{Color.END} {msg}")


def print_error(msg):
    print(f"  {Color.RED}[ERRO]{Color.END} {msg}")


def cleanup():
    """Executa limpeza completa"""
    
    print(f"\n{Color.BOLD}{Color.HEADER}")
    print("╔════════════════════════════════════════════════════════╗")
    print("║     LIMPEZA DE PROJETO OCR_DOCUMENTOS                 ║")
    print("╚════════════════════════════════════════════════════════╝")
    print(f"{Color.END}")
    
    root = Path(__file__).parent
    
    # 1. Deletar MD duplicados
    print_step("1. Removendo markdown duplicados...")
    
    md_deletes = [
        "README_MODULAR.md",
        "SISTEMA_ATUALIZACAO.md",
        "SOLUCAO_DISTRIBUICAO.md",
    ]
    
    for name in md_deletes:
        path = root / name
        if path.exists():
            path.unlink()
            print_success(f"Deletado: {name}")
        else:
            print_warning(f"Não encontrado: {name}")
    
    # 2. Deletar código não usado
    print_step("2. Removendo código Python não usado...")
    
    py_deletes = [
        "codigo/llm_local.py",
        "codigo/processador_dados.py",
    ]
    
    for name in py_deletes:
        path = root / name
        if path.exists():
            path.unlink()
            print_success(f"Deletado: {name}")
        else:
            print_warning(f"Não encontrado: {name}")
    
    # 3. Criar pasta de arquivo
    print_step("3. Criando /docs/archive/...")
    
    archive_dir = root / "docs" / "archive"
    archive_dir.mkdir(parents=True, exist_ok=True)
    print_success(f"Diretório criado: {archive_dir}")
    
    # 4. Mover arquivos históricos
    print_step("4. Arquivando documentos históricos...")
    
    md_archives = [
        "REFACTOR.md",
        "CONFIGURAR_UPDATE.md",
        "GUIA_OLLAMA.md",
        "STATUS_PROJETO.md",
    ]
    
    for name in md_archives:
        src = root / name
        dst = archive_dir / name
        if src.exists():
            shutil.move(str(src), str(dst))
            print_success(f"Arquivado: {name}")
        else:
            print_warning(f"Não encontrado: {name}")
    
    # 5. Arquivar main.py
    print_step("5. Arquivando código legado...")
    
    main_py_src = root / "codigo" / "main.py"
    main_py_dst = archive_dir / "main_cli.py"
    if main_py_src.exists():
        shutil.copy(str(main_py_src), str(main_py_dst))
        print_success("Copiado: codigo/main.py → docs/archive/main_cli.py")
    
    # 6. Criar README para archive
    print_step("6. Criando README para arquivos historicos...")
    
    archive_readme = archive_dir / "README.md"
    readme_content = """# Arquivos Historicos

Esta pasta contem documentacao e codigo antigo que nao esta mais em uso ativo.

## Documentacao Arquivada

- REFACTOR.md - Notas de refatoracao antiga
- CONFIGURAR_UPDATE.md - Sistema automatico de update (descontinuado)
- GUIA_OLLAMA.md - Guia para Ollama LLM local (nao integrado)
- STATUS_PROJETO.md - Status antigo (consolidado em README_VISAO_GERAL.md)

## Codigo Arquivado

- main_cli.py - Interface de linha de comando (descontinuada em favor da GUI)

# Como Usar

Se precisar recuperar algo daqui:

```bash
# Copiar um arquivo de volta
cp archive/REFACTOR.md ../
```

Estes arquivos sao mantidos apenas para referencia historica.
"""
    with open(archive_readme, 'w', encoding='utf-8') as f:
        f.write(readme_content)
    print_success("Criado: docs/archive/README.md")
    
    # 7. Limpeza de build artefatos (opcional)
    print_step("7. Status de diretórios intermediários...")
    
    build_dir = root / "build"
    if build_dir.exists():
        print_warning("Diretório 'build/' permanece (PyInstaller artefatos)")
        print_warning("  → Para remover manualmente: rm -rf build/")
    
    dist_dir = root / "dist"
    if dist_dir.exists():
        print_warning("Diretório 'dist/' permanece (backup do exe)")
        print_warning("  → Para remover manualmente: rm -rf dist/")
    
    # Resumo final
    print(f"\n{Color.BOLD}{Color.GREEN}")
    print("╔════════════════════════════════════════════════════════╗")
    print("║              LIMPEZA COMPLETA!                         ║")
    print("╚════════════════════════════════════════════════════════╝")
    print(f"{Color.END}")
    
    print(f"""
{Color.BOLD}Arquivos Deletados:{Color.END}
  - README_MODULAR.md
  - SISTEMA_ATUALIZACAO.md
  - SOLUCAO_DISTRIBUICAO.md
  - llm_local.py
  - processador_dados.py

{Color.BOLD}Arquivos Arquivados:{Color.END}
  - docs/archive/REFACTOR.md
  - docs/archive/CONFIGURAR_UPDATE.md
  - docs/archive/GUIA_OLLAMA.md
  - docs/archive/STATUS_PROJETO.md
  - docs/archive/main_cli.py

{Color.BOLD}Estrutura Mantida:{Color.END}
  + README.md (principal)
  + README_VISAO_GERAL.md
  + MEMORIA_CONVERSA.md
  + USAR_MEMORIA_CONVERSA.md
  + INDICE_FLUXOGRAMAS.md
  + DISTRIBUIR.md
  + ARCHITECTURE.md
  + Toda a pasta codigo/ (limpa)
  + Todos os testes

{Color.BOLD}Proximas Acoes:{Color.END}
  1. Fazer commit: git add -A && git commit -m "chore: cleanup"
  2. Revisar: git log --name-status -n 1
  3. Push: git push
""")


if __name__ == "__main__":
    try:
        cleanup()
        print(f"\n{Color.GREEN}[OK] Script executado com sucesso!{Color.END}\n")
    except Exception as e:
        print(f"\n{Color.RED}[ERRO] Erro durante limpeza: {e}{Color.END}\n")
        exit(1)
