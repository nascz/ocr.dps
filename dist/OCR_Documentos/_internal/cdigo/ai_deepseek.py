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
from typing import Optional


def _build_client():
    api_key = os.getenv("DEEPSEEK_API_KEY")
    if not api_key:
        return None

    try:
        from openai import OpenAI
    except Exception:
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
    except Exception:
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
