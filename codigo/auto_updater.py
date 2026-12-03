"""
Sistema de auto-atualização híbrido (Git Pull direto + GitHub Releases / Main).
Permite detectar novas versões automaticamente na abertura (mesmo enquanto o GitHub
Actions compila a Release), baixar com streaming e aplicar pacotes portáteis (.zip/.exe)
preservando integralmente banco SQLite, pastas e configurações locais.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import webbrowser
import zipfile
from pathlib import Path
from typing import Callable, Dict, Optional, Tuple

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


def _app_install_dir() -> Path:
    """Retorna o diretório raiz onde o aplicativo está instalado (portátil .exe ou código-fonte)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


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
    """Verifica, baixa e aplica atualizações do aplicativo (Git local ou GitHub Releases)."""

    def __init__(self):
        self.current_version = __version__
        self.latest_version: Optional[str] = None
        self.download_url: Optional[str] = None
        self.release_notes: Optional[str] = None
        self.update_available: bool = False
        self.building_release: bool = False

    def parse_version(self, version_str: str) -> Tuple[int, int, int]:
        """Converte string de versão em tupla numérica para comparação semântica."""
        if not version_str:
            return (0, 0, 0)
        version_str = str(version_str).strip().lstrip("vV")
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
            # Tenta ler a versão exata em origin/main:codigo/version.py
            ver_proc = _run_git(["show", "origin/main:codigo/version.py"], root, timeout=3)
            m = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', ver_proc.stdout or "")
            latest_label = m.group(1).strip() if m else f"{self.current_version}+{behind} ({short_sha})"

            self.latest_version = latest_label
            self.download_url = "git://origin/main"
            self.release_notes = notas
            self.update_available = True
            self.building_release = False
            return {
                "available": True,
                "building_release": False,
                "current_version": self.current_version,
                "latest_version": latest_label,
                "download_url": "git://origin/main",
                "release_notes": notas,
                "error": None,
            }
        except Exception:
            return None

    def _fetch_raw_main_version(self, timeout: int = 5) -> Optional[str]:
        """Lê __version__ direto de main no GitHub furando cache de CDN."""
        try:
            sep = "&" if "?" in GITHUB_RAW_VERSION_URL else "?"
            bust_url = f"{GITHUB_RAW_VERSION_URL}{sep}_ts={int(time.time())}"
            req = urllib.request.Request(
                bust_url,
                headers={
                    "User-Agent": "OCR_Documentos-Updater",
                    "Cache-Control": "no-cache, no-store, must-revalidate",
                    "Pragma": "no-cache",
                },
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                txt = resp.read().decode("utf-8", errors="replace")
            m = re.search(r'__version__\s*=\s*["\']([^"\']+)["\']', txt)
            return m.group(1).strip() if m else None
        except Exception:
            return None

    def _check_raw_main_version(self, timeout: int = 5) -> Optional[Dict]:
        """Fallback quando ainda não há Releases criadas: lê codigo/version.py em main."""
        remote_ver = self._fetch_raw_main_version(timeout=timeout)
        if not remote_ver:
            return None
        avail = self.parse_version(remote_ver) > self.parse_version(self.current_version)
        is_frozen = bool(getattr(sys, "frozen", False))
        self.latest_version = remote_ver
        self.download_url = None if is_frozen else GITHUB_MAIN_ZIP_URL
        self.building_release = bool(avail and is_frozen)
        self.release_notes = (
            "Nova versão enviada ao GitHub! O pacote portátil (.zip) está sendo compilado pelo GitHub Actions (~3 min)."
            if self.building_release
            else "Nova versão publicada na branch principal (main) do GitHub."
        )
        self.update_available = avail
        return {
            "available": avail,
            "building_release": self.building_release,
            "current_version": self.current_version,
            "latest_version": remote_ver,
            "download_url": self.download_url,
            "release_notes": self.release_notes,
            "error": None,
        }

    def check_for_updates(self, timeout: int = 6) -> Dict:
        """
        Verifica se há atualização disponível via Git (clone), GitHub Releases
        e branch main (detectando inclusive releases ainda em compilação no GitHub Actions).
        """
        git_res = self._check_git_updates(timeout=timeout)
        if git_res is not None:
            return git_res

        result: Dict = {
            "available": False,
            "building_release": False,
            "current_version": self.current_version,
            "latest_version": self.current_version,
            "download_url": None,
            "release_notes": None,
            "error": None,
        }

        is_frozen = bool(getattr(sys, "frozen", False))
        raw_ver = self._fetch_raw_main_version(timeout=max(3, timeout // 2))

        try:
            req = urllib.request.Request(
                GITHUB_API_URL,
                headers={
                    "User-Agent": "OCR_Documentos-Updater",
                    "Accept": "application/vnd.github+json",
                    "Cache-Control": "no-cache",
                },
            )
            with urllib.request.urlopen(req, timeout=timeout) as response:
                data = json.loads(response.read().decode("utf-8"))

                rel_ver = data.get("tag_name", "").lstrip("vV")
                rel_notes = data.get("body") or "Nova versão disponível no GitHub Releases."

                asset_url = None
                for asset in data.get("assets", []):
                    name = asset.get("name", "").lower()
                    if name.startswith("ocr_documentos_portatil") and name.endswith(".zip"):
                        asset_url = asset.get("browser_download_url")
                        break
                if not asset_url:
                    for asset in data.get("assets", []):
                        name = asset.get("name", "").lower()
                        if name.endswith(".exe") or name.endswith(".zip"):
                            asset_url = asset.get("browser_download_url")
                            break

                current_t = self.parse_version(self.current_version)
                rel_t = self.parse_version(rel_ver)
                raw_t = self.parse_version(raw_ver or "")

                # Caso um novo commit de versão tenha acabado de subir em main, mas o GitHub Actions
                # ainda esteja compilando a Release (ou a Release recém-criada ainda não tenha o asset .zip):
                if raw_t > current_t and (raw_t > rel_t or (is_frozen and not asset_url)):
                    self.latest_version = raw_ver
                    self.update_available = True
                    if is_frozen:
                        self.building_release = True
                        self.download_url = None
                        self.release_notes = (
                            f"A versão v{raw_ver} já está no GitHub e o pacote portátil está sendo "
                            "finalizado pelo GitHub Actions (leva cerca de 2 a 4 minutos)."
                        )
                    else:
                        self.building_release = False
                        self.download_url = GITHUB_MAIN_ZIP_URL
                        self.release_notes = f"Nova versão v{raw_ver} disponível na branch principal do GitHub."
                    result.update(
                        {
                            "available": True,
                            "building_release": self.building_release,
                            "latest_version": self.latest_version,
                            "download_url": self.download_url,
                            "release_notes": self.release_notes,
                        }
                    )
                    return result

                # Release pronta e publicada com asset
                dl_url = asset_url or (None if is_frozen else (data.get("zipball_url") or GITHUB_MAIN_ZIP_URL))
                self.latest_version = rel_ver
                self.release_notes = rel_notes
                self.download_url = dl_url
                self.building_release = bool(rel_t > current_t and is_frozen and not asset_url)
                self.update_available = rel_t > current_t

                result.update(
                    {
                        "available": self.update_available,
                        "building_release": self.building_release,
                        "latest_version": self.latest_version,
                        "download_url": self.download_url,
                        "release_notes": self.release_notes,
                    }
                )

        except urllib.error.HTTPError as e:
            if e.code in (403, 404, 429):
                raw_res = self._check_raw_main_version(timeout=timeout)
                if raw_res is not None:
                    return raw_res
                if e.code == 404:
                    result["available"] = False
                    result["error"] = None
                else:
                    result["error"] = f"Limite/HTTP {e.code} na API do GitHub."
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

    def download_update(
        self,
        download_url: str,
        save_path: Optional[str] = None,
        progress_callback: Optional[Callable[[int, int], None]] = None,
        timeout: int = 60,
    ) -> Optional[str]:
        """Baixa a atualização em blocos de 64 KB com timeout seguro."""
        if not download_url:
            return None

        if download_url == "git://origin/main":
            root = _repo_root()
            if root is None:
                return None
            fe = _run_git(["fetch", "origin", "main", "--quiet"], root, timeout=15)
            return "git://origin/main" if fe.returncode == 0 else None

        if not save_path:
            ext = ".exe" if str(download_url).lower().endswith(".exe") else ".zip"
            ver_tag = re.sub(r"[^0-9A-Za-z._-]", "_", str(self.latest_version or "latest"))
            save_path = os.path.join(tempfile.gettempdir(), f"OCR_Documentos_Update_{ver_tag}{ext}")

        try:
            req = urllib.request.Request(
                download_url,
                headers={"User-Agent": "OCR_Documentos-Updater"},
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp, open(save_path, "wb") as out:
                total = int(resp.headers.get("Content-Length", "0") or "0")
                downloaded = 0
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    out.write(chunk)
                    downloaded += len(chunk)
                    if progress_callback is not None:
                        try:
                            progress_callback(downloaded, total)
                        except Exception:
                            pass
            if os.path.exists(save_path) and os.path.getsize(save_path) > 0:
                return save_path
            return None
        except Exception:
            return None

    def _unwrap_extracted_root(self, stage_dir: Path) -> Path:
        """Se o ZIP contiver uma única pasta raiz (ex: OCR_Documentos/), retorna ela."""
        entries = [p for p in stage_dir.iterdir() if not p.name.startswith("__MACOSX")]
        if len(entries) == 1 and entries[0].is_dir():
            return entries[0]
        return stage_dir

    def apply_update(self, update_file: str):
        """
        Aplica a atualização:
        - Em clone Git: executa git pull --ff-only origin main e reinicia o app.
        - Em .zip portátil ou código-fonte: extrai para staging, dispara script .bat
          que aguarda o fechamento do processo, copia os arquivos novos via robocopy
          preservando dados do usuário (.db, imagens, resultados, configs) e reabre o programa.
        """
        if update_file == "git://origin/main":
            root = _repo_root()
            if root is not None:
                res = _run_git(["pull", "--ff-only", "origin", "main"], root, timeout=25)
                if res.returncode != 0:
                    raise RuntimeError(res.stderr.strip() or "Não foi possível aplicar git pull --ff-only.")
                # Reinicia processo Python
                subprocess.Popen([sys.executable, *sys.argv], cwd=str(root))
                sys.exit(0)
            return

        if update_file.lower().endswith(".exe"):
            subprocess.Popen([update_file])
            sys.exit(0)

        if update_file.lower().endswith(".zip"):
            app_dir = _app_install_dir()
            stage_base = Path(tempfile.gettempdir()) / f"ocr_stage_{int(time.time())}"
            if stage_base.exists():
                shutil.rmtree(stage_base, ignore_errors=True)
            stage_base.mkdir(parents=True, exist_ok=True)

            with zipfile.ZipFile(update_file, "r") as zf:
                zf.extractall(stage_base)

            src_dir = self._unwrap_extracted_root(stage_base)

            if os.name == "nt":
                is_frozen = bool(getattr(sys, "frozen", False))
                if is_frozen:
                    relaunch_cmd = f'start "" "{app_dir / "OCR_Documentos.exe"}"'
                else:
                    run_py = app_dir / "run_ocr.py"
                    relaunch_cmd = f'start "" "{sys.executable}" "{run_py}"'

                bat_path = Path(tempfile.gettempdir()) / f"ocr_apply_update_{int(time.time())}.bat"
                bat_content = (
                    "@echo off\r\n"
                    "chcp 65001 >nul\r\n"
                    "echo Aplicando atualizacao do Sistema OCR Documentos...\r\n"
                    "timeout /t 2 /nobreak >nul\r\n"
                    f'robocopy "{src_dir}" "{app_dir}" /E /IS /IT /R:3 /W:1 '
                    "/XD imagens resultados backups .ocr_index .git .venv __pycache__ "
                    "/XF .ocr_documentos.db .ocr_documentos.db-wal .ocr_documentos.db-shm ocr_config.json >nul\r\n"
                    f'rmdir /S /Q "{stage_base}" >nul 2>&1\r\n'
                    f'del /F /Q "{update_file}" >nul 2>&1\r\n'
                    f'cd /d "{app_dir}"\r\n'
                    f"{relaunch_cmd}\r\n"
                    'del /F /Q "%~f0" >nul 2>&1\r\n'
                )
                bat_path.write_text(bat_content, encoding="utf-8")
                creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                subprocess.Popen(
                    ["cmd.exe", "/c", str(bat_path)],
                    cwd=str(tempfile.gettempdir()),
                    creationflags=creationflags,
                )
                sys.exit(0)
            else:
                os.startfile(os.path.dirname(update_file))  # type: ignore[attr-defined]


def check_updates_simple() -> bool:
    """Função simples para checar se há atualizações."""
    checker = UpdateChecker()
    result = checker.check_for_updates()
    return result.get("available", False)
