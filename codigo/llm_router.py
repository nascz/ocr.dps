"""
Roteador Inteligente de LLM Local-First com Modo Privado Rígido e Fallback Resiliente.

Garante:
1. Cadeia de provedores local-first: local_openai (llama-server Vulkan/LM Studio) -> ollama -> groq -> gemini -> openrouter -> deepseek -> openai
2. Modo Privado Rigoroso: Documentos e prompts sensíveis NUNCA são enviados
   para APIs externas em nuvem se o modo privado estiver ativo ou se sensivel=True
   (a menos que permitir_nuvem_para_sensiveis=True).
3. Cache de status (30s) para evitar sobrecarga e requisições repetidas de teste.
4. Registro transparente de métricas de latência e consumo de tokens por tentativa.
"""

from __future__ import annotations

import logging
import os
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


@dataclass
class RespostaLLM:
    """Estrutura padronizada de resposta do roteador de LLMs."""
    texto: Optional[str] = None
    provedor: str = "nenhum"
    modelo: str = ""
    latencia_ms: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0
    status: str = "ok"  # "ok" | "falha" | "bloqueado_privacidade"
    fallback_de: List[str] = field(default_factory=list)
    motivo_fallback: str = ""
    privado: bool = False


# Alias de compatibilidade com versões prévias do código
ResultadoLLM = RespostaLLM

# Cache de status de disponibilidade dos provedores (TTL de 30s)
_STATUS_CACHE: Dict[str, Dict[str, Any]] = {}
CACHE_TTL_SEGUNDOS = 30.0


def modo_privado() -> bool:
    """Verifica se o modo privado (local-first) está ativo."""
    try:
        from .config import get_config_value
        val = get_config_value("modo_privado", False)
        if isinstance(val, str):
            return val.lower() in ("true", "1", "sim", "yes")
        return bool(val)
    except Exception:
        env_val = os.getenv("MODO_PRIVADO", "0")
        return env_val.lower() in ("true", "1", "sim", "yes")


def definir_modo_privado(ativo: bool) -> None:
    """Ativa ou desativa o modo privado na configuração."""
    try:
        from .config import load_config, save_config
        cfg = load_config() or {}
        cfg["modo_privado"] = bool(ativo)
        save_config(cfg)
    except Exception as e:
        logger.warning("Erro ao definir modo privado: %s", e)


def permitir_nuvem_para_sensiveis() -> bool:
    """Verifica se o envio de dados sensíveis para a nuvem está autorizado."""
    try:
        from .config import get_config_value
        val = get_config_value("permitir_nuvem_para_sensiveis", False)
        if isinstance(val, str):
            return val.lower() in ("true", "1", "sim", "yes")
        return bool(val)
    except Exception:
        return False


def _checar_ollama(ollama_url: str) -> bool:
    """Checa disponibilidade do Ollama com cache TTL de 30s."""
    now = time.time()
    cached = _STATUS_CACHE.get("ollama")
    if cached and (now - cached["timestamp"] < CACHE_TTL_SEGUNDOS):
        return cached["ativo"]

    ativo = False
    try:
        import httpx
        clean_url = ollama_url.rstrip("/v1").rstrip("/")
        r = httpx.get(f"{clean_url}/api/tags", timeout=2.0)
        ativo = (r.status_code == 200)
    except Exception:
        ativo = False

    _STATUS_CACHE["ollama"] = {"ativo": ativo, "timestamp": now}
    return ativo


# ---------------------------------------------------------------------------
# Classes de Provedores de LLM
# ---------------------------------------------------------------------------

class ProvedorLLM(ABC):
    nome: str
    externo: bool

    @abstractmethod
    def disponivel(self) -> bool:
        """Verifica se o provedor está disponível e configurado."""
        ...

    @abstractmethod
    def chat(
        self,
        messages: List[Dict[str, str]],
        max_tokens: int,
        temperatura: float,
        timeout: float
    ) -> Tuple[str, int, int, str]:
        """Executa chat completion. Retorna (texto, tokens_in, tokens_out, modelo)."""
        ...


