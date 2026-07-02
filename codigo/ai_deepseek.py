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
    """Tenta em ordem: Groq API > OLLAMA local > DeepSeek API."""
    try:
        from openai import OpenAI
        import httpx
    except ImportError:
        return None

    # 1. Tentar Groq API primeiro (grátis e rápido)
    groq_key = os.getenv("GROQ_API_KEY")
    if groq_key:
        try:
            from openai import OpenAI
            client = OpenAI(api_key=groq_key, base_url="https://api.groq.com/openai/v1")
            # Test connection
            client.chat.completions.create(
                model="mixtral-8x7b-32768",
                messages=[{"role": "user", "content": "test"}],
                max_tokens=1
            )
            print("✅ Usando Groq API (Mixtral-8x7b)")
            return client
        except Exception as e:
            print(f"⚠️ Groq falhou: {e}")

    # 2. Tentar OLLAMA local (localhost:11434)
    ollama_url = os.getenv("OLLAMA_HOST", "http://localhost:11434/v1")
    try:
        http_client = httpx.Client(
            base_url=ollama_url,
            follow_redirects=True,
            timeout=5.0
        )
        client = OpenAI(api_key="ollama", base_url=ollama_url, http_client=http_client)
        # Test OLLAMA connection
        client.chat.completions.create(
            model="mistral",
            messages=[{"role": "user", "content": "test"}],
            max_tokens=1
        )
        print("✅ Usando OLLAMA local (Mistral)")
        return client
    except Exception:
        pass

    # 3. Fallback: DeepSeek API (se tiver crédito)
    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        print("❌ Nenhuma IA configurada. Configure GROQ_API_KEY ou OLLAMA_HOST")
        return None

    base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
    
    try:
        http_client = httpx.Client(
            base_url=base_url,
            follow_redirects=True,
            timeout=30.0
        )
        print("✅ Usando DeepSeek API")
        return OpenAI(api_key=api_key, base_url=base_url, http_client=http_client)
    except Exception:
        return None


def _get_model_name() -> str:
    """Detecta qual modelo usar baseado em qual serviço está disponível."""
    # Tentar Groq
    groq_key = os.getenv("GROQ_API_KEY")
    if groq_key:
        try:
            from openai import OpenAI
            client = OpenAI(api_key=groq_key, base_url="https://api.groq.com/openai/v1")
            client.chat.completions.create(model="mixtral-8x7b-32768", messages=[{"role": "user", "content": "test"}], max_tokens=1)
            return "mixtral-8x7b-32768"
        except Exception:
            pass
    
    # Tentar OLLAMA
    ollama_url = os.getenv("OLLAMA_HOST", "http://localhost:11434/v1")
    try:
        from openai import OpenAI
        import httpx
        http_client = httpx.Client(base_url=ollama_url, follow_redirects=True, timeout=5.0)
        client = OpenAI(api_key="ollama", base_url=ollama_url, http_client=http_client)
        client.chat.completions.create(model="mistral", messages=[{"role": "user", "content": "test"}], max_tokens=1)
        return "mistral"
    except Exception:
        pass
    
    # Fallback: DeepSeek
    return "deepseek-chat"


def run_completion(prompt: str, system: Optional[str] = None, model: Optional[str] = None) -> Optional[str]:
    """Executa um completion de chat no endpoint DeepSeek/OpenAI compatível.
    
    Args:
        prompt: Prompt do usuário
        system: Instruções de sistema (opcional)
        model: Modelo a usar (opcional)
        
    Returns:
        Resposta do modelo ou None se falhar
    """
    client = _build_client()
    if client is None:
        return None

    mdl = model or _get_model_name()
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
    """Pede para o modelo traduzir o texto. Retorna None se indisponível.
    
    Args:
        text: Texto a traduzir
        target_lang: Língua alvo (padrão: en)
        
    Returns:
        Texto traduzido ou None se falhar
    """
    if not text.strip():
        return ""

    prompt = (
        "Traduza o texto a seguir para o idioma alvo. Mantenha formatação simples.\n"
        f"Idioma alvo: {target_lang}\n\n{text}"
    )
    return run_completion(prompt, system="You translate text accurately and concisely.")


