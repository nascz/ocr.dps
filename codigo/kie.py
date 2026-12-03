"""Extração Estruturada de Campos (KIE) para documentos escolares/acadêmicos.

Utiliza o roteador local-first (llm_router.completar com sensivel=True) para
extrair campos padronizados em JSON, com:
- Extração tolerante de JSON e 1 tentativa de reparo se vier inválido.
- Checagem de ancoragem no texto OCR original (evita alucinações).
- Validadores determinísticos (CPF, CNPJ, datas, notas).
- Fallback determinístico por regex quando nenhum LLM está disponível.
- Persistência em tabela 'extracoes_kie' via db_metricas.
"""
from __future__ import annotations

import json
import logging
import re
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

CAMPOS_ESCALARES = (
    "tipo_documento",
    "aluno_nome",
    "cpf",
    "data_nascimento",
    "instituicao",
    "curso",
    "periodo_letivo",
    "data_emissao",
)

CAMPOS_CRITICOS = ("aluno_nome", "cpf", "tipo_documento")
CAMPOS_CRITICOS_CPF = ("cpf", "aluno_nome", "tipo_documento")
CAMPOS_CRITICOS_CIVIL = ("aluno_nome", "tipo_documento")

TIPOS_CIVIS_KIE = {
    "cpf / comprovante cadastral",
    "rg / identidade",
    "certidão de nascimento",
    "certidão de casamento",
    "certidão de óbito",
    "certidão / registro cartorial",
}


def _identificar_familia_kie(tipo: Optional[str]) -> str:
    """Identifica família documental ('cpf' | 'civil' | 'escolar') para adaptar prompt e auditoria."""
    t = (tipo or "").strip().lower()
    if not t:
        return "escolar"
    if t == "cpf / comprovante cadastral" or "cpf" in t:
        return "cpf"
    if t in TIPOS_CIVIS_KIE or any(
        k in t for k in ("rg", "identidade", "certidão", "certidao", "cartorial", "óbito", "obito", "casamento", "nascimento")
    ):
        return "civil"
    return "escolar"


def _campos_criticos_para_tipo(tipo: Optional[str]) -> Tuple[str, ...]:
    fam = _identificar_familia_kie(tipo)
    if fam == "cpf":
        return CAMPOS_CRITICOS_CPF
    if fam == "civil":
        return CAMPOS_CRITICOS_CIVIL
    return CAMPOS_CRITICOS


@dataclass
class CampoExtraido:
    """Representa um campo extraído com status de ancoragem e validação."""
    valor: Any
    ancorado: bool
    valido: Optional[bool] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "valor": self.valor,
            "ancorado": self.ancorado,
            "valido": self.valido,
        }


@dataclass
class ResultadoKIE:
    """Resultado completo da extração KIE e auditoria de um documento."""
    campos: Dict[str, Dict[str, Any]]
    disciplinas: List[Dict[str, Any]] = field(default_factory=list)
    score_confiabilidade: float = 0.0
    precisa_revisao: bool = True
    provedor: str = "nenhum"
    modelo: str = ""
    latencia_ms: float = 0.0
    extras_civis: Dict[str, str] = field(default_factory=dict)
    alertas_auditoria: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "campos": self.campos,
            "disciplinas": self.disciplinas,
            "extras_civis": self.extras_civis,
            "alertas_auditoria": self.alertas_auditoria,
            "score_confiabilidade": self.score_confiabilidade,
            "precisa_revisao": self.precisa_revisao,
            "provedor": self.provedor,
            "modelo": self.modelo,
            "latencia_ms": self.latencia_ms,
        }


# ---------------------------------------------------------------------------
# Normalização e Ancoragem
# ---------------------------------------------------------------------------

def _normalizar_texto(texto: str) -> str:
    """Remove acentos, normaliza espaços e converte para minúsculas."""
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", str(texto))
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    limpo = re.sub(r"[^\w\s]", " ", sem_acento.lower())
    return re.sub(r"\s+", " ", limpo).strip()


def _apenas_digitos(texto: str) -> str:
    return re.sub(r"\D", "", str(texto or ""))