class ProvedorLocalOpenAI(ProvedorLLM):
    """Servidor OpenAI-compatível local (ex: llama-server com Vulkan, LM Studio)."""
    nome = "local_openai"
    externo = False

    def __init__(self, base_url: Optional[str] = None):
        self.base_url = base_url or os.getenv("LOCAL_OPENAI_URL", "http://127.0.0.1:8080/v1")

    def disponivel(self) -> bool:
        now = time.time()
        cached = _STATUS_CACHE.get("local_openai")
        if cached and (now - cached["timestamp"] < CACHE_TTL_SEGUNDOS):
            return cached["ativo"]

        ativo = False
        try:
            import httpx
            base = self.base_url.rstrip("/v1").rstrip("/")
            r = httpx.get(f"{base}/v1/models", timeout=1.5)
            ativo = (r.status_code == 200)
        except Exception:
            ativo = False

        _STATUS_CACHE["local_openai"] = {"ativo": ativo, "timestamp": now}
        return ativo

    def chat(
        self,
        messages: List[Dict[str, str]],
        max_tokens: int,
        temperatura: float,
        timeout: float
    ) -> Tuple[str, int, int, str]:
        from openai import OpenAI
        import httpx
        http_client = httpx.Client(base_url=self.base_url, timeout=timeout)
        client = OpenAI(api_key="local", base_url=self.base_url, http_client=http_client)
        resp = client.chat.completions.create(
            model=os.getenv("LOCAL_MODEL", "local-model"),
            messages=messages,
            temperature=temperatura,
            max_tokens=max_tokens
        )
        texto = (resp.choices[0].message.content or "").strip()
        tin = resp.usage.prompt_tokens if hasattr(resp, "usage") and resp.usage else sum(len(m.get("content", "").split()) for m in messages)
        tout = resp.usage.completion_tokens if hasattr(resp, "usage") and resp.usage else len(texto.split())
        mdl = resp.model if hasattr(resp, "model") and resp.model else "local-vulkan"
        return texto, tin, tout, mdl


class ProvedorOllama(ProvedorLLM):
    """Ollama local servindo em localhost:11434."""
    nome = "ollama"
    externo = False

    def __init__(self, host: Optional[str] = None):
        self.host = host or os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434")

    def disponivel(self) -> bool:
        return _checar_ollama(self.host)

    def _obter_modelo(self) -> str:
        if os.getenv("OLLAMA_MODEL"):
            return os.getenv("OLLAMA_MODEL")
        try:
            from .config import get_config_value
            cfg_mod = get_config_value("ollama_model")
            if cfg_mod:
                return cfg_mod
        except Exception:
            pass

        try:
            import httpx
            clean_url = self.host.rstrip("/v1").rstrip("/")
            r = httpx.get(f"{clean_url}/api/tags", timeout=1.5)
            if r.status_code == 200:
                models = [m.get("name", "") for m in r.json().get("models", [])]
                for pref in ["qwen2.5", "qwen3.5", "llama3.2", "mistral", "phi3"]:
                    for m in models:
                        if pref in m.lower():
                            return m
                if models:
                    return models[0]
        except Exception:
            pass
        return "qwen2.5:3b"

    def chat(
        self,
        messages: List[Dict[str, str]],
        max_tokens: int,
        temperatura: float,
        timeout: float
    ) -> Tuple[str, int, int, str]:
        clean_url = self.host.rstrip("/v1").rstrip("/")
        modelo = self._obter_modelo()
        import httpx
        payload = {
            "model": modelo,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperatura,
                "num_predict": max_tokens
            }
        }
        if "qwen3" in modelo.lower():
            payload["think"] = False
        r = httpx.post(f"{clean_url}/api/chat", json=payload, timeout=timeout)
        r.raise_for_status()
        data = r.json()
        texto = data.get("message", {}).get("content", "").strip()
        tin = data.get("prompt_eval_count", sum(len(m.get("content", "").split()) for m in messages))
        tout = data.get("eval_count", len(texto.split()))
        return texto, tin, tout, modelo


