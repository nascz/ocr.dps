"""
Sistema de auto-atualização via GitHub Releases
Checa se há nova versão e permite download/instalação
"""
import os
import sys
import json
import urllib.request
import urllib.error
import webbrowser
import tempfile
import subprocess
import shutil
from pathlib import Path
from typing import Optional, Dict, Tuple

try:
    from codigo.version import __version__, GITHUB_API_URL, GITHUB_RELEASES_URL
except:
    from version import __version__, GITHUB_API_URL, GITHUB_RELEASES_URL


class UpdateChecker:
    """Verifica e gerencia atualizações do aplicativo"""
    
    def __init__(self):
        self.current_version = __version__
        self.latest_version = None
        self.download_url = None
        self.release_notes = None
        self.update_available = False
    
    def parse_version(self, version_str: str) -> Tuple[int, int, int]:
        """Converte string de versão em tupla para comparação"""
        # Remove 'v' se existir (ex: v1.0.0 -> 1.0.0)
        version_str = version_str.lstrip('v')
        try:
            major, minor, patch = map(int, version_str.split('.'))
            return (major, minor, patch)
        except:
            return (0, 0, 0)
    
    def check_for_updates(self, timeout: int = 5) -> Dict:
        """
        Verifica se há atualização disponível no GitHub
        
        Returns:
            dict com: {
                'available': bool,
                'current_version': str,
                'latest_version': str,
                'download_url': str,
                'release_notes': str,
                'error': str (se houver erro)
            }
        """
        result = {
            'available': False,
            'current_version': self.current_version,
            'latest_version': None,
            'download_url': None,
            'release_notes': None,
            'error': None
        }
        
        try:
            # Faz requisição à API do GitHub
            req = urllib.request.Request(
                GITHUB_API_URL,
                headers={'User-Agent': 'OCR_Documentos'}
            )
            
            with urllib.request.urlopen(req, timeout=timeout) as response:
                data = json.loads(response.read().decode('utf-8'))
                
                # Extrai informações do release
                self.latest_version = data.get('tag_name', '').lstrip('v')
                self.release_notes = data.get('body', 'Sem notas de release')
                
                # Procura o arquivo .exe ou .zip nos assets
                assets = data.get('assets', [])
                for asset in assets:
                    name = asset.get('name', '').lower()
                    if name.endswith('.exe') or name.endswith('.zip'):
                        self.download_url = asset.get('browser_download_url')
                        break
                
                # Se não achou nos assets, usa o zipball (código fonte)
                if not self.download_url:
                    self.download_url = data.get('zipball_url')
                
                # Compara versões
                current = self.parse_version(self.current_version)
                latest = self.parse_version(self.latest_version)
                
                self.update_available = latest > current
                
                result.update({
                    'available': self.update_available,
                    'latest_version': self.latest_version,
                    'download_url': self.download_url,
                    'release_notes': self.release_notes
                })
                
        except urllib.error.HTTPError as e:
            if e.code == 404:
                # Repositório ainda não possui Releases publicadas no GitHub
                result['available'] = False
                result['error'] = None
            else:
                result['error'] = f"Erro HTTP {e.code}: {e.reason}"
        except urllib.error.URLError as e:
            result['error'] = f"Erro de conexão: {str(e)}"
        except json.JSONDecodeError as e:
            result['error'] = f"Erro ao processar resposta: {str(e)}"
        except Exception as e:
            result['error'] = f"Erro inesperado: {str(e)}"
        
        return result
    
    def open_releases_page(self):
        """Abre a página de releases no navegador"""
        webbrowser.open(GITHUB_RELEASES_URL)
    
    def download_update(self, download_url: str, save_path: Optional[str] = None) -> Optional[str]:
        """
        Baixa a atualização
        
        Args:
            download_url: URL do arquivo para baixar
            save_path: Caminho onde salvar (usa temp se None)
        
        Returns:
            Caminho do arquivo baixado ou None se falhar
        """
        if not save_path:
            # Usa diretório temporário
            ext = '.exe' if download_url.endswith('.exe') else '.zip'
            save_path = os.path.join(tempfile.gettempdir(), f'OCR_Update{ext}')
        
        try:
            print(f"Baixando atualização de: {download_url}")
            urllib.request.urlretrieve(download_url, save_path)
            print(f"Download concluído: {save_path}")
            return save_path
        except Exception as e:
            print(f"Erro ao baixar: {e}")
            return None
    
    def apply_update(self, update_file: str):
        """
        Aplica a atualização (executa instalador ou extrai ZIP)
        
        Args:
            update_file: Caminho do arquivo de atualização
        """
        try:
            if update_file.endswith('.exe'):
                # Executa o instalador
                subprocess.Popen([update_file])
                # Fecha o app atual para que a atualização possa ocorrer
                sys.exit(0)
            
            elif update_file.endswith('.zip'):
                # Abre o diretório contendo o ZIP
                os.startfile(os.path.dirname(update_file))
                print("ZIP baixado. Extraia manualmente e substitua os arquivos.")
            
        except Exception as e:
            print(f"Erro ao aplicar atualização: {e}")


def check_updates_simple() -> bool:
    """
    Função simples para checar se há atualizações
    
    Returns:
        True se houver atualização disponível, False caso contrário
    """
    checker = UpdateChecker()
    result = checker.check_for_updates()
    return result.get('available', False)


def main():
    """Teste do sistema de atualização"""
    print(f"Verificando atualizações...")
    print(f"Versão atual: {__version__}")
    print()
    
    checker = UpdateChecker()
    result = checker.check_for_updates()
    
    if result['error']:
        print(f"Erro: {result['error']}")
        return
    
    print(f"Última versão: {result['latest_version']}")
    print()
    
    if result['available']:
        print("Nova atualização disponível!")
        print(f"Notas da versão:\n{result['release_notes'][:200]}...")
        print()
        print(f"Download: {result['download_url']}")
        
        # Pergunta se quer baixar
        resposta = input("\nBaixar atualização agora? (s/n): ").lower()
        if resposta == 's':
            file_path = checker.download_update(result['download_url'])
            if file_path:
                print(f"Download concluído: {file_path}")
                aplicar = input("Aplicar atualização agora? (s/n): ").lower()
                if aplicar == 's':
                    checker.apply_update(file_path)
    else:
        print("Você já está na versão mais recente!")


if __name__ == "__main__":
    main()
