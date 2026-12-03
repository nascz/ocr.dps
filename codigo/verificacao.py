"""Avaliação determinística de integridade do texto OCR e revisão contextual fiel por IA.

Calcula um score barato (0.0 a 1.0) combinando:
1. Confiança média reportada pelo motor OCR (por palavra, passada única TSV).
2. Proporção de palavras acima do limiar mínimo de confiança.
3. Proporção de tokens plausíveis em português (heurística lexical + antianomalia OCR).
4. Proporção de linhas limpas (sem ruído de borda/símbolos).

Identifica apenas as linhas suspeitas para revisão direcionada por IA local com
contexto de vizinhança (1 linha antes/depois) protegida pelo Guardião de Dígitos.
"""
from __future__ import annotations

import logging
import os
import re
import time
from typing import Any, Dict, List, Optional, Set

logger = logging.getLogger(__name__)

# Pesos ajustáveis do score composto (somam 1.0 quando há confiança por palavra)
PESO_CONFIANCA_MEDIA: float = 0.35
PESO_PALAVRAS_CONFIAVEIS: float = 0.25
PESO_TOKENS_PLAUSIVEIS: float = 0.25
PESO_LINHAS_LIMPAS: float = 0.15

# Limiar padrão de confiança por palavra (0-100)
LIMIAR_CONFIANCA_PALAVRA: float = 60.0

_REGEX_TOKEN_PLAUSIVEL = re.compile(
    r"^(?:[a-zA-ZáéíóúâêîôûãõçÁÉÍÓÚÂÊÎÔÛÃÕÇ]{2,28}"
    r"|\d+(?:[.,/:-]\d+)*[%º°ª]?"
    r"|[a-zA-Z]{1,4}\.?)$"
)
_REGEX_LETRAS_DIGITOS = re.compile(r"[a-zA-Z0-9áéíóúâêîôûãõçÁÉÍÓÚÂÊÎÔÛÃÕÇ]")
_REGEX_MISTO_ANOMALO = re.compile(r"(?=.*\d)(?=.*[a-zA-Z]{2})")
_REGEX_CAIXA_MISTA_MEIO = re.compile(r"[a-záéíóúâêîôûãõç][A-ZÁÉÍÓÚÂÊÎÔÛÃÕÇ]|[A-ZÁÉÍÓÚÂÊÎÔÛÃÕÇ]{2,}[a-záéíóúâêîôûãõç]+[A-ZÁÉÍÓÚÂÊÎÔÛÃÕÇ]")
_REGEX_SIGLA_ALFANUM_VALIDA = re.compile(r"^(?:[A-Z]{1,4}\d{1,3}|\d{1,3}[A-Zªº°]{1,2}|[vV]\d+(?:\.\d+)*)$")

_VOCAB_DOCUMENTO_PT: Set[str] = {
    "de", "da", "do", "das", "dos", "em", "no", "na", "nos", "nas", "e", "o", "a", "os", "as",
    "para", "por", "com", "sem", "sob", "entre", "ao", "aos", "pelo", "pela", "seu", "sua",
    "nome", "filiacao", "naturalidade", "data", "nascimento", "expedicao", "validade", "cpf",
    "rg", "cnh", "uf", "doc", "identidade", "registro", "geral", "orgao", "emissor", "titular",
    "assinatura", "diretor", "carteira", "nacional", "habilitacao", "permissao", "dirigir",
    "valida", "todo", "territorio", "republica", "federativa", "brasil", "estado", "mato", "grosso",
    "secretaria", "seguranca", "publica", "instituto", "identificacao", "prefeitura", "municipal",
    "municipio", "certidao", "obito", "casamento", "falecimento", "declaracao", "cartorio",
    "historico", "escolar", "matricula", "boletim", "diploma", "certificado", "frequencia",
    "aluno", "curso", "disciplina", "nota", "media", "carga", "horaria", "aprovado", "reprovado",
    "universidade", "escola", "faculdade", "servidor", "lotado", "autorizo", "departamento",
}

_VOCAB_CACHE: Optional[Set[str]] = None