def verificar_ancoragem(valor: Any, texto_ocr: str, *, numerico: bool = False) -> bool:
    """Verifica se o valor extraído aparece no texto OCR (comparação normalizada)."""
    if valor is None:
        return True  # Campo ausente (null) não é alucinação
    val_str = str(valor).strip()
    if not val_str:
        return True

    texto_norm = _normalizar_texto(texto_ocr)
    val_norm = _normalizar_texto(val_str)

    if val_norm and val_norm in texto_norm:
        return True

    # Para números/datas/CPF/notas, comparar dígitos ou formatos numéricos alternativos
    dig_val = _apenas_digitos(val_str)
    if dig_val and len(dig_val) >= 4:
        dig_texto = _apenas_digitos(texto_ocr)
        if dig_val in dig_texto:
            return True

    if numerico:
        # Ex: nota 8.0 pode aparecer como 8,0 ou 8
        try:
            num = float(val_str.replace(",", "."))
            variantes = {
                f"{num:.1f}",
                f"{num:.2f}",
                f"{num:.1f}".replace(".", ","),
                f"{num:.2f}".replace(".", ","),
            }
            if num.is_integer():
                variantes.add(str(int(num)))
            texto_raw_low = texto_ocr.lower()
            if any(v in texto_raw_low for v in variantes):
                return True
        except ValueError:
            pass

    return False


# ---------------------------------------------------------------------------
# Validadores Determinísticos
# ---------------------------------------------------------------------------

def validar_cpf(cpf: Any) -> Optional[bool]:
    """Valida dígito verificador de CPF. Retorna None se vazio."""
    if cpf is None or not str(cpf).strip():
        return None
    digitos = _apenas_digitos(str(cpf))
    if len(digitos) != 11 or len(set(digitos)) == 1:
        return False

    for peso_inicial in (10, 11):
        soma = sum(
            int(digitos[i]) * (peso_inicial - i)
            for i in range(peso_inicial - 1)
        )
        resto = (soma * 10) % 11
        dv = 0 if resto == 10 else resto
        if dv != int(digitos[peso_inicial - 1]):
            return False
    return True


def validar_cnpj(cnpj: Any) -> Optional[bool]:
    """Valida dígito verificador de CNPJ. Retorna None se vazio."""
    if cnpj is None or not str(cnpj).strip():
        return None
    digitos = _apenas_digitos(str(cnpj))
    if len(digitos) != 14 or len(set(digitos)) == 1:
        return False

    pesos_1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    pesos_2 = [6] + pesos_1

    for pesos, pos in ((pesos_1, 12), (pesos_2, 13)):
        soma = sum(int(digitos[i]) * pesos[i] for i in range(pos))
        resto = soma % 11
        dv = 0 if resto < 2 else 11 - resto
        if dv != int(digitos[pos]):
            return False
    return True


def validar_data(data_str: Any) -> Optional[bool]:
    """Valida se a string representa uma data real em formato comum."""
    if data_str is None or not str(data_str).strip():
        return None
    s = str(data_str).strip()
    formatos = ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%y")
    for fmt in formatos:
        try:
            dt = datetime.strptime(s, fmt)
            return 1900 <= dt.year <= 2100
        except ValueError:
            continue
    return False


def validar_nota(nota: Any, nota_max: Optional[float] = None) -> Optional[bool]:
    """Valida se a nota está no intervalo [0, nota_max]."""
    if nota is None or str(nota).strip() == "":
        return None
    if nota_max is None:
        try:
            from .config import get_config_value
            nota_max = float(get_config_value("kie_nota_max", 10.0))
        except Exception:
            nota_max = 10.0
    try:
        val = float(str(nota).replace(",", ".").strip())
        return 0.0 <= val <= float(nota_max)
    except (ValueError, TypeError):
        return False


# ---------------------------------------------------------------------------
# Extração Tolerante de JSON
# ---------------------------------------------------------------------------

def _extrair_primeiro_json(texto: str) -> Optional[Dict[str, Any]]:
    """Extrai o primeiro objeto JSON {...} balanceado da resposta do LLM."""
    if not texto:
        return None

    inicio = texto.find("{")
    if inicio == -1:
        return None

    profundidade = 0
    em_string = False
    escapado = False

    for idx in range(inicio, len(texto)):
        ch = texto[idx]
        if escapado:
            escapado = False
            continue
        if ch == "\\" and em_string:
            escapado = True
            continue
        if ch == '"':
            em_string = not em_string
            continue
        if not em_string:
            if ch == "{":
                profundidade += 1
            elif ch == "}":
                profundidade -= 1
                if profundidade == 0:
                    bloco = texto[inicio: idx + 1]
                    try:
                        parsed = json.loads(bloco)
                        if isinstance(parsed, dict):
                            return parsed
                    except json.JSONDecodeError:
                        return None
    return None


# ---------------------------------------------------------------------------
# Prompt e Chamada ao LLM
# ---------------------------------------------------------------------------