class ProvedorGroq(ProvedorLLM):
    """Groq API (nuvem rápida gratuita)."""
    nome = "groq"
    externo = True

    def disponivel(self) -> bool:
        from .config import get_api_key
        key = os.getenv("GROQ_API_KEY") or get_api_key("groq")
        return bool(key and str(key).strip())

    def chat(
        self,
        messages: List[Dict[str, str]],
        max_tokens: int,
        temperatura: float,
        timeout: float
    ) -> Tuple[str, int, int, str]:
        from .config import get_api_key
        key = (os.getenv("GROQ_API_KEY") or get_api_key("groq") or "").strip()
        from openai import OpenAI
        import httpx
        http_client = httpx.Client(timeout=timeout)
        client = OpenAI(api_key=key, base_url="https://api.groq.com/openai/v1", http_client=http_client)
        modelo = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
        resp = client.chat.completions.create(
            model=modelo,
            messages=messages,
            temperature=temperatura,
            max_tokens=max_tokens
        )
        texto = (resp.choices[0].message.content or "").strip()
        tin = resp.usage.prompt_tokens if hasattr(resp, "usage") and resp.usage else sum(len(m.get("content", "").split()) for m in messages)
        tout = resp.usage.completion_tokens if hasattr(resp, "usage") and resp.usage else len(texto.split())
        return texto, tin, tout, modelo


class ProvedorGemini(ProvedorLLM):
    """Google Gemini via endpoint OpenAI-compatível oficial."""
    nome = "gemini"
    externo = True

    def disponivel(self) -> bool:
        from .config import get_api_key
        key = os.getenv("GEMINI_API_KEY") or get_api_key("gemini")
        return bool(key and str(key).strip())

    def chat(
        self,
        messages: List[Dict[str, str]],
        max_tokens: int,
        temperatura: float,
        timeout: float
    ) -> Tuple[str, int, int, str]:
        from .config import get_api_key
        key = (os.getenv("GEMINI_API_KEY") or get_api_key("gemini") or "").strip()
        from openai import OpenAI
        import httpx
        http_client = httpx.Client(timeout=timeout)
        # Endpoint oficial OpenAI-compatível do Google Generative AI
        client = OpenAI(
            api_key=key,
            base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
            http_client=http_client
        )
        modelo = os.getenv("GEMINI_MODEL", "gemini-1.5-flash")
        resp = client.chat.completions.create(
            model=modelo,
            messages=messages,
            temperature=temperatura,
            max_tokens=max_tokens
        )
        texto = (resp.choices[0].message.content or "").strip()
        tin = resp.usage.prompt_tokens if hasattr(resp, "usage") and resp.usage else sum(len(m.get("content", "").split()) for m in messages)
        tout = resp.usage.completion_tokens if hasattr(resp, "usage") and resp.usage else len(texto.split())
        return texto, tin, tout, modelo


class ProvedorOpenRouter(ProvedorLLM):
    """OpenRouter API."""
    nome = "openrouter"
    externo = True

    def disponivel(self) -> bool:
        from .config import get_api_key
        key = os.getenv("OPENROUTER_API_KEY") or get_api_key("openrouter")
        return bool(key and str(key).strip())

    def chat(
        self,
        messages: List[Dict[str, str]],
        max_tokens: int,
        temperatura: float,
        timeout: float
    ) -> Tuple[str, int, int, str]:
        from .config import get_api_key
        key = (os.getenv("OPENROUTER_API_KEY") or get_api_key("openrouter") or "").strip()
        from openai import OpenAI
        import httpx
        http_client = httpx.Client(timeout=timeout)
        client = OpenAI(
            api_key=key,
            base_url="https://openrouter.ai/api/v1",
            http_client=http_client
        )
        modelo = os.getenv("OPENROUTER_MODEL", "google/gemini-2.0-flash-exp:free")
        resp = client.chat.completions.create(
            model=modelo,
            messages=messages,
            temperature=temperatura,
            max_tokens=max_tokens
        )
        texto = (resp.choices[0].message.content or "").strip()
        tin = resp.usage.prompt_tokens if hasattr(resp, "usage") and resp.usage else sum(len(m.get("content", "").split()) for m in messages)
        tout = resp.usage.completion_tokens if hasattr(resp, "usage") and resp.usage else len(texto.split())
        return texto, tin, tout, modelo