def _carregar_vocabulario_opcional() -> Set[str]:
    """Carrega léxico embutido + arquivos opcionais .txt em dados/ (se existirem)."""
    global _VOCAB_CACHE
    if _VOCAB_CACHE is not None:
        return _VOCAB_CACHE

    palavras: Set[str] = set(_VOCAB_DOCUMENTO_PT)
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    dados_dir = os.path.join(raiz, "dados")
    if os.path.isdir(dados_dir):
        for nome in os.listdir(dados_dir):
            if nome.endswith(".txt"):
                caminho = os.path.join(dados_dir, nome)
                try:
                    with open(caminho, "r", encoding="utf-8", errors="ignore") as f:
                        for linha in f:
                            w = linha.strip().lower()
                            if w:
                                palavras.add(w)
                except Exception:
                    pass

    _VOCAB_CACHE = palavras
    return _VOCAB_CACHE


def _token_plausivel(token: str, vocabulario: Set[str]) -> bool:
    """Verifica se um token parece uma palavra válida em português, sigla ou número."""
    limpo = token.strip(".,;:!?()[]{}\"'`“”-_/|")
    if not limpo:
        return False

    low = limpo.lower()
    if vocabulario and low in vocabulario:
        return True

    # Detectar troca típica de OCR: dígitos misturados no meio de palavra (ex.: 1UDUGERTO, R3GISTRO)
    if _REGEX_MISTO_ANOMALO.search(limpo) and not _REGEX_SIGLA_ALFANUM_VALIDA.match(limpo):
        return False

    # Detectar caixa mista bizarra dentro da palavra (ex.: VAUdA, nOmE)
    if len(limpo) >= 3 and _REGEX_CAIXA_MISTA_MEIO.search(limpo):
        return False

    if not _REGEX_TOKEN_PLAUSIVEL.match(limpo):
        return False

    if limpo.isalpha():
        # Evitar sequências aleatórias de 4+ letras sem vogais ou grupos de 4+ consoantes em palavra longa
        if len(limpo) >= 4 and not re.search(r"[aeiouáéíóúâêîôûãõAEIOUÁÉÍÓÚÂÊÎÔÛÃÕ]", limpo):
            if not (limpo.isupper() and len(limpo) <= 4):
                return False
        if len(limpo) >= 6 and re.search(r"[bcdfghjklmnpqrstvwxyz]{4,}", low):
            return False

    return True


def _linha_ruidosa(linha: str) -> bool:
    """Identifica se uma linha não-vazia contém excesso de símbolos/ruído de OCR."""
    s = linha.strip()
    if not s:
        return False
    alfa_num = len(_REGEX_LETRAS_DIGITOS.findall(s))
    if alfa_num == 0:
        return True
    ratio = alfa_num / len(s)
    if ratio < 0.50:
        return True
    if re.search(r"([^\w\s])\1{4,}", s):
        return True
    return False