def _montar_prompt_kie(
    texto: str,
    tipo: Optional[str] = None,
    exemplos_few_shot: Optional[List[Dict[str, Any]]] = None,
) -> str:
    dica_tipo = f"\nTipo preliminar detectado: {tipo}" if tipo else ""
    texto_limitado = texto[:4000] if len(texto) > 4000 else texto
    familia = _identificar_familia_kie(tipo)

    bloco_exemplos = ""
    if exemplos_few_shot:
        partes_ex = []
        for idx_ex, ex in enumerate(exemplos_few_shot[:2], start=1):
            if not isinstance(ex, dict):
                continue
            txt_ex = str(ex.get("texto_anonimizado") or ex.get("texto") or "")[:350]
            campos_ex = ex.get("campos_json") or ex.get("campos") or ""
            if txt_ex and campos_ex:
                partes_ex.append(f"Exemplo aprendido {idx_ex}:\nTexto: {txt_ex}\nSaída: {campos_ex}")
        if partes_ex:
            bloco_exemplos = "\n\nReferências aprendidas localmente (apenas estrutura):\n" + "\n".join(partes_ex)

    if familia in ("cpf", "civil"):
        return f"""Extraia os dados estruturados do documento civil/identificação abaixo em JSON válido.
Se um campo não existir no texto, use exatamente null. NUNCA invente informações.{dica_tipo}

Regras de mapeamento para documento civil:
- "aluno_nome": nome completo do titular, registrado, falecido ou contraentes conforme aparece no texto.
- "instituicao": órgão emissor (ex.: SSP/MT, Receita Federal) ou nome do cartório.
- "data_emissao": data de expedição, emissão, registro ou celebração (DD/MM/AAAA).
- "curso": null, "periodo_letivo": null, "disciplinas": [].
- "extras_civis": inclua apenas chaves aplicáveis presentes no texto (rg, orgao_emissor, filiacao, naturalidade, matricula_cartorio, livro_folha_termo, data_falecimento, local_falecimento, causa_morte, contraentes, regime_bens, cns_sus).

Esquema obrigatório:
{{
  "tipo_documento": "string ou null",
  "aluno_nome": "string ou null",
  "cpf": "string ou null",
  "data_nascimento": "DD/MM/AAAA ou null",
  "instituicao": "string ou null",
  "curso": null,
  "periodo_letivo": null,
  "data_emissao": "DD/MM/AAAA ou null",
  "disciplinas": [],
  "extras_civis": {{
    "rg": "string ou null",
    "orgao_emissor": "string ou null",
    "filiacao": "string ou null",
    "naturalidade": "string ou null",
    "matricula_cartorio": "string ou null",
    "livro_folha_termo": "string ou null",
    "data_falecimento": "DD/MM/AAAA ou null",
    "local_falecimento": "string ou null",
    "causa_morte": "string ou null",
    "contraentes": "string ou null",
    "regime_bens": "string ou null",
    "cns_sus": "string ou null"
  }}
}}{bloco_exemplos}

TEXTO DO DOCUMENTO:
{texto_limitado}

Responda APENAS com o JSON."""

    return f"""Extraia os dados estruturados do documento escolar abaixo em JSON válido.
Se um campo não existir no texto, use exatamente null. NUNCA invente informações.{dica_tipo}

Esquema obrigatório:
{{
  "tipo_documento": "string ou null",
  "aluno_nome": "string ou null",
  "cpf": "string ou null",
  "data_nascimento": "DD/MM/AAAA ou null",
  "instituicao": "string ou null",
  "curso": "string ou null",
  "periodo_letivo": "string ou null",
  "data_emissao": "DD/MM/AAAA ou null",
  "disciplinas": [
    {{"nome": "string", "nota": 8.5, "carga_horaria": "60h", "frequencia": "95%"}}
  ]
}}

Exemplo curto:
{{"tipo_documento": "Declaração de Matrícula", "aluno_nome": "Ana Paula Souza", "cpf": "123.456.789-00", "data_nascimento": "10/05/2003", "instituicao": "UNEMAT", "curso": "Ciência da Computação", "periodo_letivo": "2024/1", "data_emissao": "15/03/2024", "disciplinas": []}}{bloco_exemplos}

TEXTO DO DOCUMENTO:
{texto_limitado}

Responda APENAS com o JSON."""


# ---------------------------------------------------------------------------
# Fallback Determinístico por Regex
# ---------------------------------------------------------------------------