class ProvedorDeepSeek(ProvedorLLM):
    """DeepSeek API (comercial pago)."""
    nome = "deepseek"
    externo = True

    def disponivel(self) -> bool:
        from .config import get_api_key
        key = os.getenv("DEEPSEEK_API_KEY") or get_api_key("deepseek")
        return bool(key and str(key).strip())

    def chat(
        self,
        messages: List[Dict[str, str]],
        max_tokens: int,
        temperatura: float,
        timeout: float
    ) -> Tuple[str, int, int, str]:
        from .config import get_api_key
        key = (os.getenv("DEEPSEEK_API_KEY") or get_api_key("deepseek") or "").strip()
        from openai import OpenAI
        import httpx
        base_url = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
        http_client = httpx.Client(base_url=base_url, timeout=timeout)
        client = OpenAI(api_key=key, base_url=base_url, http_client=http_client)
        modelo = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
        resp = client.chat.completions.create(
            model=modelo,
            messages=messages,
            temperature=temperatura,
            max_tokens=max_tokens
        )
        texto = (resp.choices[0].message.content or "").strip()
        tin = resp.usage.prompt_tokens if hasattr(resp, "usage") and resp.usage else sum(len(m.get("content", "").split()) for m in messages)
        tout = resp.usage.completion_tokens if hasattr(resp, "usage") and resp.usage else len(texto.split())
        return texto, tin, tout, modelo


class ProvedorOpenAI(ProvedorLLM):
    """OpenAI API (comercial pago)."""
    nome = "openai"
    externo = True

    def disponivel(self) -> bool:
        from .config import get_api_key
        key = os.getenv("OPENAI_API_KEY") or get_api_key("openai")
        return bool(key and str(key).strip())

    def chat(
        self,
        messages: List[Dict[str, str]],
        max_tokens: int,
        temperatura: float,
        timeout: float
    ) -> Tuple[str, int, int, str]:
        from .config import get_api_key
        key = (os.getenv("OPENAI_API_KEY") or get_api_key("openai") or "").strip()
        from openai import OpenAI
        import httpx
        http_client = httpx.Client(timeout=timeout)
        client = OpenAI(api_key=key, http_client=http_client)
        modelo = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        resp = client.chat.completions.create(
            model=modelo,
            messages=messages,
            temperature=temperatura,
            max_tokens=max_tokens
        )
        texto = (resp.choices[0].message.content or "").strip()
        tin = resp.usage.prompt_tokens if hasattr(resp, "usage") and resp.usage else sum(len(m.get("content", "").split()) for m in messages)
        tout = resp.usage.completion_tokens if hasattr(resp, "usage") and resp.usage else len(texto.split())
        return texto, tin, tout, modelo


# Catálogo de instâncias dos provedores
PROVEDORES_REGISTRY: Dict[str, ProvedorLLM] = {
    "local_openai": ProvedorLocalOpenAI(),
    "ollama": ProvedorOllama(),
    "groq": ProvedorGroq(),
    "gemini": ProvedorGemini(),
    "openrouter": ProvedorOpenRouter(),
    "deepseek": ProvedorDeepSeek(),
    "openai": ProvedorOpenAI(),
}


def status_provedores() -> List[Dict[str, Any]]:
    """Retorna lista do status de cada provedor para exibição na GUI."""
    resultado = []
    for nome, prov in PROVEDORES_REGISTRY.items():
        disp = prov.disponivel()
        resultado.append({
            "nome": nome,
            "tipo": "nuvem" if prov.externo else "local",
            "externo": prov.externo,
            "disponivel": disp
        })
    return resultado


