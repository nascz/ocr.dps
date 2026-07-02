"""
Sistema de versionamento do OCR_Documentos
"""

__version__ = "1.0.0"
__app_name__ = "OCR_Documentos"
__author__ = "Marcus"

# Configuração do GitHub (ALTERE PARA SEU REPOSITÓRIO)
GITHUB_REPO_OWNER = "seu-usuario"  # Ex: "marcussilva"
GITHUB_REPO_NAME = "ocr-documentos"  # Ex: "ocr-documentos"

# URL base para verificar atualizações
GITHUB_API_URL = f"https://api.github.com/repos/{GITHUB_REPO_OWNER}/{GITHUB_REPO_NAME}/releases/latest"
GITHUB_RELEASES_URL = f"https://github.com/{GITHUB_REPO_OWNER}/{GITHUB_REPO_NAME}/releases"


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