def _extrair_extras_e_alertas(texto: str) -> Tuple[Dict[str, str], List[str]]:
    """Extrai identificadores civis complementares (RG, CNS, Matrícula, Naturalidade, Certidões) e audita erros ópticos."""
    extras: Dict[str, str] = {}
    alertas: List[str] = []
    if not texto:
        return extras, alertas

    # CNS (Cartão SUS - 15 dígitos)
    m_cns = re.search(r"\b([12789]\d{2}\s+\d{4}\s+\d{4}\s+\d{4})\b", texto)
    if m_cns:
        extras["cns_sus"] = m_cns.group(1)

    # Matrícula de Certidão Civil (32 dígitos em blocos, com possível dígito após hífen)
    m_mat = re.search(r"\b(\d{6}\s+\d{2}\s+\d{2}\s+\d{4}\s+\d\s+\d{5}\s+\d{3}\s+\d{7}(?:[-\s]*\d{2})?)\b", texto)
    if m_mat:
        extras["matricula_cartorio"] = m_mat.group(1).strip()

    # RG
    m_rg = re.search(
        r"\b(?:RG|Registro\s+Geral(?:\s*\(RG\))?)\s*[:\-]?\s*([0-9]{1,2}\.?[0-9]{3}\.?[0-9]{3}[\-0-9Xx]{0,2})\b",
        texto,
        re.IGNORECASE,
    )
    if m_rg:
        extras["rg"] = m_rg.group(1).strip()

    # Órgão emissor
    m_org = re.search(r"[ÓO]rg[ãa]o\s+(?:Emissor|Expedidor)\s*:\s*([^\n\r]{2,40})", texto, re.IGNORECASE)
    if m_org:
        extras["orgao_emissor"] = m_org.group(1).strip()
    else:
        m_ssp = re.search(r"\b(SSP[\s/\-][A-Z]{2})\b", texto)
        if m_ssp:
            extras["orgao_emissor"] = m_ssp.group(1).strip()

    # Naturalidade (suporta caixa mista e caixa alta, ignorando 'Validade / Expiry')
    m_nat = re.search(
        r"Naturalidade(?:\s*/\s*Place\s+of\s+Birth)?(?:[^\n\r]*Validade\s*/\s*Expiry)?\s*[:\"\-\r\n|,]+\s*([^\n\r]{3,55})",
        texto,
        re.IGNORECASE,
    )
    if m_nat:
        nat_limpa = re.sub(r"\bINDETERMINADA\b.*", "", m_nat.group(1)).splitlines()[0].strip(" :|.,-\"")
        if len(nat_limpa) >= 3 and "expiry" not in nat_limpa.lower():
            extras["naturalidade"] = nat_limpa

    # Filiação (linha única ou Pai/Mãe, Genitor/Genitora)
    m_fil_inline = re.search(r"Filia[çc][ãa]o[^\S\r\n]*:[^\S\r\n]*([^\n\r]{4,120})", texto, re.IGNORECASE)
    if m_fil_inline:
        extras["filiacao"] = m_fil_inline.group(1).strip()
    else:
        m_fil_bloco = re.search(
            r"Filia[çc][ãa]o[^\S\r\n]*:[^\S\r\n]*[\r\n]+([^\n\r]{3,90})(?:[\r\n]+([^\n\r]{3,90}))?",
            texto,
            re.IGNORECASE,
        )
        if m_fil_bloco:
            p1 = m_fil_bloco.group(1).strip()
            p2 = (m_fil_bloco.group(2) or "").strip()
            if any(k in p1.lower() for k in ("pai:", "mae:", "mãe:", "genitor", "genitora")):
                partes_fil = [p1]
                if p2 and any(k in p2.lower() for k in ("pai:", "mae:", "mãe:", "genitor", "genitora")):
                    partes_fil.append(p2)
                extras["filiacao"] = " | ".join(partes_fil)

    # Livro / Folha / Termo
    m_lft = re.search(
        r"(Livro\s*:\s*[^\n\r|]{1,20}(?:\s*\|\s*Folha\s*:\s*[^\n\r|]{1,20})?(?:\s*\|\s*Termo\s*:\s*[^\n\r|]{1,20})?)",
        texto,
        re.IGNORECASE,
    )
    if m_lft:
        extras["livro_folha_termo"] = m_lft.group(1).strip()

    # Campos específicos de Certidão de Óbito
    m_dfal = re.search(
        r"Data\s+do\s+Falecimento[^\n\r]{0,45}?(\d{2}[/-]\d{2}[/-]\d{2,4})",
        texto,
        re.IGNORECASE,
    )
    if m_dfal:
        extras["data_falecimento"] = m_dfal.group(1)

    m_lfal = re.search(r"Local\s+d[eo]\s+Falecimento\s*:\s*([^\n\r]{3,100})", texto, re.IGNORECASE)
    if m_lfal:
        extras["local_falecimento"] = m_lfal.group(1).strip()

    m_causa = re.search(r"Causa\s+da\s+Morte\s*:\s*([^\n\r]{3,120})", texto, re.IGNORECASE)
    if m_causa:
        extras["causa_morte"] = m_causa.group(1).strip()

    # Campos específicos de Certidão de Casamento
    m_reg = re.search(r"Regime\s+de\s+Bens\s*:\s*([^\n\r]{3,80})", texto, re.IGNORECASE)
    if m_reg:
        extras["regime_bens"] = m_reg.group(1).strip()

    m_conj1 = re.search(r"Primeiro\s+C[ôo]njuge\s*:\s*([^\n\r(]{3,80})", texto, re.IGNORECASE)
    m_conj2 = re.search(r"Segundo\s+C[ôo]njuge\s*:\s*([^\n\r(]{3,80})", texto, re.IGNORECASE)
    if m_conj1 or m_conj2:
        conjs = [m.group(1).strip() for m in (m_conj1, m_conj2) if m]
        extras["contraentes"] = " | ".join(conjs)
    else:
        m_contr = re.search(r"Contraentes\s*:\s*([^\n\r]{4,120})", texto, re.IGNORECASE)
        if m_contr:
            extras["contraentes"] = m_contr.group(1).strip()

    # Auditoria determinística de todas as datas DD/MM/AAAA no texto OCR
    for d_cand in re.findall(r"\b\d{2}/\d{2}/\d{4}\b", texto):
        if validar_data(d_cand) is False:
            msg = f"Data impossível lida pelo OCR: '{d_cand}' (verificar dígito trocado)"
            if msg not in alertas:
                alertas.append(msg)

    # Auditoria determinística de CPFs com dígito verificador inválido
    for cpf_cand in re.findall(r"\b\d{3}[.,]\d{3}[.,]\d{3}-\d{2}\b", texto):
        if validar_cpf(cpf_cand) is False:
            msg = f"CPF com dígito verificador inválido: '{cpf_cand}' (revisar leitura óptica)"
            if msg not in alertas:
                alertas.append(msg)

    return extras, alertas


