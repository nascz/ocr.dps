import os
import sys
import json
from typing import Dict, Any, Optional


def obter_raiz_projeto() -> str:
    """Retorna o diretório raiz da aplicação (compatível com código-fonte e executável PyInstaller)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _appdata_config_path():
    if os.name == 'nt':
        base = os.getenv('APPDATA') or os.path.expanduser('~')
    else:
        base = os.getenv('XDG_CONFIG_HOME') or os.path.join(os.path.expanduser('~'), '.config')

    cfg_dir = os.path.join(base, 'OCR_Documentos')
    os.makedirs(cfg_dir, exist_ok=True)
    return os.path.join(cfg_dir, 'config.json')


def _project_config_path():
    base = obter_raiz_projeto()
    return os.path.join(base, '.ocr_config.json')


def load_config() -> Dict[str, Any]:
    """Carrega arquivo de configuração JSON.
    
    Returns:
        Dict com configurações ou {} se não encontrado
    """
    for path in [_appdata_config_path(), _project_config_path()]:
        if os.path.exists(path):
            try:
                with open(path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except (json.JSONDecodeError, IOError) as e:
                continue
    return {}


def save_config(cfg: Dict[str, Any], use_appdata: bool = True) -> Optional[str]:
    """Salva arquivo de configuração JSON.
    
    Args:
        cfg: Dict com configurações
        use_appdata: Se True, salva em APPDATA; senão, em raiz do projeto
        
    Returns:
        Caminho do arquivo salvo ou None se erro
    """
    path = _appdata_config_path() if use_appdata else _project_config_path()
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        return path
    except (IOError, OSError) as e:
        try:
            path2 = _project_config_path()
            os.makedirs(os.path.dirname(path2), exist_ok=True)
            with open(path2, 'w', encoding='utf-8') as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
            return path2
        except (IOError, OSError) as e:
            return None


def get_config_value(chave: str, default: Any = None) -> Any:
    """Obtém um valor de configuração."""
    cfg = load_config()
    if chave in cfg and cfg[chave] is not None:
        return cfg[chave]
    env_val = os.getenv(chave.upper()) or os.getenv(chave)
    if env_val is not None:
        return env_val
    return default


def get_api_key(servico: str) -> Optional[str]:
    """Obtém a chave de API para o serviço especificado (ex: 'groq', 'deepseek', 'openai')."""
    chave_nome = f"{servico.lower()}_api_key"
    val = get_config_value(chave_nome)
    if val and str(val).strip():
        return str(val).strip()
    return None