def avaliar(
    texto: str,
    palavras_confianca: Optional[List[Dict[str, Any]]] = None,
    *,
    limiar_palavra: float = LIMIAR_CONFIANCA_PALAVRA,
    doc_id: Optional[int] = None,
    registrar_metrica: bool = True,
) -> Dict[str, Any]:
    """Avalia a integridade do texto OCR e retorna score (0-1), status e linhas suspeitas."""
    t0 = time.perf_counter()

    if not texto or not texto.strip():
        return {
            "score": 0.0,
            "integridade_status": "BAIXA",
            "confianca_media": 0.0,
            "pct_palavras_baixa_conf": 100.0,
            "qtd_palavras_baixa_conf": 0,
            "proporcao_tokens_plausiveis": 0.0,
            "proporcao_linhas_ruido": 1.0,
            "linhas_suspeitas": [],
            "precisa_revisao": True,
        }

    vocabulario = _carregar_vocabulario_opcional()
    linhas = [ln for ln in texto.splitlines() if ln.strip()]

    # Indexar palavras de baixa confiança reportadas pelo motor OCR
    palavras_baixa_conf: Set[str] = set()
    confs: List[float] = []
    if palavras_confianca:
        for p in palavras_confianca:
            if not isinstance(p, dict) or p.get("conf") is None:
                continue
            c_val = float(p.get("conf", 0.0))
            confs.append(c_val)
            w_txt = str(p.get("texto", "")).strip()
            if c_val < limiar_palavra and len(w_txt) >= 3:
                palavras_baixa_conf.add(w_txt.lower())

    linhas_suspeitas: List[Dict[str, Any]] = []
    qtd_linhas_ruido = 0

    for idx, linha in enumerate(linhas, start=1):
        motivos: List[str] = []
        if _linha_ruidosa(linha):
            qtd_linhas_ruido += 1
            motivos.append("ruido_simbolos")

        tokens_ln = linha.split()
        if tokens_ln:
            tokens_status = [_token_plausivel(tk, vocabulario) for tk in tokens_ln]
            plaus_ln = sum(1 for ok in tokens_status if ok)
            ratio_ok = plaus_ln / len(tokens_ln)
            tem_anomalia_forte = any(
                (_REGEX_MISTO_ANOMALO.search(tk.strip(".,;:!?()[]{}\"'`“”-_/|"))
                 and not _REGEX_SIGLA_ALFANUM_VALIDA.match(tk.strip(".,;:!?()[]{}\"'`“”-_/|")))
                or _REGEX_CAIXA_MISTA_MEIO.search(tk.strip(".,;:!?()[]{}\"'`“”-_/|"))
                for tk in tokens_ln
            )
            if ratio_ok < 0.55 or (tem_anomalia_forte and plaus_ln < len(tokens_ln)):
                motivos.append("tokens_implausiveis")

            if palavras_baixa_conf:
                tem_baixa = any(tk.lower() in palavras_baixa_conf for tk in tokens_ln)
                if tem_baixa and "baixa_confianca_ocr" not in motivos:
                    qtd_b = sum(1 for tk in tokens_ln if tk.lower() in palavras_baixa_conf)
                    if qtd_b >= 2 or plaus_ln < len(tokens_ln):
                        motivos.append("baixa_confianca_ocr")

        if motivos:
            linhas_suspeitas.append({
                "numero": idx,
                "texto": linha.strip(),
                "motivos": motivos,
            })

    prop_linhas_ruido = qtd_linhas_ruido / len(linhas) if linhas else 0.0
    prop_linhas_limpas = 1.0 - prop_linhas_ruido

    todos_tokens = texto.split()
    if todos_tokens:
        plausiveis = sum(1 for tk in todos_tokens if _token_plausivel(tk, vocabulario))
        prop_tokens_plausiveis = plausiveis / len(todos_tokens)
    else:
        prop_tokens_plausiveis = 0.0

    qtd_baixa = 0
    if confs:
        conf_media = sum(confs) / len(confs)
        qtd_baixa = sum(1 for c in confs if c < limiar_palavra)
        pct_baixa = (qtd_baixa / len(confs)) * 100.0
        prop_palavras_ok = 1.0 - (qtd_baixa / len(confs))

        score = (
            PESO_CONFIANCA_MEDIA * (conf_media / 100.0)
            + PESO_PALAVRAS_CONFIAVEIS * prop_palavras_ok
            + PESO_TOKENS_PLAUSIVEIS * prop_tokens_plausiveis
            + PESO_LINHAS_LIMPAS * prop_linhas_limpas
        )
    else:
        conf_media = 0.0
        pct_baixa = 0.0
        soma_pesos_texto = PESO_TOKENS_PLAUSIVEIS + PESO_LINHAS_LIMPAS
        score = (
            (PESO_TOKENS_PLAUSIVEIS / soma_pesos_texto) * prop_tokens_plausiveis
            + (PESO_LINHAS_LIMPAS / soma_pesos_texto) * prop_linhas_limpas
        )

    score = round(max(0.0, min(1.0, score)), 3)
    lat_ms = (time.perf_counter() - t0) * 1000.0

    if score >= 0.85 and not linhas_suspeitas:
        status_int = "ALTA"
    elif score >= 0.65:
        status_int = "MEDIA"
    else:
        status_int = "BAIXA"

    resultado = {
        "score": score,
        "integridade_status": status_int,
        "confianca_media": round(conf_media, 2),
        "pct_palavras_baixa_conf": round(pct_baixa, 2),
        "qtd_palavras_baixa_conf": qtd_baixa,
        "proporcao_tokens_plausiveis": round(prop_tokens_plausiveis, 3),
        "proporcao_linhas_ruido": round(prop_linhas_ruido, 3),
        "linhas_suspeitas": linhas_suspeitas,
        "precisa_revisao": score < 0.75 or len(linhas_suspeitas) > 0,
    }

    if registrar_metrica:
        try:
            from . import metricas
            metricas.registrar(
                etapa="verificacao",
                provedor="heuristica",
                doc_id=doc_id,
                latencia_ms=lat_ms,
                status="ok",
                extra={
                    "score": score,
                    "integridade_status": status_int,
                    "qtd_linhas_suspeitas": len(linhas_suspeitas),
                },
            )
        except Exception:
            pass

    return resultado