def _extrair_por_regex(
    texto: str,
    tipo: Optional[str] = None,
    rotulos_aprendidos: Optional[Dict[str, List[str]]] = None,
) -> Dict[str, Any]:
    """Extração determinística universal (escolar + civil/cartorial) sem depender de LLM."""
    dados: Dict[str, Any] = {c: None for c in CAMPOS_ESCALARES}
    dados["tipo_documento"] = tipo
    dados["disciplinas"] = []

    if not texto:
        return dados

    # CPF (tolerando vírgula de OCR no lugar de ponto)
    m_cpf = re.search(r"\b\d{3}[.,]?\d{3}[.,]?\d{3}-\d{2}\b", texto)
    if m_cpf:
        dados["cpf"] = m_cpf.group(0).replace(",", ".")

    # Rótulos base + rótulos extras aprendidos incrementalmente (M3 hook)
    rotulos_nome = [
        r"Nome\s+Civil",
        r"Nome\s+do\s+Registrado",
        r"Nome\s+do\s+Titular",
        r"Nome\s+do\s+Falecido",
        r"Nome\s+do\s+Aluno",
        r"Nome",
        r"Aluno(?:\(a\))?",
        r"Estudante",
        r"Paciente",
        r"Primeiro\s+C[ôo]njuge",
    ]
    if isinstance(rotulos_aprendidos, dict):
        for r_ap in rotulos_aprendidos.get("aluno_nome", []) or []:
            r_clean = str(r_ap or "").strip()
            if r_clean and len(r_clean) <= 40:
                rotulos_nome.append(re.escape(r_clean))

    padrao_nome = r"(?:" + "|".join(rotulos_nome) + r")\s*:\s*([^\n\r]{3,80})"
    m_nome = re.search(padrao_nome, texto, re.IGNORECASE)
    if m_nome:
        nome_limpo = re.sub(r"\s*\(CPF\s*:.*$", "", m_nome.group(1), flags=re.IGNORECASE)
        dados["aluno_nome"] = nome_limpo.strip(" —-_.,")
    else:
        m_rg_nome = re.search(r"Nome\s*/\s*Name\s*[\r\n]+\s*([A-ZÁÉÍÓÚÂÊÔÃÕÇ][A-ZÁÉÍÓÚÂÊÔÃÕÇ\s]{5,70})", texto)
        if m_rg_nome:
            dados["aluno_nome"] = m_rg_nome.group(1).splitlines()[0].strip(" —-_.,")
        else:
            # Certidão de óbito: linha em caixa alta logo após 'CERTIDAO DE OBITO'
            m_ob_nome = re.search(r"CERTID[ÃA]O\s+DE\s+[ÓO]BITO\s*[\r\n]+(?:[^A-Z\r\n]{0,6})([A-ZÁÉÍÓÚÂÊÔÃÕÇ][A-ZÁÉÍÓÚÂÊÔÃÕÇ\s]{6,70})", texto)
            if m_ob_nome:
                dados["aluno_nome"] = m_ob_nome.group(1).splitlines()[0].strip(" —-_.,")

    # Data de nascimento (tolerando formato por extenso + parênteses, ou 'Date of Birth')
    m_nasc = re.search(
        r"(?:Data\s+de\s+Nascimento(?:\s*/\s*Date\s+of\s+Birth)?|Data\s+Nasc\.?|Nascimento)[^\n\r]{0,45}?(\d{2}[/-]\d{2}[/-]\d{2,4})",
        texto,
        re.IGNORECASE,
    )
    if m_nasc:
        dados["data_nascimento"] = m_nasc.group(1)

    m_emis = re.search(
        r"(?:Data\s+de\s+Emiss[ãa]o|Comprovante\s+emitido\s+em|Expedi[çc][ãa]o|Emitido\s+em|Data\s+da\s+Celebra[çc][ãa]o)[^\n\r]{0,45}?(\d{2}[/-]\d{2}[/-]\d{2,4})",
        texto,
        re.IGNORECASE,
    )
    if m_emis:
        dados["data_emissao"] = m_emis.group(1)
    else:
        datas = re.findall(r"\b\d{2}/\d{2}/\d{4}\b", texto)
        for d in datas:
            if d != dados["data_nascimento"]:
                dados["data_emissao"] = d
                break

    # Instituição / Órgão Emissor, Curso e Período (+ rótulos aprendidos)
    rotulos_extras_campos: Dict[str, List[str]] = {
        "instituicao": [r"Institui[çc][ãa]o", r"[ÓO]rg[ãa]o\s+(?:Emissor|Expedidor)"],
        "curso": [r"Curso"],
        "periodo_letivo": [r"Per[íi]odo\s+Letivo"],
    }
    if isinstance(rotulos_aprendidos, dict):
        for c_extra, lista_base in rotulos_extras_campos.items():
            for r_ap in rotulos_aprendidos.get(c_extra, []) or []:
                r_clean = str(r_ap or "").strip()
                if r_clean and len(r_clean) <= 40:
                    lista_base.append(re.escape(r_clean))

    for campo, lista_pats, lim_max in (
        ("instituicao", rotulos_extras_campos["instituicao"], 100),
        ("curso", rotulos_extras_campos["curso"], 80),
        ("periodo_letivo", rotulos_extras_campos["periodo_letivo"], 30),
    ):
        padrao = r"(?:" + "|".join(lista_pats) + r")\s*:\s*([^\n\r]{2," + str(lim_max) + r"})"
        m = re.search(padrao, texto, re.IGNORECASE)
        if m:
            dados[campo] = m.group(1).strip()

    if not dados["instituicao"]:
        for pad_org in (
            r"(Secretaria\s+da\s+Receita\s+Federal[^\n\r]{0,30})",
            r"(Secretaria\s+de\s+(?:Estado\s+de\s+)?Seguran[çc]a\s+P[úu]blica[^\n\r]{0,30})",
            r"(Cart[óo]rio\s+[^\n\r]{3,70})",
            r"(Prefeitura\s+Municipal\s+de\s+[^\n\r]{3,50})",
            r"(Universidade\s+do\s+Estado\s+de\s+Mato\s+Grosso[^\n\r]{0,30})",
            r"(Registro\s+Civil\s+das\s+Pessoas\s+Naturais)",
        ):
            m_o = re.search(pad_org, texto, re.IGNORECASE)
            if m_o:
                dados["instituicao"] = m_o.group(1).strip()
                break

    return dados


