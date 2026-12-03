"""
Sistema de versionamento do OCR_Documentos
"""

__version__ = "1.3.0"
__app_name__ = "OCR_Documentos"
__author__ = "Marcus Vinicius"

# Repositório oficial conectado (origin)
GITHUB_REPO_OWNER = "nascz"
GITHUB_REPO_NAME = "ocr.dps"

# URLs para verificar atualizações (Releases + fallback direto na branch main)
GITHUB_API_URL = f"https://api.github.com/repos/{GITHUB_REPO_OWNER}/{GITHUB_REPO_NAME}/releases/latest"
GITHUB_RELEASES_URL = f"https://github.com/{GITHUB_REPO_OWNER}/{GITHUB_REPO_NAME}/releases"
GITHUB_RAW_VERSION_URL = f"https://raw.githubusercontent.com/{GITHUB_REPO_OWNER}/{GITHUB_REPO_NAME}/main/codigo/version.py"
GITHUB_MAIN_ZIP_URL = f"https://github.com/{GITHUB_REPO_OWNER}/{GITHUB_REPO_NAME}/archive/refs/heads/main.zip"


def get_version():
    """Retorna a versão atual do aplicativo"""
    return __version__


def get_app_info():
    """Retorna informações completas do app"""
    return {
        "name": __app_name__,
        "version": __version__,
        "author": __author__,
        "github_repo": f"{GITHUB_REPO_OWNER}/{GITHUB_REPO_NAME}",
    }