def _linha_fiel_ao_original(original: str, corrigida: str) -> bool:
    """Guardião determinístico anti-alucinação: garante fidelidade estrita ao documento."""
    orig = original.strip()
    corr = corrigida.strip()
    if not orig or not corr:
        return False

    # 1. Qualquer sequência numérica (CPF, RG, dígitos verificadores, datas, notas) deve permanecer idêntica
    nums_orig = re.findall(r"\d+", orig)
    nums_corr = re.findall(r"\d+", corr)
    if nums_orig != nums_corr:
        return False

    # 2. Variação de comprimento máxima de 28% (evita reescritas ou resumos)
    diff_tam = abs(len(corr) - len(orig)) / float(max(len(orig), 1))
    if diff_tam > 0.28:
        return False

    # 3. Similaridade de caracteres mínima de 72%
    try:
        from rapidfuzz import fuzz
        if fuzz.ratio(orig.lower(), corr.lower()) < 72.0:
            return False
    except ImportError:
        import difflib
        if difflib.SequenceMatcher(None, orig.lower(), corr.lower()).ratio() < 0.72:
            return False

    return True


def _parse_sugestoes_ia(raw_text: str) -> Dict[str, str]:
    """Extrai mapa {id_linha: texto_corrigido} tolerando objeto ou lista JSON."""
    import json

    if not raw_text:
        return {}

    limpo = re.sub(r"```(?:json)?", "", raw_text).replace("```", "").strip()
    resultado: Dict[str, str] = {}

    for abertura, fechamento in (("{", "}"), ("[", "]")):
        ini = limpo.find(abertura)
        fim = limpo.rfind(fechamento)
        if ini != -1 and fim > ini:
            try:
                obj = json.loads(limpo[ini: fim + 1])
            except Exception:
                continue
            if isinstance(obj, dict):
                for k, v in obj.items():
                    if isinstance(v, str):
                        resultado[str(k).strip()] = v
                    elif isinstance(v, dict):
                        txt_v = v.get("corrigida") or v.get("alvo") or v.get("texto")
                        if isinstance(txt_v, str):
                            resultado[str(k).strip()] = txt_v
                if resultado:
                    return resultado
            elif isinstance(obj, list):
                for item in obj:
                    if isinstance(item, dict) and "id" in item:
                        txt_v = item.get("corrigida") or item.get("alvo") or item.get("texto")
                        if isinstance(txt_v, str):
                            resultado[str(item["id"]).strip()] = txt_v
                if resultado:
                    return resultado
    return resultado


