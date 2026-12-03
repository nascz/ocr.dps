"""
Sistema de auto-atualização híbrido (Git Pull direto + GitHub Releases / Main).
Permite sincronizar automaticamente instalações via Git a cada push em origin/main
e baixar pacotes de Release (.exe/.zip) em instalações distribuídas sem Git.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from typing import Dict, Optional, Tuple

try:
    from codigo.version import (
        __version__,
        GITHUB_API_URL,
        GITHUB_MAIN_ZIP_URL,
        GITHUB_RAW_VERSION_URL,
        GITHUB_RELEASES_URL,
    )
except Exception:
    from version import (  # type: ignore
        __version__,
        GITHUB_API_URL,
        GITHUB_MAIN_ZIP_URL,
        GITHUB_RAW_VERSION_URL,
        GITHUB_RELEASES_URL,
    )


def _repo_root() -> Optional[Path]:
    """Retorna a raiz do repositório Git caso a instalação seja um clone local."""
    if getattr(sys, "frozen", False):
        return None
    root = Path(__file__).resolve().parent.parent
    if (root / ".git").exists() and shutil.which("git"):
        return root
    return None


def _run_git(args: list[str], cwd: Path, timeout: int = 8) -> subprocess.CompletedProcess:
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        creationflags=creationflags,
    )


class UpdateChecker:
    """Verifica e gerencia atualizações do aplicativo (Git local ou GitHub Releases)."""

    def __init__(self):
        self.current_version = __version__
        self.latest_version = None
        self.download_url = None
        self.release_notes = None
        self.update_available = False

    def parse_version(self, version_str: str) -> Tuple[int, int, int]:
        """Converte string de versão em tupla para comparação."""
        if not version_str:
            return (0, 0, 0)
        version_str = str(version_str).strip().lstrip("v")
        m = re.match(r"^(\d+)\.(\d+)(?:\.(\d+))?", version_str)
        if not m:
            return (0, 0, 0)
        return (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0))

    def sync_git_if_repo(self, timeout: int = 6) -> Dict:
        """
        Em clones Git locais limpos na branch main, busca e aplica automaticamente
        novos commits enviados (git pull --ff-only origin main). Nunca lança exceção.
        """
        info = {"synced": False, "updated": False, "commits": 0, "reason": ""}
        root = _repo_root()
        if root is None:
            info["reason"] = "nao_git"
            return info

        try:
            br = _run_git(["rev-parse", "--abbrev-ref", "HEAD"], root, timeout=3)
            branch = br.stdout.strip()
            if br.returncode != 0 or branch != "main":
                info["reason"] = f"branch_{branch or 'desconhecida'}"
                return info

            st = _run_git(["status", "--porcelain", "--untracked-files=no"], root, timeout=4)
            if st.returncode != 0 or st.stdout.strip():
                info["reason"] = "alteracoes_locais"
                return info

            fe = _run_git(["fetch", "origin", "main", "--quiet"], root, timeout=timeout)
            if fe.returncode != 0:
                info["reason"] = "sem_rede_ou_origin"
                return info

            cnt_proc = _run_git(["rev-list", "HEAD..origin/main", "--count"], root, timeout=3)
            behind = int((cnt_proc.stdout or "0").strip() or "0")
            info["synced"] = True
            info["commits"] = behind
            if behind <= 0:
                info["reason"] = "em_dia"
                return info

            pl = _run_git(["pull", "--ff-only", "origin", "main"], root, timeout=timeout + 4)
            if pl.returncode == 0:
                info["updated"] = True
                info["reason"] = "atualizado"
            else:
                info["reason"] = "pull_recusado"
        except Exception as e:
            info["reason"] = f"erro: {e}"
        return info

    def _check_git_updates(self, timeout: int = 6) -> Optional[Dict]:
        """Checa se há commits novos em origin/main quando rodando a partir de clone Git."""
        root = _repo_root()
        if root is None:
            return None
        try:
            fe = _run_git(["fetch", "origin", "main", "--quiet"], root, timeout=timeout)
            if fe.returncode != 0:
                return None
            cnt_proc = _run_git(["rev-list", "HEAD..origin/main", "--count"], root, timeout=3)
            behind = int((cnt_proc.stdout or "0").strip() or "0")
            if behind <= 0:
                return None
            log_proc = _run_git(["log", "HEAD..origin/main", "--oneline", "-n", "5"], root, timeout=3)
            notas = (log_proc.stdout or "").strip() or f"{behind} novo(s) commit(s) em origin/main."
            head_proc = _run_git(["rev-parse", "--short", "origin/main"], root, timeout=3)
            short_sha = (head_proc.stdout or "").strip() or "main"
            latest_label = f"{self.current_version}+{behind} ({short_sha})"
            self.latest_version = latest_label
            self.download_url = "git://origin/main"
            self.release_notes = notas
            self.update_available = True
            return {
                "available": True,
                "current_version": self.current_version,
                "latest_version": latest_label,
                "download_url": "git://origin/main",
                "release_notes": notas,
                "error": None,
            }
        except Exception:
            return None

    def _check_raw_main_version(self, timeout: int = 5) -> Optional[Dict]:
        """Fallback quando ainda não há Releases criadas: lê codigo/version.py em main."""
        try:
            req = urllib.request.Request(
                GITHUB_RAW_VERSION_URL,
                headers={"User-Agent": "OCR_Documentos"},
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                txt = resp.read().decode("utf-8", errors="replace")
            m = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', txt)
            if not m:
                return None
            remote_ver = m.group(1).strip()
            avail = self.parse_version(remote_ver) > self.parse_version(self.current_version)
            self.latest_version = remote_ver
            self.download_url = GITHUB_MAIN_ZIP_URL
            self.release_notes = "Nova versão publicada na branch principal (main) do GitHub."
            self.update_available = avail
            return {
                "available": avail,
                "current_version": self.current_version,
                "latest_version": remote_ver,
                "download_url": GITHUB_MAIN_ZIP_URL,
                "release_notes": self.release_notes,
                "error": None,
            }
        except Exception:
            return None

    def check_for_updates(self, timeout: int = 5) -> Dict:
        """Verifica se há atualização disponível via Git (clone) ou GitHub Releases/main."""
        git_res = self._check_git_updates(timeout=timeout)
        if git_res is not None:
            return git_res

        result = {
            "available": False,
            "current_version": self.current_version,
            "latest_version": self.current_version,
            "download_url": None,
            "release_notes": None,
            "error": None,
        }

        try:
            req = urllib.request.Request(
                GITHUB_API_URL,
                headers={"User-Agent": "OCR_Documentos"},
            )
            with urllib.request.urlopen(req, timeout=timeout) as response:
                data = json.loads(response.read().decode("utf-8"))

                self.latest_version = data.get("tag_name", "").lstrip("v")
                self.release_notes = data.get("body") or "Sem notas de release"

                assets = data.get("assets", [])
                for asset in assets:
                    name = asset.get("name", "").lower()
                    if name.endswith(".exe") or name.endswith(".zip"):
                        self.download_url = asset.get("browser_download_url")
                        break

                if not self.download_url:
                    self.download_url = data.get("zipball_url") or GITHUB_MAIN_ZIP_URL

                current = self.parse_version(self.current_version)
                latest = self.parse_version(self.latest_version)
                self.update_available = latest > current

                result.update(
                    {
                        "available": self.update_available,
                        "latest_version": self.latest_version,
                        "download_url": self.download_url,
                        "release_notes": self.release_notes,
                    }
                )

        except urllib.error.HTTPError as e:
            if e.code == 404:
                raw_res = self._check_raw_main_version(timeout=timeout)
                if raw_res is not None:
                    return raw_res
                result["available"] = False
                result["error"] = None
            else:
                result["error"] = f"Erro HTTP {e.code}: {e.reason}"
        except urllib.error.URLError as e:
            result["error"] = f"Erro de conexão: {str(e)}"
        except json.JSONDecodeError as e:
            result["error"] = f"Erro ao processar resposta: {str(e)}"
        except Exception as e:
            result["error"] = f"Erro inesperado: {str(e)}"

        return result

    def open_releases_page(self):
        """Abre a página de releases no navegador."""
        webbrowser.open(GITHUB_RELEASES_URL)

    def download_update(self, download_url: str, save_path: Optional[str] = None) -> Optional[str]:
        """Baixa a atualização (ou valida fetch Git quando download_url == git://origin/main)."""
        if download_url == "git://origin/main":
            root = _repo_root()
            if root is None:
                return None
            fe = _run_git(["fetch", "origin", "main", "--quiet"], root, timeout=12)
            return "git://origin/main" if fe.returncode == 0 else None

        if not save_path:
            ext = ".exe" if str(download_url).lower().endswith(".exe") else ".zip"
            save_path = os.path.join(tempfile.gettempdir(), f"OCR_Update{ext}")

        try:
            urllib.request.urlretrieve(download_url, save_path)
            return save_path
        except Exception:
            return None

    def apply_update(self, update_file: str):
        """Aplica a atualização via git pull (em clone Git) ou executa instalador/abre ZIP."""
        try:
            if update_file == "git://origin/main":
                root = _repo_root()
                if root is not None:
                    _run_git(["pull", "--ff-only", "origin", "main"], root, timeout=20)
                return

            if update_file.endswith(".exe"):
                subprocess.Popen([update_file])
                sys.exit(0)
            elif update_file.endswith(".zip"):
                os.startfile(os.path.dirname(update_file))
        except Exception as e:
            print(f"Erro ao aplicar atualização: {e}")


def check_updates_simple() -> bool:
    """Função simples para checar se há atualizações."""
    checker = UpdateChecker()
    result = checker.check_for_updates()
    return result.get("available", False)
