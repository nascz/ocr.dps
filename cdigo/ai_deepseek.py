"""
Camada fina para usar modelos DeepSeek (ou outro endpoint OpenAI-compatible).

Requisitos:
- Defina a variável de ambiente `DEEPSEEK_API_KEY`.
- Opcional: `DEEPSEEK_BASE_URL` (padrão: https://api.deepseek.com/v1).
- Opcional: `DEEPSEEK_MODEL` (padrão: deepseek-chat).

Fallback: se o cliente não puder ser construído (chave ausente ou pacote não
instalado), as funções retornam None e o chamador decide o que fazer.
"""
import os
from typing import Optional, List, Dict


def _build_client():
    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        return None

    try:
        from openai import OpenAI
    except ImportError:
        return None

    base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
    return OpenAI(api_key=api_key, base_url=base_url)


def run_completion(prompt: str, system: Optional[str] = None, model: Optional[str] = None) -> Optional[str]:
    """Executa um completion de chat no endpoint DeepSeek/OpenAI compatível."""
    client = _build_client()
    if client is None:
        return None

    mdl = model or os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
    try:
        resp = client.chat.completions.create(
            model=mdl,
            messages=[
                {"role": "system", "content": system or "You are a helpful assistant."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.2,
        )
        return (resp.choices[0].message.content or "").strip()
    except (ConnectionError, ValueError) as e:
        return None


def translate_with_deepseek(text: str, target_lang: str = "en") -> Optional[str]:
    """Pede para o modelo traduzir o texto. Retorna None se indisponível."""
    if not text.strip():
        return ""

    prompt = (
        "Traduza o texto a seguir para o idioma alvo. Mantenha formatação simples.\n"
        f"Idioma alvo: {target_lang}\n\n{text}"
    )
    return run_completion(prompt, system="You translate text accurately and concisely.")


def run_completion_com_historico(
    prompt: str, 
    sessao_id: Optional[str] = None,
    sistema: Optional[str] = None, 
    model: Optional[str] = None,
    max_tokens_resposta: int = 1000
) -> Optional[str]:
    """
    Executa completion com histórico de conversa (memória).
    
    Se sessao_id for fornecido, recupera histórico anterior e envia como contexto.
    A resposta é retornada (o chamador deve guardar em database.py).
    
    Args:
        prompt: Mensagem do usuário
        sessao_id: ID da sessão (para recuperar histórico)
        sistema: Prompt de sistema customizado
        model: Modelo a usar (default: deepseek-chat)
        max_tokens_resposta: Limite de tokens na resposta
        
    Returns:
        Resposta da IA ou None se falhar
    """
    client = _build_client()
    if client is None:
        return None
    
    # Montar lista de mensagens
    messages: List[Dict] = []
    
    # Adicionar histórico se sessao_id foi fornecido
    if sessao_id:
        try:
            from cdigo.memory import ConversaAI
            conversa = ConversaAI(sessao_id)
            historico = conversa.obter_historico(ultimas_n=10)  # Últimas 10 mensagens
            messages.extend(historico)
        except (ImportError, ModuleNotFoundError, sqlite3.Error):
            # Se falhar a memória, só continua sem contexto
            pass
    
    # Adicionar prompt atual
    messages.append({"role": "user", "content": prompt})
    
    mdl = model or os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
    
    try:
        resp = client.chat.completions.create(
            model=mdl,
            messages=messages,
            temperature=0.3,  # Ligeiramente mais alto para contextualizar
            max_tokens=max_tokens_resposta,
        )
        return (resp.choices[0].message.content or "").strip()
    except (ConnectionError, ValueError, AttributeError) as e:
        return None