# ---------------------------------------------------------------------------
# Função Principal de Roteamento (completar)
# ---------------------------------------------------------------------------

def completar(
    prompt: Optional[str] = None,
    *,
    messages: Optional[List[Dict[str, str]]] = None,
    system: Optional[str] = None,
    sensivel: bool = False,
    etapa: str = "geral",
    doc_id: Optional[int] = None,
    max_tokens: int = 800,
    temperatura: float = 0.2
) -> RespostaLLM:
    """
    Roteia a requisição de chat completion segundo a política de privacidade e local-first.

    Regras:
    - messages (formato OpenAI) tem precedência sobre prompt.
    - system é prepended se messages não possuir mensagem de sistema.
    - sensivel=True indica trecho de documento de aluno: só pode ir para provedor local,
      a menos que permitir_nuvem_para_sensiveis() seja True.
    - modo_privado() == True bloqueia TERMINANTEMENTE qualquer provedor externo (externo=True).
    - fallback_de e motivo_fallback registram os provedores tentados antes que falharam.
    """
    # 1. Normalizar formato messages
    if messages is not None:
        if isinstance(messages, str):
            msgs_finais = [{"role": "user", "content": messages}]
        else:
            msgs_finais = [dict(m) for m in messages]
    elif prompt is not None:
        if isinstance(prompt, list):
            msgs_finais = [dict(m) for m in prompt]
        else:
            msgs_finais = [{"role": "user", "content": str(prompt)}]
    else:
        msgs_finais = []

    if system and not any(m.get("role") == "system" for m in msgs_finais):
        msgs_finais.insert(0, {"role": "system", "content": system})

    # Contagem aproximada de tokens de entrada
    tokens_in = sum(len(m.get("content", "").split()) for m in msgs_finais)

    # 2. Resolução de configurações
    from .config import get_config_value
    cadeia_config = get_config_value("cadeia_llm", ["local_openai", "ollama", "groq", "gemini"])
    if isinstance(cadeia_config, str):
        cadeia_config = [c.strip() for c in cadeia_config.split(",") if c.strip()]

    timeout_local = float(get_config_value("timeout_local_s", 60.0))
    timeout_nuvem = float(get_config_value("timeout_nuvem_s", 30.0))

    privado_ativo = modo_privado()
    permitir_nuvem = permitir_nuvem_para_sensiveis()

    fallback_de: List[str] = []
    ultimo_motivo = ""
    t_global_0 = time.perf_counter()

    # 3. Iterar sobre a cadeia configurada
    for nome_prov in cadeia_config:
        prov = PROVEDORES_REGISTRY.get(nome_prov)
        if prov is None:
            continue

        # Regra de Privacidade e Sensibilidade
        if prov.externo:
            if privado_ativo:
                # Provedor em nuvem BLOQUEADO pelo modo privado: nem checar DNS nem fazer requisição
                continue
            if sensivel and not permitir_nuvem:
                # Dado sensível e nuvem não autorizada para sensíveis: pular
                continue

        # Checar disponibilidade (com cache 30s)
        try:
            if not prov.disponivel():
                continue
        except Exception:
            continue

        # Executar chamada no provedor selecionado
        timeout_usado = timeout_nuvem if prov.externo else timeout_local
        t0 = time.perf_counter()

        try:
            texto, tin, tout, modelo = prov.chat(
                messages=msgs_finais,
                max_tokens=max_tokens,
                temperatura=temperatura,
                timeout=timeout_usado
            )
            lat_ms = (time.perf_counter() - t0) * 1000.0

            # Gravar métrica da execução com sucesso
            _registrar_metrica(
                etapa=etapa,
                provedor=prov.nome,
                modelo=modelo,
                latencia_ms=lat_ms,
                tokens_in=tin or tokens_in,
                tokens_out=tout,
                status="ok",
                externo=prov.externo,
                doc_id=doc_id,
                motivo_fallback=ultimo_motivo
            )

            return RespostaLLM(
                texto=texto,
                provedor=prov.nome,
                modelo=modelo,
                latencia_ms=lat_ms,
                tokens_in=tin or tokens_in,
                tokens_out=tout,
                status="ok",
                fallback_de=fallback_de,
                motivo_fallback=ultimo_motivo,
                privado=not prov.externo
            )

        except Exception as e:
            lat_ms = (time.perf_counter() - t0) * 1000.0
            msg_erro = f"{type(e).__name__}: {str(e)[:150]}"
            logger.warning("Falha no provedor %s: %s", prov.nome, msg_erro)

            fallback_de.append(prov.nome)
            ultimo_motivo = f"{prov.nome} falhou ({msg_erro})"

            _registrar_metrica(
                etapa=etapa,
                provedor=prov.nome,
                modelo="falha",
                latencia_ms=lat_ms,
                tokens_in=tokens_in,
                tokens_out=0,
                status="falha",
                externo=prov.externo,
                doc_id=doc_id,
                motivo_fallback=msg_erro
            )

    # 4. Nenhum provedor da cadeia atendeu com sucesso
    lat_total = (time.perf_counter() - t_global_0) * 1000.0

    if privado_ativo or (sensivel and not permitir_nuvem):
        # Bloqueio de privacidade
        msg_bloqueio = (
            "🔒 [MODO PRIVADO ATIVO]: Documento ou pergunta contém dados sensíveis. "
            "O envio para nuvem está bloqueado e nenhum motor local (Ollama ou Vulkan localhost:8080) respondeu. "
            "Inicie o Ollama local (`ollama serve`) ou execute llama-server com Vulkan."
        )
        _registrar_metrica(
            etapa=etapa,
            provedor="bloqueado_privacidade",
            modelo="nenhum",
            latencia_ms=lat_total,
            tokens_in=tokens_in,
            tokens_out=0,
            status="bloqueado_privacidade",
            externo=False,
            doc_id=doc_id,
            motivo_fallback=ultimo_motivo or "Bloqueio por privacidade de dados"
        )
        return RespostaLLM(
            texto=msg_bloqueio,
            provedor="bloqueado_privado",
            modelo="nenhum",
            latencia_ms=lat_total,
            tokens_in=tokens_in,
            tokens_out=0,
            status="bloqueado_privacidade",
            fallback_de=fallback_de,
            motivo_fallback=ultimo_motivo or "bloqueio_privacidade",
            privado=True
        )

    # Falha geral (nenhum disponível / todas as chaves falharam)
    msg_falha = "⚠️ Nenhum motor de IA disponível no momento (motores locais offline e provedores de nuvem indisponíveis)."
    _registrar_metrica(
        etapa=etapa,
        provedor="nenhum",
        modelo="indisponivel",
        latencia_ms=lat_total,
        tokens_in=tokens_in,
        tokens_out=0,
        status="falha",
        externo=False,
        doc_id=doc_id,
        motivo_fallback=ultimo_motivo or "nenhum_provedor_disponivel"
    )
    return RespostaLLM(
        texto=msg_falha,
        provedor="nenhum",
        modelo="indisponivel",
        latencia_ms=lat_total,
        tokens_in=tokens_in,
        tokens_out=0,
        status="falha",
        fallback_de=fallback_de,
        motivo_fallback=ultimo_motivo or "todos_falharam",
        privado=privado_ativo
    )


def _registrar_metrica(
    etapa: str,
    provedor: str,
    modelo: str,
    latencia_ms: float,
    tokens_in: int,
    tokens_out: int,
    status: str,
    externo: bool = False,
    doc_id: Optional[int] = None,
    motivo_fallback: str = ""
) -> None:
    """Invoca registro de métricas de forma resiliente."""
    try:
        from .metricas import registrar
        registrar(
            etapa=etapa,
            provedor=provedor,
            modelo=modelo,
            latencia_ms=latencia_ms,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            status=status,
            externo=externo,
            doc_id=doc_id,
            motivo_fallback=motivo_fallback
        )
    except Exception:
        pass
