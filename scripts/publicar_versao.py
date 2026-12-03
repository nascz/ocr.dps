#!/usr/bin/env python3
"""
Utilitário para publicar novas versões de forma padronizada a cada commit.
Atualiza codigo/version.py (incrementando automaticamente o patch ex.: 1.3.1 -> 1.3.2
ou usando a versão informada), cria commit, tag vX.Y.Z e faz push para origin/main,
onde o GitHub Actions gera automaticamente OCR_Documentos_Portatil_vX.Y.Z.zip!

Uso:
  python scripts/publicar_versao.py "mensagem do commit"
  python scripts/publicar_versao.py 1.4.0 "nova funcionalidade"
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VER_FILE = ROOT / "codigo" / "version.py"


def ler_versao() -> str:
    txt = VER_FILE.read_text(encoding="utf-8")
    m = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', txt)
    if not m:
        raise RuntimeError("Não foi possível localizar __version__ em codigo/version.py")
    return m.group(1).strip().lstrip("v")


def proximo_patch(ver: str) -> str:
    partes = [int(x) for x in ver.split(".")]
    while len(partes) < 3:
        partes.append(0)
    partes[2] += 1
    return f"{partes[0]}.{partes[1]}.{partes[2]}"


def gravar_versao(nova_ver: str) -> None:
    txt = VER_FILE.read_text(encoding="utf-8")
    novo = re.sub(
        r'(__version__\s*=\s*["\'])([^"\']+)(["\'])',
        rf"\g<1>{nova_ver}\g<3>",
        txt,
        count=1,
    )
    VER_FILE.write_text(novo, encoding="utf-8")


def rodar(cmd: list[str]) -> None:
    subprocess.run(cmd, cwd=str(ROOT), check=True)


def main() -> int:
    args = sys.argv[1:]
    atual = ler_versao()

    if args and re.match(r"^v?\d+\.\d+\.\d+$", args[0]):
        nova = args[0].lstrip("v")
        msg = " ".join(args[1:]).strip() or f"release: v{nova}"
    else:
        nova = proximo_patch(atual)
        msg = " ".join(args).strip() or f"release: v{nova}"

    gravar_versao(nova)
    print(f"[OK] Versão atualizada em codigo/version.py: {atual} -> {nova}")
    print(f"[INFO] O pacote gerado terá o nome: OCR_Documentos_Portatil_v{nova}.zip")

    rodar(["git", "add", "-A"])
    rodar([
        "git",
        "-c", "user.name=nascz",
        "-c", "user.email=nascz@users.noreply.github.com",
        "commit",
        "-m", f"{msg} (v{nova})",
    ])
    rodar(["git", "tag", "-f", f"v{nova}"])
    rodar(["git", "push", "origin", "main"])
    rodar(["git", "push", "-f", "origin", f"v{nova}"])
    print(f"[SUCESSO] Commit e tag v{nova} enviados! O GitHub Actions gerará OCR_Documentos_Portatil_v{nova}.zip na aba Releases.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