def run_completion_com_historico(
    prompt: str = "", 
    sessao_id: Optional[str] = None,
    sistema: Optional[str] = None, 
    model: Optional[str] = None,
    max_tokens_resposta: int = 1000
) -> Optional[str]:
    """
    Executa completion com histórico de conversa (memória).
    
    Se sessao_id for fornecido, recupera histórico anterior e envia como contexto.
    Se prompt vazio, continua a conversa usando apenas o histórico.
    
    Args:
        prompt: Mensagem do usuário (pode ser vazio)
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
    
    import sqlite3
    
    # Montar lista de mensagens
    messages: List[Dict] = []
    
    # Adicionar histórico se sessao_id foi fornecido
    if sessao_id:
        try:
            from codigo.memory import ConversaAI
            conversa = ConversaAI(sessao_id)
            historico = conversa.obter_historico(ultimas_n=10)
            messages.extend(historico)
        except (ImportError, ModuleNotFoundError, sqlite3.Error):
            pass
    
    # Adicionar prompt atual se não vazio
    if prompt.strip():
        messages.append({"role": "user", "content": prompt})
    elif not messages:
        # Se não há prompt E não há histórico, retorna erro
        return None
    
    mdl = model or _get_model_name()
    
    try:
        resp = client.chat.completions.create(
            model=mdl,
            messages=messages,
            temperature=0.3,
            max_tokens=max_tokens_resposta,
        )
        return (resp.choices[0].message.content or "").strip()
    except (ConnectionError, ValueError, AttributeError) as e:
        return None


def run_completion_com_contexto(
    prompt: str = "",
    sessao_id: str = "default",
    sistema: Optional[str] = None,
    db_path: Optional[str] = None,
    max_tokens_resposta: int = 1000
) -> Optional[str]:
    """
    Completion com histórico + busca semântica nos documentos.
    
    Integra: chat history + chunks relevantes do BD.
    
    Args:
        prompt: Mensagem do usuário
        sessao_id: ID da sessão
        sistema: Prompt de sistema customizado
        db_path: Caminho do BD (detecta automaticamente)
        max_tokens_resposta: Limite de tokens
        
    Returns:
        Resposta da IA contextualizada com docs
    """
    if not prompt or not prompt.strip():
        return None
    
    client = _build_client()
    if client is None:
        return None
    
    import sqlite3
    
    # Detectar caminho do BD se não fornecido
    if db_path is None:
        db_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.ocr_documentos.db')
    
    # Montar mensagens
    messages: List[Dict] = []
    
    # 1. Buscar chunks relevantes via busca semântica
    chunks_contexto = []
    try:
        from .semantic_search import buscar_chunks_relevantes
        chunks = buscar_chunks_relevantes(prompt, db_path=db_path, top_k=3)
        chunks_contexto = [chunk for chunk, score in chunks]
    except Exception as e:
        print(f"⚠️ Busca semântica falhou: {e}")
    
    # 2. Montar contexto do sistema
    sistema_final = sistema or "Você é um assistente útil."
    if chunks_contexto:
        contexto_docs = "\n\n".join([f"📄 {chunk[:200]}..." for chunk in chunks_contexto])
        sistema_final += f"\n\nContexto de documentos OCR:\n{contexto_docs}"
    
    messages.append({"role": "system", "content": sistema_final})
    
    # 3. Adicionar histórico
    try:
        from .memory import ConversaAI
        conversa = ConversaAI(sessao_id)
        historico = conversa.obter_historico(ultimas_n=5)
        messages.extend(historico)
    except (ImportError, ModuleNotFoundError, sqlite3.Error):
        pass
    
    # 4. Adicionar prompt atual
    messages.append({"role": "user", "content": prompt})
    
    # 5. Executar completion
    mdl = _get_model_name()
    
    try:
        resp = client.chat.completions.create(
            model=mdl,
            messages=messages,
            temperature=0.3,
            max_tokens=max_tokens_resposta,
        )
        resposta = (resp.choices[0].message.content or "").strip()
        
        # Salvar na memória se disponível
        try:
            from .memory import ConversaAI
            conversa = ConversaAI(sessao_id)
            conversa.adicionar_mensagem(prompt, resposta)
        except Exception:
            pass
        
        return resposta
    
    except (ConnectionError, ValueError, AttributeError) as e:
        return None