# ---------------------------------------------------------------------------
# Avaliação de Ancoragem, Validação e Score
# ---------------------------------------------------------------------------

def _avaliar_resultado(
    dados_brutos: Dict[str, Any],
    texto_ocr: str,
    provedor: str,
    modelo: str,
    latencia_ms: float,
    tipo: Optional[str] = None,
) -> ResultadoKIE:
    """Aplica ancoragem, validadores, checagem de extras civis e calcula score_confiabilidade."""
    campos_avaliados: Dict[str, Dict[str, Any]] = {}
    pontos = 0.0
    total_avaliado = 0.0
    revisao_forcada = False
    tipo_efetivo = tipo or dados_brutos.get("tipo_documento")
    campos_criticos = _campos_criticos_para_tipo(tipo_efetivo)

    validadores = {
        "cpf": validar_cpf,
        "data_nascimento": validar_data,
        "data_emissao": validar_data,
    }

    for campo in CAMPOS_ESCALARES:
        valor = dados_brutos.get(campo)
        if isinstance(valor, str) and valor.strip().lower() in ("null", "none", ""):
            valor = None

        ancorado = verificar_ancoragem(valor, texto_ocr)
        if campo == "tipo_documento" and valor is not None and (
            provedor == "regex"
            or (tipo is not None and str(valor).strip().lower() == str(tipo).strip().lower())
        ):
            ancorado = True
        valido: Optional[bool] = validadores[campo](valor) if campo in validadores else None

        # Validar CNPJ se aparecer no campo instituicao
        if campo == "instituicao" and valor:
            m_cnpj = re.search(r"\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}", str(valor))
            if m_cnpj:
                valido = validar_cnpj(m_cnpj.group(0))

        campos_avaliados[campo] = CampoExtraido(
            valor=valor,
            ancorado=ancorado,
            valido=valido,
        ).to_dict()

        if valor is not None:
            total_avaliado += 1.0
            peso_campo = 1.0
            if not ancorado:
                peso_campo -= 0.7
                if campo in campos_criticos:
                    revisao_forcada = True
            if valido is False:
                peso_campo -= 0.5
                if campo in campos_criticos or campo in ("cpf", "data_nascimento", "data_emissao"):
                    revisao_forcada = True
            pontos += max(0.0, peso_campo)

    # Disciplinas
    disciplinas_raw = dados_brutos.get("disciplinas") or []
    disciplinas_avaliadas: List[Dict[str, Any]] = []
    if isinstance(disciplinas_raw, list):
        for item in disciplinas_raw:
            if not isinstance(item, dict):
                continue
            nome = item.get("nome")
            nota = item.get("nota")
            ch = item.get("carga_horaria")
            freq = item.get("frequencia")

            anc_nome = verificar_ancoragem(nome, texto_ocr)
            anc_nota = verificar_ancoragem(nota, texto_ocr, numerico=True)
            val_nota = validar_nota(nota)

            disciplinas_avaliadas.append({
                "nome": CampoExtraido(nome, anc_nome).to_dict(),
                "nota": CampoExtraido(nota, anc_nota, val_nota).to_dict(),
                "carga_horaria": CampoExtraido(ch, verificar_ancoragem(ch, texto_ocr)).to_dict(),
                "frequencia": CampoExtraido(freq, verificar_ancoragem(freq, texto_ocr)).to_dict(),
            })

            if nome is not None:
                total_avaliado += 0.5
                pontos += 0.5 if (anc_nome and anc_nota and val_nota is not False) else 0.1

    extras_civis, alertas_auditoria = _extrair_extras_e_alertas(texto_ocr)

    # Mesclar extras_civis retornados pelo LLM verificando ancoragem em cada valor
    extras_llm = dados_brutos.get("extras_civis")
    if isinstance(extras_llm, dict):
        for k_ex, v_ex in extras_llm.items():
            if v_ex is None:
                continue
            v_str = str(v_ex).strip()
            if not v_str or v_str.lower() in ("null", "none"):
                continue
            if not verificar_ancoragem(v_str, texto_ocr):
                revisao_forcada = True
                msg_ex = f"Campo civil '{k_ex}' do LLM não ancorado no texto OCR: '{v_str}'"
                if msg_ex not in alertas_auditoria:
                    alertas_auditoria.append(msg_ex)
                continue
            if k_ex not in extras_civis:
                extras_civis[str(k_ex)] = v_str

    score = round(pontos / total_avaliado, 3) if total_avaliado > 0 else (0.75 if extras_civis else 0.0)
    precisa_revisao = revisao_forcada or bool(alertas_auditoria) or (score < 0.8) or (total_avaliado == 0 and not extras_civis)

    return ResultadoKIE(
        campos=campos_avaliados,
        disciplinas=disciplinas_avaliadas,
        score_confiabilidade=score,
        precisa_revisao=precisa_revisao,
        provedor=provedor,
        modelo=modelo,
        latencia_ms=round(latencia_ms, 2),
        extras_civis=extras_civis,
        alertas_auditoria=alertas_auditoria,
    )