def revisar_linhas_com_ia(
    texto: str,
    linhas_suspeitas: Optional[List[Dict[str, Any]]] = None,
    *,
    doc_id: Optional[int] = None,
) -> tuple[str, Dict[str, Any]]:
    """Revisa linhas com falha óptica usando IA local + contexto vizinho + Guardião de Dígitos."""
    import json

    if not texto or not texto.strip():
        return texto, {
            "linhas_corrigidas": 0,
            "rejeitadas_guardiao": 0,
            "provedor": "nenhum",
            "taxa_preservacao_numerica": True,
        }

    if linhas_suspeitas is None:
        av = avaliar(texto, doc_id=doc_id, registrar_metrica=False)
        linhas_suspeitas = av.get("linhas_suspeitas", [])

    linhas_nao_vazias = [ln.strip() for ln in texto.splitlines() if ln.strip()]
    alvos: Dict[str, str] = {}
    linhas_prompt: List[str] = []

    # Priorizar linhas com anomalia léxica / símbolos antes de baixa confiança pura (máx 6 linhas)
    ordenadas = sorted(
        list(linhas_suspeitas or []),
        key=lambda it: (0 if "tokens_implausiveis" in it.get("motivos", []) else 1, int(it.get("numero", 0))),
    )

    for item in ordenadas:
        idx = int(item.get("numero", 0))
        conteudo_ln = str(item.get("texto", "")).strip()
        letras = re.findall(r"[a-zA-ZáéíóúâêîôûãõçÁÉÍÓÚÂÊÎÔÛÃÕÇ]", conteudo_ln)
        if 1 <= idx <= len(linhas_nao_vazias) and len(letras) >= 4 and len(alvos) < 6:
            k_str = str(idx)
            alvos[k_str] = conteudo_ln
            antes = linhas_nao_vazias[idx - 2][:60] if idx >= 2 else "-"
            depois = linhas_nao_vazias[idx][:60] if idx < len(linhas_nao_vazias) else "-"
            linhas_prompt.append(f"[{k_str}] (antes: {antes} | depois: {depois}) -> {conteudo_ln}")

    if not alvos:
        return texto, {
            "linhas_corrigidas": 0,
            "rejeitadas_guardiao": 0,
            "provedor": "nenhum",
            "taxa_preservacao_numerica": True,
        }

    prompt = (
        "Corrija APENAS erros óbvios de caracteres trocados pelo OCR nas linhas numeradas abaixo (documentos BR).\n"
        "REGRAS: 1) NUNCA altere dígitos/números/datas/CPFs; 2) NÃO reescreva; 3) Se incerto, repita igual.\n"
        'Exemplo entrada: [2] (antes: SECRETARIA DE | depois: NOME) -> C4RTEIRA DE kdentificacho\n'
        'Exemplo saída: {"2": "CARTEIRA DE IDENTIFICACAO"}\n\n'
        "LINHAS:\n" + "\n".join(linhas_prompt) + "\n\n"
        f"Responda APENAS um objeto JSON com as chaves {json.dumps(list(alvos.keys()))}:"
    )

    try:
        from .llm_router import completar
        resp = completar(
            prompt=prompt,
            sensivel=True,
            etapa="ocr_revisao_fiel",
            doc_id=doc_id,
            max_tokens=320,
            temperatura=0.0,
        )
        if not resp or resp.status != "ok" or not resp.texto:
            return texto, {
                "linhas_corrigidas": 0,
                "rejeitadas_guardiao": 0,
                "provedor": getattr(resp, "provedor", "nenhum") if resp else "nenhum",
                "taxa_preservacao_numerica": True,
            }

        sugestoes = _parse_sugestoes_ia(resp.texto)
        if not sugestoes:
            return texto, {
                "linhas_corrigidas": 0,
                "rejeitadas_guardiao": 0,
                "provedor": resp.provedor,
                "taxa_preservacao_numerica": True,
            }
    except Exception:
        return texto, {
            "linhas_corrigidas": 0,
            "rejeitadas_guardiao": 0,
            "provedor": "erro",
            "taxa_preservacao_numerica": True,
        }

    todas_linhas = texto.splitlines()
    mapa_idx_real: Dict[int, int] = {}
    contador_nv = 0
    for pos_real, ln in enumerate(todas_linhas):
        if ln.strip():
            contador_nv += 1
            mapa_idx_real[contador_nv] = pos_real

    corrigidas = 0
    rejeitadas = 0
    for k_str, nova_ln in sugestoes.items():
        k_norm = str(k_str).strip()
        if k_norm not in alvos or not isinstance(nova_ln, str):
            continue
        orig_ln = alvos[k_norm]
        if nova_ln.strip() == orig_ln.strip():
            continue
        if _linha_fiel_ao_original(orig_ln, nova_ln):
            pos_real = mapa_idx_real.get(int(k_norm))
            if pos_real is not None:
                todas_linhas[pos_real] = nova_ln.strip()
                corrigidas += 1
        else:
            rejeitadas += 1

    return "\n".join(todas_linhas), {
        "linhas_corrigidas": corrigidas,
        "rejeitadas_guardiao": rejeitadas,
        "provedor": resp.provedor,
        "taxa_preservacao_numerica": True,
    }