# ---------------------------------------------------------------------------
# Função Pública Principal
# ---------------------------------------------------------------------------

def extrair_campos(
    texto: str,
    tipo: Optional[str] = None,
    doc_id: Optional[int] = None,
    db_path: Optional[str] = None,
    usar_llm: bool = True,
) -> ResultadoKIE:
    """Extrai campos estruturados de documento usando LLM local-first (se usar_llm=True) ou extrator determinístico."""
    t0 = time.perf_counter()
    dados_brutos: Optional[Dict[str, Any]] = None
    provedor = "regex"
    modelo = "deterministico"

    # Gancho seguro M2->M3 para exemplos few-shot e rótulos aprendidos
    exemplos_few_shot: Optional[List[Dict[str, Any]]] = None
    rotulos_aprendidos: Optional[Dict[str, List[str]]] = None
    try:
        from .aprendizado_incremental import obter_exemplos_kie, obter_rotulos_aprendidos
        exemplos_few_shot = obter_exemplos_kie(tipo=tipo, limite=2, max_chars=400, db_path=db_path)
        rotulos_aprendidos = obter_rotulos_aprendidos(db_path=db_path)
    except ImportError:
        pass
    except Exception as e:
        logger.debug("Gancho aprendizado_incremental indisponível no KIE: %s", e)

    if usar_llm and texto and texto.strip():
        try:
            from .llm_router import completar

            prompt = _montar_prompt_kie(texto, tipo=tipo, exemplos_few_shot=exemplos_few_shot)
            resp = completar(
                prompt=prompt,
                system="Você é um extrator rigoroso de dados documentais (civis e acadêmicos) em JSON. Nunca invente valores.",
                sensivel=True,
                etapa="kie",
                doc_id=doc_id,
                max_tokens=900,
                temperatura=0.0,
            )

            if resp and resp.status == "ok" and resp.texto:
                parsed = _extrair_primeiro_json(resp.texto)
                if parsed is None:
                    # Uma tentativa de reparo se o JSON veio inválido
                    resp_reparo = completar(
                        prompt=(
                            "O JSON abaixo está malformado. Corrija-o e retorne APENAS um objeto JSON válido:\n\n"
                            f"{resp.texto}"
                        ),
                        sensivel=True,
                        etapa="kie_reparo",
                        doc_id=doc_id,
                        max_tokens=900,
                        temperatura=0.0,
                    )
                    if resp_reparo and resp_reparo.status == "ok" and resp_reparo.texto:
                        parsed = _extrair_primeiro_json(resp_reparo.texto)

                if parsed is not None:
                    dados_brutos = parsed
                    provedor = resp.provedor
                    modelo = resp.modelo
        except Exception as e:
            logger.debug("LLM indisponível no KIE, usando fallback regex: %s", e)

    if dados_brutos is None:
        dados_brutos = _extrair_por_regex(
            texto or "",
            tipo=tipo,
            rotulos_aprendidos=rotulos_aprendidos,
        )
        provedor = "regex"
        modelo = "deterministico"

    latencia_ms = (time.perf_counter() - t0) * 1000.0
    resultado = _avaliar_resultado(
        dados_brutos=dados_brutos,
        texto_ocr=texto or "",
        provedor=provedor,
        modelo=modelo,
        latencia_ms=latencia_ms,
        tipo=tipo,
    )

    # Persistência em extracoes_kie e metricas
    try:
        from . import db_metricas, metricas
        db_metricas.salvar_extracao_kie(
            doc_id=doc_id,
            json_dados=json.dumps(resultado.to_dict(), ensure_ascii=False),
            score=resultado.score_confiabilidade,
            precisa_revisao=resultado.precisa_revisao,
            provedor=resultado.provedor,
            modelo=resultado.modelo,
            latencia_ms=resultado.latencia_ms,
            db_path=db_path,
        )
        metricas.registrar(
            etapa="kie",
            provedor=resultado.provedor,
            modelo=resultado.modelo,
            doc_id=doc_id,
            latencia_ms=resultado.latencia_ms,
            status="ok",
            extra={
                "score": resultado.score_confiabilidade,
                "precisa_revisao": resultado.precisa_revisao,
            },
        )
    except Exception as e:
        logger.debug("Falha ao persistir KIE (ignorado): %s", e)

    return resultado
