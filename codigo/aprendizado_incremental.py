"""Facilitador de aprendizado incremental local-first e compatível com LGPD.

Armazena exemplos anonimizados e termos discriminativos no mesmo banco SQLite
(`.ocr_documentos.db`) para melhorar continuamente a classificação documental e
a extração KIE a partir de correções e validações do operador, sem nunca
persistir dados pessoais identificáveis (PII bruto).
"""
from __future__ import annotations

import json
import logging
import math
import os
import re
import sqlite3
import unicodedata
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

VERSAO_SCHEMA_EXPORT = 1
_TETO_BONUS_APRENDIZADO = 0.35
_MAX_EXEMPLOS_KIE = 2
_MAX_CHARS_EXEMPLO_KIE = 400
_MAX_CHARS_TEXTO_IMPORT = 12000

CAMPOS_PII_ESTRITOS = frozenset({
    "aluno_nome",
    "nome",
    "nome_civil",
    "nome_completo",
    "registrado",
    "falecido",
    "titular",
    "cpf",
    "cnpj",
    "rg",
    "data_nascimento",
    "matricula_cartorio",
    "matricula",
    "cns_sus",
    "filiacao",
    "mae",
    "pai",
    "genitor",
    "genitora",
    "contraentes",
    "conjuge",
    "primeiro_conjuge",
    "segundo_conjuge",
    "declarante",
    "solicitante",
    "requerente",
    "outorgante",
    "outorgado",
    "email",
    "telefone",
    "celular",
    "endereco",
    "cep",
})

_PLACEHOLDER_POR_CAMPO: Dict[str, str] = {
    "aluno_nome": "[NOME]",
    "nome": "[NOME]",
    "nome_civil": "[NOME]",
    "nome_completo": "[NOME]",
    "registrado": "[NOME]",
    "falecido": "[NOME]",
    "titular": "[NOME]",
    "cpf": "[CPF]",
    "cnpj": "[CNPJ]",
    "rg": "[RG]",
    "data_nascimento": "[DATA]",
    "data_emissao": "[DATA]",
    "data_falecimento": "[DATA]",
    "matricula_cartorio": "[MATRICULA]",
    "matricula": "[MATRICULA]",
    "cns_sus": "[CNS]",
    "cns": "[CNS]",
    "titulo_eleitor": "[TITULO_ELEITOR]",
    "pis": "[PIS]",
    "nis": "[PIS]",
    "filiacao": "[NOME]",
    "mae": "[NOME]",
    "pai": "[NOME]",
    "genitor": "[NOME]",
    "genitora": "[NOME]",
    "contraentes": "[NOME]",
    "conjuge": "[NOME]",
    "primeiro_conjuge": "[NOME]",
    "segundo_conjuge": "[NOME]",
    "declarante": "[NOME]",
    "solicitante": "[NOME]",
    "requerente": "[NOME]",
    "outorgante": "[NOME]",
    "outorgado": "[NOME]",
    "naturalidade": "[NATURALIDADE]",
    "local_falecimento": "[LOCAL]",
    "email": "[EMAIL]",
    "telefone": "[TELEFONE]",
    "celular": "[TELEFONE]",
    "endereco": "[ENDERECO]",
    "cep": "[CEP]",
}

_PII_SUBSTRINGS = (
    "nome",
    "cpf",
    "rg",
    "mae",
    "pai",
    "genitor",
    "filiacao",
    "conjuge",
    "contraente",
    "falecid",
    "registrad",
    "nasc",
    "cns",
    "cnpj",
    "email",
    "telefone",
    "celular",
    "endereco",
    "matricula",
)

_STOPWORDS_PT = frozenset({
    "para", "como", "mais", "muito", "muita", "muitos", "muitas", "pelo", "pela",
    "pelos", "pelas", "sobre", "entre", "apos", "antes", "desde", "cada", "todo",
    "toda", "todos", "todas", "outro", "outra", "outros", "outras", "mesmo",
    "mesma", "mesmos", "mesmas", "esta", "este", "estas", "estes", "esse", "essa",
    "esses", "essas", "isso", "isto", "aquilo", "aquele", "aquela", "onde",
    "quando", "qual", "quais", "quem", "cujo", "cuja", "porque", "pois", "portanto",
    "assim", "entao", "ainda", "tambem", "apenas", "somente", "menos", "maior",
    "menor", "aqui", "ali", "hoje", "ontem", "amanha", "agora", "sempre", "nunca",
    "nada", "tudo", "algo", "alguem", "ninguem", "nenhum", "nenhuma", "algum",
    "alguma", "alguns", "algumas", "voce", "voces", "nosso", "nossa", "nossos",
    "nossas", "seus", "suas", "dele", "dela", "deles", "delas", "foram", "sera",
    "serao", "seja", "sejam", "fosse", "fossem", "sido", "sendo", "terem", "tendo",
    "tinha", "tinham", "teve", "tiveram", "pode", "podem", "podia", "podera",
    "deve", "devem", "dever", "haver", "havia", "houve", "fazer", "feito",
    "feita", "ficticio", "ficticia", "ficticios", "ficticias", "modelo", "teste",
    "exemplo", "documento", "brasil", "republica", "federativa", "estado",
    "nome", "data",
})

_ROTULOS_PADRAO_IGNORAR = frozenset({
    "nome", "nome civil", "nome do aluno", "nome do registrado",
    "nome do titular", "nome do falecido", "aluno", "aluno(a)",
    "estudante", "paciente", "primeiro conjuge", "primeiro cônjuge",
    "instituicao", "instituição", "orgao emissor", "órgão emissor",
    "orgao expedidor", "órgão expedidor", "curso", "periodo letivo",
    "período letivo", "cpf", "data de nascimento", "data de emissao",
    "data de emissão",
})

_REGEX_MISTO_ANOMALO = re.compile(r"^(?:[a-z]+\d+[a-z\d]*|\d+[a-z]+[a-z\d]*)$")

_MESES_PT = (
    r"(?:janeiro|fevereiro|mar[çc]o|abril|maio|junho|julho|agosto|"
    r"setembro|outubro|novembro|dezembro)"
)

# Cabeçalhos pessoais/civis com valor na mesma linha (após ':')
_RE_HEADER_INLINE = re.compile(
    r"^(\s*(?:"
    r"Nome\s*/\s*Name|"
    r"Nome(?:\s+do\s+(?:Aluno|Falecido|Titular|Registrado))?|"
    r"Nome\s+(?:Civil|Completo)|"
    r"Aluno(?:\(a\))?|"
    r"Discente|"
    r"Estudante|"
    r"Registrad[oa](?:\(a\))?|"
    r"Falecid[oa](?:\(a\))?|"
    r"Portador(?:\(a\))?|"
    r"Paciente|"
    r"Solicitante|"
    r"Requerente|"
    r"Declarante|"
    r"Outorgante|"
    r"Outorgad[oa]|"
    r"Titular|"
    r"(?:Primeiro|Segundo)?\s*C[ôo]njuge|"
    r"Filia[çc][ãa]o|"
    r"Pai|M[ãa]e|"
    r"Genitor(?:a)?|"
    r"Av[ôo]s\s+(?:Paternos|Maternos)|"
    r"Contraentes?|"
    r"Naturalidade(?:\s*/\s*Place\s+of\s+Birth)?"
    r")\s*:\s*)(.+)$",
    re.IGNORECASE,
)

# Cabeçalhos pessoais/civis que podem ter o valor na linha imediatamente seguinte
_RE_HEADER_PROX_LINHA = re.compile(
    r"^\s*(?:"
    r"Nome\s*/\s*Name|"
    r"Nome(?:\s+do\s+(?:Aluno|Falecido|Titular|Registrado))?|"
    r"Nome\s+(?:Civil|Completo)|"
    r"Aluno(?:\(a\))?|"
    r"Discente|"
    r"Estudante|"
    r"Registrad[oa](?:\(a\))?|"
    r"Falecid[oa](?:\(a\))?|"
    r"Portador(?:\(a\))?|"
    r"Requerente|"
    r"Solicitante|"
    r"Titular|"
    r"(?:Primeiro|Segundo)?\s*C[ôo]njuge|"
    r"Filia[çc][ãa]o|"
    r"Contraentes?|"
    r"Naturalidade(?:\s*/\s*Place\s+of\s+Birth)?|"
    r"CPF|CIC|CNPJ(?:\s*/\s*MF)?|RG|Registro\s+Geral(?:\s*\(RG\))?|"
    r"CNS|Cart[ãa]o\s+(?:Nacional\s+de\s+)?Sa[úu]de(?:\s*\(CNS\))?|"
    r"T[íi]tulo(?:\s+de\s+Eleitor|\s+Eleitoral)?|"
    r"PIS(?:/PASEP)?|NIS|"
    r"CERTID[ÃA]O\s+DE\s+(?:[ÓO]BITO|NASCIMENTO|CASAMENTO)"
    r")\s*:?\s*$",
    re.IGNORECASE,
)

# Prefixos que indicam nova seção/campo estrutural (não mascarar como valor de linha anterior)
_RE_INICIO_CAMPO_ESTRUTURAL = re.compile(
    r"^\s*(?:"
    r"matr[íi]cula|livro|folha|termo|cpf|cnpj|rg\b|registro|cns|t[íi]tulo|pis|nis|"
    r"data\s+d[aeo]|hora\s+d[aeo]|local\s+d[aeo]|sexo|cor|estado\s+civil|"
    r"[óo]rg[ãa]o|secretaria|cart[óo]rio|rep[úu]blica|estado\s+|"
    r"comprovante|documento|v[áa]lida|lei\s+n|curso|per[íi]odo|"
    r"institui[çc][ãa]o|disciplina|situa[çc][ãa]o|av[ôo]s|"
    r"regime\s+de\s+bens|causa\s+da\s+morte|validade|"
    r"nome|aluno|discente|estudante|registrad[oa]|falecid[oa]|portador|"
    r"requerente|solicitante|declarante|titular|outorgante|outorgad[oa]|"
    r"filia[çc][ãa]o|contraentes|naturalidade|"
    r"pai\b|m[ãa]e\b|genitor|(?:primeiro\s+|segundo\s+)?c[ôo]njuge"
    r")\b",
    re.IGNORECASE,
)


def _normalizar(texto: str) -> str:
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", str(texto))
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    return sem_acento.lower()


def _resolver_db_path(db_path: Optional[str] = None) -> str:
    if db_path:
        return db_path
    from .db_metricas import get_db_path
    return get_db_path()


def _conectar(db_path: Optional[str] = None) -> sqlite3.Connection:
    caminho = _resolver_db_path(db_path)
    pasta = os.path.dirname(os.path.abspath(caminho))
    if pasta:
        os.makedirs(pasta, exist_ok=True)
    conn = sqlite3.connect(caminho, timeout=10.0)
    conn.row_factory = sqlite3.Row
    return conn


def inicializar_db_aprendizado(db_path: Optional[str] = None) -> None:
    """Cria as tabelas de aprendizado incremental se não existirem."""
    conn = _conectar(db_path)
    try:
        with conn:
            cur = conn.cursor()
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS aprendizado_exemplos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts DATETIME DEFAULT CURRENT_TIMESTAMP,
                    doc_id INTEGER NULL,
                    classe_corrigida TEXT NOT NULL,
                    classe_anterior TEXT,
                    texto_anonimizado TEXT NOT NULL,
                    campos_json TEXT,
                    rotulos_json TEXT,
                    origem TEXT DEFAULT 'correcao_usuario',
                    peso REAL DEFAULT 1.0,
                    ativo INTEGER DEFAULT 1
                )
                """
            )
            cur.execute(
                "CREATE INDEX IF NOT EXISTS idx_apr_ex_classe ON aprendizado_exemplos(classe_corrigida)"
            )
            cur.execute(
                "CREATE INDEX IF NOT EXISTS idx_apr_ex_ativo ON aprendizado_exemplos(ativo)"
            )
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS aprendizado_termos (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    classe TEXT NOT NULL,
                    termo TEXT NOT NULL,
                    peso REAL DEFAULT 1.0,
                    ocorrencias INTEGER DEFAULT 1,
                    atualizado_em DATETIME DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(classe, termo)
                )
                """
            )
            cur.execute(
                "CREATE INDEX IF NOT EXISTS idx_apr_term_classe ON aprendizado_termos(classe)"
            )
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Anonimização Estrita LGPD
# ---------------------------------------------------------------------------

def _mascarar_identificadores_inline(texto: str) -> str:
    """Mascara matrículas, CNPJs, CPFs, CNS, títulos, RGs, datas, e-mails, telefones e CEPs."""
    if not texto:
        return ""
    s = str(texto)

    # 1. Matrícula cartorial (30-32 dígitos em blocos ou contínuos)
    s = re.sub(
        r"\b\d{6}\s+\d{2}\s+\d{2}\s+\d{4}\s+\d\s+\d{5}\s+\d{3}\s+\d{7}(?:[-\s]*\d{2})?\b",
        "[MATRICULA]",
        s,
    )
    s = re.sub(r"\b\d{30,32}\b", "[MATRICULA]", s)

    # 2. CNPJ formatado e após rótulo
    s = re.sub(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b", "[CNPJ]", s)
    s = re.sub(
        r"(?i)\b(CNPJ(?:\s*/\s*MF)?)\b([^\n\r\d]{0,25})\d{2}[.,\s]?\d{3}[.,\s]?\d{3}[/\s.,]?\d{4}[-\s.,]?\d{2}\b",
        r"\1\2[CNPJ]",
        s,
    )
    s = re.sub(r"(?i)\b(CNPJ(?:\s*/\s*MF)?)\b([^\n\r\d]{0,25})\d{14}\b", r"\1\2[CNPJ]", s)

    # 3. CPF formatado (padrão, vírgula ou espaço de OCR) e 11 dígitos após rótulo CPF/CIC
    s = re.sub(r"\b\d{3}[.,]\d{3}[.,]\d{3}\s*[-–.]\s*\d{2}\b", "[CPF]", s)
    s = re.sub(r"\b\d{3}[.,\s]\d{3}[.,\s]\d{3}[.,\-–\s]+\d{2}\b", "[CPF]", s)
    s = re.sub(
        r"(?i)\b(CPF|CIC)\b([^\n\r\d]{0,25})\d{3}[.,\s]?\d{3}[.,\s]?\d{3}[-\s.,]?\d{2}\b",
        r"\1\2[CPF]",
        s,
    )
    s = re.sub(r"(?i)\b(CPF|CIC)\b([^\n\r\d]{0,25})\d{11}\b", r"\1\2[CPF]", s)

    # 4. CNS (Cartão SUS - 15 dígitos)
    s = re.sub(r"\b[12789]\d{2}\s+\d{4}\s+\d{4}\s+\d{4}\b", "[CNS]", s)
    s = re.sub(
        r"(?i)\b(CNS|Cart[ãa]o\s+(?:Nacional\s+de\s+)?Sa[úu]de(?:\s*\(CNS\))?)\b([^\n\r\d]{0,25})\d{3}[\s.\-]?\d{4}[\s.\-]?\d{4}[\s.\-]?\d{4}\b",
        r"\1\2[CNS]",
        s,
    )
    s = re.sub(
        r"(?i)\b(CNS|Cart[ãa]o\s+(?:Nacional\s+de\s+)?Sa[úu]de(?:\s*\(CNS\))?)\b([^\n\r\d]{0,25})\d{15}\b",
        r"\1\2[CNS]",
        s,
    )

    # 5. Título de eleitor (12 dígitos) e PIS/NIS (11 dígitos)
    s = re.sub(r"\b\d{4}\s+\d{4}\s+\d{4}\b", "[TITULO_ELEITOR]", s)
    s = re.sub(
        r"(?i)\b(T[íi]tulo(?:\s+de\s+Eleitor|\s+Eleitoral)?|Inscri[çc][ãa]o(?:\s+Eleitoral)?)\b([^\n\r\d]{0,25})\d{12}\b",
        r"\1\2[TITULO_ELEITOR]",
        s,
    )
    s = re.sub(
        r"(?i)\b(PIS(?:/PASEP)?|NIS)\b([^\n\r\d]{0,25})\d{3}[.\s]?\d{5}[.\s]?\d{2}[-\s.]?\d\b",
        r"\1\2[PIS]",
        s,
    )
    s = re.sub(
        r"(?i)\b(PIS(?:/PASEP)?|NIS)\b([^\n\r\d]{0,25})\d{11}\b",
        r"\1\2[PIS]",
        s,
    )

    # 6. RG (rotulado ou formatado XX.XXX.XXX-X)
    s = re.sub(
        r"(?i)\b(RG|Registro\s+Geral(?:\s*\(RG\))?)\b(\s*[:\-]?\s*)[0-9]{1,2}\.?[0-9]{3}\.?[0-9]{3}[\-0-9Xx]{0,3}",
        r"\1\2[RG]",
        s,
    )
    s = re.sub(r"\b\d{1,2}\.\d{3}\.\d{3}-[\dXx]\b", "[RG]", s)

    # 7. E-mail
    s = re.sub(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b", "[EMAIL]", s)

    # 8. Datas (DD/MM/AAAA, DD-MM-AAAA, AAAA-MM-DD e por extenso)
    s = re.sub(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b", "[DATA]", s)
    s = re.sub(r"\b\d{4}-\d{2}-\d{2}\b", "[DATA]", s)
    s = re.sub(
        rf"(?i)\b\d{{1,2}}\s+de\s+{_MESES_PT}\s+de\s+\d{{4}}\b",
        "[DATA]",
        s,
    )

    # 9. Telefones
    s = re.sub(
        r"(?:\+?55\s*)?(?:\(\d{2}\)\s*|\b\d{2}\s+)(?:9?\d{4})[-\s]?\d{4}\b",
        "[TELEFONE]",
        s,
    )
    s = re.sub(
        r"(?i)\b(Tel(?:efone)?|Celular|Fone|WhatsApp)\b(\s*[:\-]?\s*)\+?[\d\s().\-]{8,18}",
        r"\1\2[TELEFONE]",
        s,
    )

    # 10. CEPs
    s = re.sub(r"\b\d{5}-\d{3}\b", "[CEP]", s)
    s = re.sub(r"(?i)\b(CEP)\b(\s*[:\-]?\s*)\d{8}\b", r"\1\2[CEP]", s)

    return s


def anonimizar_texto_para_aprendizado(texto: str) -> str:
    """Remove dados pessoais identificáveis mantendo apenas estrutura e pistas documentais."""
    if not texto:
        return ""

    linhas = str(texto).splitlines()
    resultado_linhas: List[str] = []
    mascarar_proximas = 0
    placeholder_proximo = "[NOME]"

    for linha in linhas:
        linha_str = linha.rstrip("\r\n")
        stripped = linha_str.strip()

        if mascarar_proximas > 0:
            if not stripped:
                # Linha vazia entre cabeçalho e conteúdo (mantém contagem reduzida)
                resultado_linhas.append(linha_str)
                continue
            # Se a linha seguinte for um novo cabeçalho rotulado (ex: Pai:, Mãe:, Matrícula:, CPF:),
            # não engole o rótulo; deixa as regras normais mascararem o valor dele.
            if _RE_INICIO_CAMPO_ESTRUTURAL.match(stripped) or ":" in stripped:
                mascarar_proximas = 0
            else:
                indent = linha_str[: len(linha_str) - len(linha_str.lstrip())]
                resultado_linhas.append(f"{indent}{placeholder_proximo}")
                mascarar_proximas -= 1
                continue

        # Cabeçalhos com valor na mesma linha após ':'
        m_inline = _RE_HEADER_INLINE.match(linha_str)
        if m_inline:
            prefixo, valor = m_inline.group(1), m_inline.group(2).strip()
            pref_low = _normalizar(prefixo)
            placeholder = "[NATURALIDADE]" if "naturalidade" in pref_low else "[NOME]"
            if valor:
                resultado_linhas.append(f"{prefixo}{placeholder}")
            else:
                resultado_linhas.append(prefixo.rstrip())
                mascarar_proximas = 2 if ("filiacao" in pref_low or "contraente" in pref_low) else 1
                placeholder_proximo = placeholder
            continue

        # Cabeçalhos sem valor na mesma linha (valor esperado na linha seguinte)
        if _RE_HEADER_PROX_LINHA.match(stripped):
            resultado_linhas.append(_mascarar_identificadores_inline(linha_str))
            low = _normalizar(stripped)
            if re.match(r"^(?:cpf|cic)\b", low):
                placeholder_proximo = "[CPF]"
                mascarar_proximas = 1
            elif re.match(r"^cnpj\b", low):
                placeholder_proximo = "[CNPJ]"
                mascarar_proximas = 1
            elif re.match(r"^(?:cns|cartao\s+(?:nacional\s+de\s+)?saude)\b", low):
                placeholder_proximo = "[CNS]"
                mascarar_proximas = 1
            elif re.match(r"^titulo(?:\s+de\s+eleitor|\s+eleitoral)?\b", low):
                placeholder_proximo = "[TITULO_ELEITOR]"
                mascarar_proximas = 1
            elif re.match(r"^(?:pis|nis)\b", low):
                placeholder_proximo = "[PIS]"
                mascarar_proximas = 1
            elif re.match(r"^(?:rg|registro\s+geral)\b", low):
                placeholder_proximo = "[RG]"
                mascarar_proximas = 1
            elif "naturalidade" in low:
                placeholder_proximo = "[NATURALIDADE]"
                mascarar_proximas = 1
            elif "filiacao" in low or "contraente" in low:
                placeholder_proximo = "[NOME]"
                mascarar_proximas = 2
            else:
                placeholder_proximo = "[NOME]"
                mascarar_proximas = 1
            continue

        resultado_linhas.append(_mascarar_identificadores_inline(linha_str))

    return "\n".join(resultado_linhas)


def _eh_chave_pii(chave: str) -> bool:
    chave_str = str(chave or "").strip()
    if not chave_str:
        return False
    chave_norm = _normalizar(chave_str)
    if (
        chave_str in CAMPOS_PII_ESTRITOS
        or chave_norm in CAMPOS_PII_ESTRITOS
        or chave_str in _PLACEHOLDER_POR_CAMPO
        or chave_norm in _PLACEHOLDER_POR_CAMPO
    ):
        return True
    return any(sub in chave_norm for sub in _PII_SUBSTRINGS)


def _placeholder_para_chave(chave: str) -> str:
    chave_str = str(chave or "").strip()
    chave_norm = _normalizar(chave_str)
    direto = _PLACEHOLDER_POR_CAMPO.get(chave_norm) or _PLACEHOLDER_POR_CAMPO.get(chave_str)
    if direto:
        return direto
    if "cpf" in chave_norm:
        return "[CPF]"
    if "cnpj" in chave_norm:
        return "[CNPJ]"
    if "cns" in chave_norm:
        return "[CNS]"
    if re.search(r"(?:^|[^a-z0-9])rg(?:$|[^a-z0-9])", chave_norm) or chave_norm.startswith("rg"):
        return "[RG]"
    if "matricula" in chave_norm:
        return "[MATRICULA]"
    if "email" in chave_norm:
        return "[EMAIL]"
    if "telefone" in chave_norm or "celular" in chave_norm:
        return "[TELEFONE]"
    if "endereco" in chave_norm:
        return "[ENDERECO]"
    if "cep" in chave_norm:
        return "[CEP]"
    if "nasc" in chave_norm:
        return "[DATA]"
    if any(
        sub in chave_norm
        for sub in (
            "nome",
            "mae",
            "pai",
            "genitor",
            "filiacao",
            "conjuge",
            "contraente",
            "falecid",
            "registrad",
        )
    ):
        return "[NOME]"
    return "[ANONIMIZADO]"


def _valor_esta_vazio(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, str) and not val.strip():
        return True
    if isinstance(val, (list, tuple, dict)) and not val:
        return True
    return False


def _desembrulhar_valor_kie(val_bruto: Any) -> Any:
    if isinstance(val_bruto, dict) and "valor" in val_bruto:
        chaves = set(val_bruto.keys())
        if chaves.issubset({"valor", "ancorado", "valido", "fonte"}):
            return val_bruto.get("valor")
    return val_bruto


def _sanitizar_valor_esquema(
    chave_str: str,
    val_bruto: Any,
    *,
    tipo: str = "",
    placeholder_herdado: Optional[str] = None,
) -> Any:
    val = _desembrulhar_valor_kie(val_bruto)
    if _valor_esta_vazio(val):
        return None

    chave_norm = _normalizar(chave_str)
    if placeholder_herdado is not None:
        placeholder_efetivo: Optional[str] = (
            _placeholder_para_chave(chave_str)
            if _eh_chave_pii(chave_str)
            else placeholder_herdado
        )
    elif _eh_chave_pii(chave_str):
        placeholder_efetivo = _placeholder_para_chave(chave_str)
    else:
        placeholder_efetivo = None

    if chave_norm == "disciplinas" and isinstance(val, list):
        return f"[{len(val)} disciplina(s)]"

    if isinstance(val, dict):
        sub_sanitizado: Dict[str, Any] = {}
        for sub_k, sub_v in val.items():
            sub_k_str = str(sub_k).strip()
            if not sub_k_str:
                continue
            item_limpo = _sanitizar_valor_esquema(
                sub_k_str,
                sub_v,
                tipo=tipo,
                placeholder_herdado=placeholder_efetivo,
            )
            if not _valor_esta_vazio(item_limpo):
                sub_sanitizado[sub_k_str] = item_limpo
        return sub_sanitizado if sub_sanitizado else None

    if isinstance(val, (list, tuple)):
        lista_sanitizada: List[Any] = []
        for elem in val:
            item_limpo = _sanitizar_valor_esquema(
                chave_str,
                elem,
                tipo=tipo,
                placeholder_herdado=placeholder_efetivo,
            )
            if not _valor_esta_vazio(item_limpo):
                lista_sanitizada.append(item_limpo)
        return lista_sanitizada if lista_sanitizada else None

    if placeholder_efetivo is not None:
        return placeholder_efetivo

    if chave_norm == "tipo_documento":
        return tipo or str(val)[:80]

    return anonimizar_texto_para_aprendizado(str(val))[:120]


def _sanitizar_campos_esquema(
    tipo: str,
    campos_corrigidos: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """Constrói esquema estrutural anonimizado garantindo zero PII bruto em campos_json."""
    campos_dict = campos_corrigidos if isinstance(campos_corrigidos, dict) else {}
    campos_presentes: List[str] = []
    esquema_anonimizado: Dict[str, Any] = {}

    for chave, val_bruto in campos_dict.items():
        val_sanitizado = _sanitizar_valor_esquema(
            str(chave).strip(),
            val_bruto,
            tipo=tipo,
        )
        if _valor_esta_vazio(val_sanitizado):
            continue

        chave_str = str(chave).strip()
        if not chave_str:
            continue
        campos_presentes.append(chave_str)
        esquema_anonimizado[chave_str] = val_sanitizado

    return {
        "tipo_documento": str(tipo or "").strip().lower(),
        "campos_presentes": campos_presentes,
        "esquema_anonimizado": esquema_anonimizado,
    }


# ---------------------------------------------------------------------------
# Extração Limpa de Termos e Similaridade
# ---------------------------------------------------------------------------

def _extrair_termos_limpos(texto: str) -> List[str]:
    """Extrai termos normalizados filtrando stopwords, números, placeholders e ruído OCR."""
    if not texto:
        return []
    # Remover placeholders [CPF], [NOME], etc. antes da tokenização
    sem_placeholders = re.sub(r"\[[A-Z0-9_]+\]", " ", str(texto))
    norm = _normalizar(sem_placeholders)
    tokens = re.findall(r"[a-z0-9]+", norm)

    limpos: List[str] = []
    vistos = set()
    for tok in tokens:
        if len(tok) < 4 or len(tok) > 28:
            continue
        if tok.isdigit():
            continue
        if tok in _STOPWORDS_PT:
            continue
        if _REGEX_MISTO_ANOMALO.match(tok):
            continue
        if len(set(tok)) <= 1:
            continue
        if tok not in vistos:
            vistos.add(tok)
            limpos.append(tok)
    return limpos


def _atualizar_termos_classe(
    cur: sqlite3.Cursor,
    classe: str,
    termos: List[str],
    peso: float,
) -> None:
    if not classe or not termos:
        return
    peso_clamped = max(0.1, min(2.0, float(peso)))
    for termo in termos[:60]:
        cur.execute(
            """
            INSERT INTO aprendizado_termos (classe, termo, peso, ocorrencias, atualizado_em)
            VALUES (?, ?, ?, 1, CURRENT_TIMESTAMP)
            ON CONFLICT(classe, termo) DO UPDATE SET
                ocorrencias = aprendizado_termos.ocorrencias + 1,
                peso = MIN(2.0, aprendizado_termos.peso * 0.7 + excluded.peso * 0.5),
                atualizado_em = CURRENT_TIMESTAMP
            """,
            (classe, termo, peso_clamped),
        )


def _detectar_rotulos_no_texto(
    texto: str,
    campos_corrigidos: Optional[Dict[str, Any]],
) -> Dict[str, List[str]]:
    """Detecta automaticamente rótulos 'Etiqueta: Valor' quando valores corrigidos constam no texto."""
    rotulos: Dict[str, List[str]] = {}
    if not texto or not isinstance(campos_corrigidos, dict):
        return rotulos

    linhas = str(texto).splitlines()
    for campo in ("aluno_nome", "instituicao", "curso", "periodo_letivo"):
        val_raw = campos_corrigidos.get(campo)
        if isinstance(val_raw, dict):
            val_raw = val_raw.get("valor")
        val_str = str(val_raw or "").strip()
        if len(val_str) < 3:
            continue
        val_norm = _normalizar(val_str)

        for linha in linhas:
            if ":" not in linha:
                continue
            parte_rot, parte_val = linha.split(":", 1)
            rot = parte_rot.strip(" -•|\t")
            if not rot or len(rot) < 3 or len(rot) > 40:
                continue
            if any(ch.isdigit() for ch in rot) or "[" in rot or "]" in rot:
                continue
            if len(rot.split()) > 4:
                continue
            if _normalizar(rot) in _ROTULOS_PADRAO_IGNORAR:
                continue
            if val_norm and val_norm in _normalizar(parte_val):
                lista = rotulos.setdefault(campo, [])
                if rot not in lista:
                    lista.append(rot)
    return rotulos


def _normalizar_rotulos_dict(
    rotulos_observados: Optional[Dict[str, Any]],
) -> Dict[str, List[str]]:
    res: Dict[str, List[str]] = {}
    if not isinstance(rotulos_observados, dict):
        return res
    for campo, val in rotulos_observados.items():
        campo_k = str(campo or "").strip()
        if not campo_k:
            continue
        itens = val if isinstance(val, (list, tuple)) else [val]
        limpos: List[str] = []
        for it in itens:
            r_str = str(it or "").strip()
            if 2 <= len(r_str) <= 40 and not any(ch.isdigit() for ch in r_str):
                if r_str not in limpos:
                    limpos.append(r_str)
        if limpos:
            res[campo_k] = limpos
    return res


def _coletar_pares_pii(
    obj: Any,
    *,
    chave_atual: str = "",
    em_contexto_pii: bool = False,
) -> List[Tuple[str, str]]:
    """Coleta recursivamente pares (valor_pii, placeholder) de dicionários e listas aninhados."""
    pares: List[Tuple[str, str]] = []
    if isinstance(obj, dict):
        if "valor" in obj and set(obj.keys()).issubset({"valor", "ancorado", "valido", "fonte"}):
            return _coletar_pares_pii(
                obj.get("valor"),
                chave_atual=chave_atual,
                em_contexto_pii=em_contexto_pii,
            )
        for k, v in obj.items():
            k_str = str(k or "").strip()
            k_norm = _normalizar(k_str)
            if k_norm in ("disciplinas", "tipo_documento"):
                continue
            k_eh_pii = _eh_chave_pii(k_str)
            eh_pii = em_contexto_pii or k_eh_pii
            chave_prox = k_str if k_eh_pii else chave_atual
            pares.extend(
                _coletar_pares_pii(
                    v,
                    chave_atual=chave_prox,
                    em_contexto_pii=eh_pii,
                )
            )
        return pares

    if isinstance(obj, (list, tuple)):
        for elem in obj:
            pares.extend(
                _coletar_pares_pii(
                    elem,
                    chave_atual=chave_atual,
                    em_contexto_pii=em_contexto_pii,
                )
            )
        return pares

    if em_contexto_pii and obj is not None:
        val_str = str(obj).strip()
        if len(val_str) >= 3 and not re.fullmatch(r"\[[A-Z0-9_]+\]", val_str):
            placeholder = _placeholder_para_chave(chave_atual)
            pares.append((val_str, placeholder))
            if any(sep in val_str for sep in ("|", ";", "\n")):
                for segmento in re.split(r"[|;\n]+", val_str):
                    seg = segmento.strip()
                    if len(seg) >= 3 and not re.fullmatch(r"\[[A-Z0-9_]+\]", seg):
                        pares.append((seg, placeholder))
    return pares


def _scrub_pii_conhecido(
    texto_anon: str,
    campos_corrigidos: Optional[Dict[str, Any]],
    rotulos_observados: Optional[Dict[str, List[str]]] = None,
) -> str:
    """Remove quaisquer valores PII explícitos de campos_corrigidos e rótulos observados."""
    if not texto_anon:
        return ""
    s = texto_anon

    # 1. Mascarar valores após rótulos personalizados associados a campos PII
    if isinstance(rotulos_observados, dict):
        for campo_r, lista_rot in rotulos_observados.items():
            if not _eh_chave_pii(str(campo_r)):
                continue
            placeholder_r = _placeholder_para_chave(str(campo_r))
            for rot in lista_rot or []:
                rot_clean = str(rot or "").strip()
                if len(rot_clean) < 2:
                    continue
                s = re.sub(
                    rf"(?im)^(\s*{re.escape(rot_clean)}\s*:\s*)(.+)$",
                    rf"\1{placeholder_r}",
                    s,
                )

    # 2. Substituir literalmente qualquer valor PII informado em campos_corrigidos (recursivo)
    if isinstance(campos_corrigidos, dict):
        pares_pii = _coletar_pares_pii(campos_corrigidos)
        # Substituir valores mais longos primeiro para evitar substituições parciais
        vistos = set()
        pares_ordenados: List[Tuple[str, str]] = []
        for val_str, placeholder_c in sorted(pares_pii, key=lambda item: -len(item[0])):
            chave_dedup = (val_str.lower(), placeholder_c)
            if chave_dedup not in vistos:
                vistos.add(chave_dedup)
                pares_ordenados.append((val_str, placeholder_c))

        for val_str, placeholder_c in pares_ordenados:
            # Substituição exata (case-insensitive) + variante com espaços flexíveis
            s = re.sub(re.escape(val_str), placeholder_c, s, flags=re.IGNORECASE)
            partes = [re.escape(p) for p in val_str.split() if p]
            if len(partes) >= 2:
                s = re.sub(r"\s+".join(partes), placeholder_c, s, flags=re.IGNORECASE)

    return s


def _inserir_exemplo(
    *,
    doc_id: Optional[int],
    texto: str,
    classe_corrigida: str,
    classe_anterior: str,
    campos_corrigidos: Optional[Dict[str, Any]],
    rotulos_observados: Optional[Dict[str, Any]],
    origem: str,
    peso: float,
    db_path: Optional[str] = None,
) -> int:
    classe_norm = str(classe_corrigida or "").strip().lower()
    if not classe_norm:
        raise ValueError("classe_corrigida não pode ser vazia")

    inicializar_db_aprendizado(db_path)
    esquema = _sanitizar_campos_esquema(classe_norm, campos_corrigidos)
    rot_norm = _normalizar_rotulos_dict(rotulos_observados)
    rot_auto = _detectar_rotulos_no_texto(texto or "", campos_corrigidos)
    for k_auto, v_auto in rot_auto.items():
        atual = rot_norm.setdefault(k_auto, [])
        for r_a in v_auto:
            if r_a not in atual:
                atual.append(r_a)

    texto_anon = anonimizar_texto_para_aprendizado(texto or "")
    texto_anon = _scrub_pii_conhecido(texto_anon, campos_corrigidos, rot_norm)
    termos = _extrair_termos_limpos(texto_anon)
    peso_clamped = max(0.1, min(2.0, float(peso)))

    conn = _conectar(db_path)
    try:
        with conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO aprendizado_exemplos (
                    doc_id, classe_corrigida, classe_anterior,
                    texto_anonimizado, campos_json, rotulos_json,
                    origem, peso, ativo
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1)
                """,
                (
                    doc_id,
                    classe_norm,
                    str(classe_anterior or "").strip().lower(),
                    texto_anon,
                    json.dumps(esquema, ensure_ascii=False, separators=(",", ":")),
                    json.dumps(rot_norm, ensure_ascii=False, separators=(",", ":")) if rot_norm else "{}",
                    str(origem or "correcao_usuario"),
                    peso_clamped,
                ),
            )
            ex_id = int(cur.lastrowid)
            _atualizar_termos_classe(cur, classe_norm, termos, peso_clamped)
            return ex_id
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# API Pública Principal (M2 <-> M3)
# ---------------------------------------------------------------------------

def registrar_correcao_classe(
    doc_id: Optional[int],
    texto: str,
    classe_anterior: str,
    classe_corrigida: str,
    *,
    db_path: Optional[str] = None,
) -> int:
    """Registra correção de classe documental com exemplo anonimizado e atualização de termos."""
    return _inserir_exemplo(
        doc_id=doc_id,
        texto=texto,
        classe_corrigida=classe_corrigida,
        classe_anterior=classe_anterior,
        campos_corrigidos={"tipo_documento": classe_corrigida},
        rotulos_observados=None,
        origem="correcao_classe",
        peso=1.4,
        db_path=db_path,
    )


def registrar_correcao_kie(
    doc_id: Optional[int],
    texto: str,
    tipo: str,
    campos_corrigidos: Dict[str, Any],
    *,
    rotulos_observados: Optional[Dict[str, str]] = None,
    origem: str = "correcao_usuario",
    db_path: Optional[str] = None,
) -> int:
    """Registra correção de campos KIE (sem PII bruto) e eventuais rótulos observados."""
    return _inserir_exemplo(
        doc_id=doc_id,
        texto=texto,
        classe_corrigida=tipo,
        classe_anterior=tipo,
        campos_corrigidos=campos_corrigidos,
        rotulos_observados=rotulos_observados,
        origem=origem,
        peso=1.3,
        db_path=db_path,
    )


def registrar_validacao_positiva(
    doc_id: Optional[int],
    texto: str,
    tipo: str,
    campos_corrigidos: Optional[Dict[str, Any]] = None,
    *,
    db_path: Optional[str] = None,
) -> int:
    """Reforça positivamente uma classificação/extração confirmada pelo usuário."""
    return _inserir_exemplo(
        doc_id=doc_id,
        texto=texto,
        classe_corrigida=tipo,
        classe_anterior=tipo,
        campos_corrigidos=campos_corrigidos or {"tipo_documento": tipo},
        rotulos_observados=None,
        origem="validacao_positiva",
        peso=1.0,
        db_path=db_path,
    )


def pontuar_aprendizado(
    texto_norm: str,
    *,
    db_path: Optional[str] = None,
) -> Dict[str, float]:
    """Calcula bônus calibrado (0.0..0.35) por classe usando termos aprendidos e exemplos."""
    if not texto_norm or not str(texto_norm).strip():
        return {}

    caminho = _resolver_db_path(db_path)
    if not os.path.exists(caminho):
        return {}

    tokens_doc = set(_extrair_termos_limpos(texto_norm))
    if not tokens_doc:
        return {}

    conn = _conectar(caminho)
    try:
        cur = conn.cursor()
        tbls = {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "aprendizado_termos" not in tbls and "aprendizado_exemplos" not in tbls:
            return {}

        scores_classe: Dict[str, float] = {}

        # 1. Pontuação por termos discriminativos (especificidade entre classes)
        if "aprendizado_termos" in tbls:
            rows_termos = cur.execute(
                "SELECT classe, termo, peso, ocorrencias FROM aprendizado_termos"
            ).fetchall()

            df_termo: Dict[str, int] = {}
            termos_por_classe: Dict[str, List[Tuple[str, float, int]]] = {}
            for r in rows_termos:
                cls = str(r["classe"] or "").strip().lower()
                trm = str(r["termo"] or "").strip().lower()
                if not cls or not trm:
                    continue
                df_termo[trm] = df_termo.get(trm, 0) + 1
                termos_por_classe.setdefault(cls, []).append(
                    (trm, float(r["peso"] or 1.0), int(r["ocorrencias"] or 1))
                )

            num_classes = max(len(termos_por_classe), 1)
            for cls, lista_t in termos_por_classe.items():
                soma_match = 0.0
                soma_total = 0.0
                hits = 0
                for trm, peso_t, ocorr in lista_t:
                    idf = 1.0 + math.log((num_classes + 1.0) / (df_termo.get(trm, 1) + 0.5))
                    w = max(0.1, min(2.0, peso_t)) * (1.0 + 0.25 * math.log1p(ocorr)) * idf
                    soma_total += w
                    if trm in tokens_doc:
                        soma_match += w
                        hits += 1
                if hits > 0 and soma_total > 0.0:
                    cobertura = soma_match / soma_total
                    fator_hits = min(1.0, hits / 4.0)
                    sc_t = min(0.28, (cobertura * 0.22) + (fator_hits * 0.14))
                    scores_classe[cls] = max(scores_classe.get(cls, 0.0), sc_t)

        # 2. Pontuação complementar por similaridade estrutural com exemplos ativos
        if "aprendizado_exemplos" in tbls:
            rows_ex = cur.execute(
                """
                SELECT classe_corrigida, texto_anonimizado, peso
                FROM aprendizado_exemplos
                WHERE ativo = 1
                ORDER BY id DESC
                LIMIT 120
                """
            ).fetchall()
            for r in rows_ex:
                cls = str(r["classe_corrigida"] or "").strip().lower()
                toks_ex = set(_extrair_termos_limpos(r["texto_anonimizado"] or ""))
                if not cls or not toks_ex:
                    continue
                inter = len(tokens_doc & toks_ex)
                if inter < 2:
                    continue
                uniao = len(tokens_doc | toks_ex) or 1
                jaccard = inter / float(uniao)
                recall = inter / float(len(toks_ex))
                peso_ex = max(0.1, min(2.0, float(r["peso"] or 1.0)))
                sc_ex = min(0.35, ((jaccard * 0.20) + (recall * 0.22)) * min(1.25, 0.75 + 0.25 * peso_ex))
                if sc_ex > 0.0:
                    atual = scores_classe.get(cls, 0.0)
                    combinado = min(_TETO_BONUS_APRENDIZADO, max(atual, sc_ex) + 0.05 * min(atual, sc_ex))
                    scores_classe[cls] = combinado

        return {
            cls: round(min(_TETO_BONUS_APRENDIZADO, max(0.0, val)), 4)
            for cls, val in scores_classe.items()
            if val > 0.0
        }
    except Exception as e:
        logger.debug("Falha ao pontuar aprendizado incremental: %s", e)
        return {}
    finally:
        conn.close()


def obter_penalidades_aprendizado(
    texto_norm: str,
    *,
    db_path: Optional[str] = None,
) -> Dict[str, float]:
    """Retorna penalidades calibradas (0.0..0.38) para classes anteriores corrigidas em exemplos muito similares."""
    if not texto_norm or not str(texto_norm).strip():
        return {}

    caminho = _resolver_db_path(db_path)
    if not os.path.exists(caminho):
        return {}

    tokens_doc = set(_extrair_termos_limpos(texto_norm))
    if len(tokens_doc) < 3:
        return {}

    conn = _conectar(caminho)
    try:
        cur = conn.cursor()
        tbls = {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "aprendizado_exemplos" not in tbls:
            return {}

        rows = cur.execute(
            """
            SELECT classe_anterior, classe_corrigida, texto_anonimizado, peso
            FROM aprendizado_exemplos
            WHERE ativo = 1
              AND classe_anterior IS NOT NULL
              AND classe_anterior != ''
              AND lower(classe_anterior) != lower(classe_corrigida)
            ORDER BY id DESC
            LIMIT 120
            """
        ).fetchall()

        penalidades: Dict[str, float] = {}
        for r in rows:
            cls_ant = str(r["classe_anterior"] or "").strip().lower()
            if not cls_ant or cls_ant in ("documento não reconhecido", "outros", "desconhecido"):
                continue
            toks_ex = set(_extrair_termos_limpos(r["texto_anonimizado"] or ""))
            if len(toks_ex) < 3:
                continue
            inter = len(tokens_doc & toks_ex)
            if inter < 3:
                continue
            uniao = len(tokens_doc | toks_ex) or 1
            jaccard = inter / float(uniao)
            recall = inter / float(len(toks_ex))
            if recall >= 0.45 and jaccard >= 0.25:
                peso_ex = max(0.1, min(2.0, float(r["peso"] or 1.0)))
                pen = min(0.38, (0.20 + 0.18 * jaccard) * min(1.15, 0.8 + 0.2 * peso_ex))
                if pen > penalidades.get(cls_ant, 0.0):
                    penalidades[cls_ant] = round(pen, 4)

        return penalidades
    except Exception as e:
        logger.debug("Falha ao calcular penalidades de aprendizado: %s", e)
        return {}
    finally:
        conn.close()


def obter_exemplos_kie(
    tipo: Optional[str] = None,
    *,
    limite: int = 2,
    max_chars: int = 400,
    db_path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Retorna até 2 exemplos anonimizados e compactos para few-shot no KIE (num_ctx=3072)."""
    caminho = _resolver_db_path(db_path)
    if not os.path.exists(caminho):
        return []

    lim_efetivo = max(0, min(_MAX_EXEMPLOS_KIE, int(limite)))
    chars_efetivo = max(50, min(_MAX_CHARS_EXEMPLO_KIE, int(max_chars)))
    if lim_efetivo == 0:
        return []

    tipo_norm = str(tipo or "").strip().lower()
    conn = _conectar(caminho)
    try:
        cur = conn.cursor()
        tbls = {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "aprendizado_exemplos" not in tbls:
            return []

        if tipo_norm:
            rows = cur.execute(
                """
                SELECT id, classe_corrigida, texto_anonimizado, campos_json, rotulos_json, origem, peso
                FROM aprendizado_exemplos
                WHERE ativo = 1 AND lower(classe_corrigida) = ?
                ORDER BY peso DESC, id DESC
                LIMIT ?
                """,
                (tipo_norm, lim_efetivo),
            ).fetchall()
        else:
            rows = cur.execute(
                """
                SELECT id, classe_corrigida, texto_anonimizado, campos_json, rotulos_json, origem, peso
                FROM aprendizado_exemplos
                WHERE ativo = 1
                ORDER BY peso DESC, id DESC
                LIMIT ?
                """,
                (lim_efetivo,),
            ).fetchall()

        exemplos: List[Dict[str, Any]] = []
        for r in rows:
            txt_anon = anonimizar_texto_para_aprendizado(r["texto_anonimizado"] or "")
            txt_trunc = txt_anon[:chars_efetivo]
            campos_raw = r["campos_json"] or "{}"
            try:
                campos_obj = json.loads(campos_raw)
                esquema_in = (
                    campos_obj.get("esquema_anonimizado")
                    if isinstance(campos_obj, dict) and "esquema_anonimizado" in campos_obj
                    else campos_obj
                )
                campos_compacto = json.dumps(
                    _sanitizar_campos_esquema(r["classe_corrigida"], esquema_in if isinstance(esquema_in, dict) else {}),
                    ensure_ascii=False,
                    separators=(",", ":"),
                )
            except Exception:
                campos_compacto = json.dumps(
                    _sanitizar_campos_esquema(r["classe_corrigida"], {}),
                    ensure_ascii=False,
                    separators=(",", ":"),
                )

            exemplos.append({
                "id": int(r["id"]),
                "classe_corrigida": r["classe_corrigida"],
                "texto_anonimizado": txt_trunc,
                "campos_json": campos_compacto,
                "origem": r["origem"],
                "peso": float(r["peso"] or 1.0),
            })
        return exemplos
    except Exception as e:
        logger.debug("Falha ao obter exemplos KIE: %s", e)
        return []
    finally:
        conn.close()


def obter_rotulos_aprendidos(*, db_path: Optional[str] = None) -> Dict[str, List[str]]:
    """Retorna mapa {campo_kie: [alias1, alias2, ...]} aprendido a partir das correções."""
    caminho = _resolver_db_path(db_path)
    if not os.path.exists(caminho):
        return {}

    conn = _conectar(caminho)
    try:
        cur = conn.cursor()
        tbls = {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        if "aprendizado_exemplos" not in tbls:
            return {}

        rows = cur.execute(
            """
            SELECT rotulos_json, peso
            FROM aprendizado_exemplos
            WHERE ativo = 1 AND rotulos_json IS NOT NULL AND rotulos_json != '' AND rotulos_json != '{}'
            ORDER BY peso DESC, id DESC
            """
        ).fetchall()

        scores_rot: Dict[str, Dict[str, float]] = {}
        for r in rows:
            try:
                obj = json.loads(r["rotulos_json"] or "{}")
            except Exception:
                continue
            if not isinstance(obj, dict):
                continue
            peso_row = max(0.1, min(2.0, float(r["peso"] or 1.0)))
            for campo, val in obj.items():
                campo_k = str(campo or "").strip()
                if not campo_k:
                    continue
                itens = val if isinstance(val, list) else [val]
                for rot in itens:
                    r_str = str(rot or "").strip()
                    if 2 <= len(r_str) <= 40:
                        mapa_c = scores_rot.setdefault(campo_k, {})
                        mapa_c[r_str] = mapa_c.get(r_str, 0.0) + peso_row

        return {
            campo: [k for k, _ in sorted(mapa.items(), key=lambda x: -x[1])]
            for campo, mapa in scores_rot.items()
            if mapa
        }
    except Exception as e:
        logger.debug("Falha ao obter rótulos aprendidos: %s", e)
        return {}
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Exportação / Importação Segura e Estatísticas
# ---------------------------------------------------------------------------

def exportar_contribuicoes_anonimizadas(
    caminho_json: str,
    *,
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Exporta exemplos e termos anonimizados para JSON portátil (zero PII bruto)."""
    inicializar_db_aprendizado(db_path)
    conn = _conectar(db_path)
    try:
        cur = conn.cursor()
        rows_ex = cur.execute(
            """
            SELECT classe_corrigida, classe_anterior, texto_anonimizado,
                   campos_json, rotulos_json, origem, peso
            FROM aprendizado_exemplos
            WHERE ativo = 1
            ORDER BY id ASC
            """
        ).fetchall()
        rows_term = cur.execute(
            """
            SELECT classe, termo, peso, ocorrencias
            FROM aprendizado_termos
            ORDER BY classe ASC, peso DESC, termo ASC
            """
        ).fetchall()
    finally:
        conn.close()

    exemplos_out: List[Dict[str, Any]] = []
    for r in rows_ex:
        cls = str(r["classe_corrigida"] or "").strip().lower()
        txt_anon = anonimizar_texto_para_aprendizado(r["texto_anonimizado"] or "")
        try:
            campos_raw = json.loads(r["campos_json"] or "{}")
        except Exception:
            campos_raw = {}
        campos_seguros = _sanitizar_campos_esquema(cls, campos_raw.get("esquema_anonimizado") if isinstance(campos_raw, dict) and "esquema_anonimizado" in campos_raw else campos_raw)
        try:
            rot_raw = json.loads(r["rotulos_json"] or "{}")
        except Exception:
            rot_raw = {}
        exemplos_out.append({
            "classe_corrigida": cls,
            "classe_anterior": str(r["classe_anterior"] or "").strip().lower(),
            "texto_anonimizado": txt_anon,
            "campos_json": campos_seguros,
            "rotulos_json": _normalizar_rotulos_dict(rot_raw),
            "origem": str(r["origem"] or "exportacao"),
            "peso": round(max(0.1, min(2.0, float(r["peso"] or 1.0))), 3),
        })

    termos_out = [
        {
            "classe": str(r["classe"] or "").strip().lower(),
            "termo": str(r["termo"] or "").strip().lower(),
            "peso": round(max(0.1, min(2.0, float(r["peso"] or 1.0))), 3),
            "ocorrencias": int(r["ocorrencias"] or 1),
        }
        for r in rows_term
        if r["classe"] and r["termo"]
    ]

    payload = {
        "versao_schema": VERSAO_SCHEMA_EXPORT,
        "gerado_em": datetime.now(timezone.utc).isoformat(),
        "exemplos": exemplos_out,
        "termos": termos_out,
    }

    pasta = os.path.dirname(os.path.abspath(caminho_json))
    if pasta:
        os.makedirs(pasta, exist_ok=True)
    with open(caminho_json, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    return {
        "caminho": caminho_json,
        "versao_schema": VERSAO_SCHEMA_EXPORT,
        "total_exemplos": len(exemplos_out),
        "total_termos": len(termos_out),
    }


def importar_contribuicoes(
    caminho_json: str,
    *,
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Valida, re-anonimiza e importa contribuições de aprendizado incremental."""
    with open(caminho_json, "r", encoding="utf-8") as f:
        payload = json.load(f)

    if not isinstance(payload, dict):
        raise ValueError("Payload JSON de contribuições deve ser um objeto.")

    versao = payload.get("versao_schema")
    if versao != VERSAO_SCHEMA_EXPORT:
        raise ValueError(f"versao_schema inválida ou não suportada: {versao!r}")

    exemplos_raw = payload.get("exemplos")
    termos_raw = payload.get("termos", [])
    if not isinstance(exemplos_raw, list) or not isinstance(termos_raw, list):
        raise ValueError("Campos obrigatórios 'exemplos' (lista) ou 'termos' (lista) inválidos.")

    inicializar_db_aprendizado(db_path)
    exemplos_importados = 0
    termos_importados = 0
    rejeitados = 0

    conn = _conectar(db_path)
    try:
        with conn:
            cur = conn.cursor()

            for item in exemplos_raw:
                if not isinstance(item, dict):
                    rejeitados += 1
                    continue
                cls = str(item.get("classe_corrigida") or "").strip().lower()
                txt_in = item.get("texto_anonimizado")
                if not cls or len(cls) > 80 or not isinstance(txt_in, str) or not txt_in.strip():
                    rejeitados += 1
                    continue
                if len(txt_in) > _MAX_CHARS_TEXTO_IMPORT:
                    txt_in = txt_in[:_MAX_CHARS_TEXTO_IMPORT]

                try:
                    peso_bruto = float(item.get("peso", 1.0))
                except (TypeError, ValueError):
                    rejeitados += 1
                    continue
                if not math.isfinite(peso_bruto):
                    rejeitados += 1
                    continue
                peso = max(0.1, min(2.0, peso_bruto))

                txt_anon = anonimizar_texto_para_aprendizado(txt_in)
                cls_ant = str(item.get("classe_anterior") or cls).strip().lower()[:80]
                campos_raw = item.get("campos_json")
                if isinstance(campos_raw, str):
                    try:
                        campos_raw = json.loads(campos_raw)
                    except Exception:
                        campos_raw = {}
                esquema_in = (
                    campos_raw.get("esquema_anonimizado")
                    if isinstance(campos_raw, dict) and "esquema_anonimizado" in campos_raw
                    else campos_raw
                )
                esquema_dict = esquema_in if isinstance(esquema_in, dict) else {}
                campos_seg = _sanitizar_campos_esquema(cls, esquema_dict)
                rot_seg = _normalizar_rotulos_dict(item.get("rotulos_json"))
                txt_anon = _scrub_pii_conhecido(txt_anon, esquema_dict, rot_seg)
                origem = str(item.get("origem") or "importacao")[:40]

                cur.execute(
                    """
                    INSERT INTO aprendizado_exemplos (
                        doc_id, classe_corrigida, classe_anterior,
                        texto_anonimizado, campos_json, rotulos_json,
                        origem, peso, ativo
                    ) VALUES (NULL, ?, ?, ?, ?, ?, ?, ?, 1)
                    """,
                    (
                        cls,
                        cls_ant,
                        txt_anon,
                        json.dumps(campos_seg, ensure_ascii=False, separators=(",", ":")),
                        json.dumps(rot_seg, ensure_ascii=False, separators=(",", ":")) if rot_seg else "{}",
                        origem,
                        peso,
                    ),
                )
                termos_ex = _extrair_termos_limpos(txt_anon)
                _atualizar_termos_classe(cur, cls, termos_ex, peso)
                exemplos_importados += 1

            for item_t in termos_raw:
                if not isinstance(item_t, dict):
                    rejeitados += 1
                    continue
                cls_t = str(item_t.get("classe") or "").strip().lower()
                termo_raw = str(item_t.get("termo") or "").strip()
                termos_validos = _extrair_termos_limpos(termo_raw)
                if not cls_t or len(cls_t) > 80 or len(termos_validos) != 1:
                    rejeitados += 1
                    continue
                try:
                    peso_t_bruto = float(item_t.get("peso", 1.0))
                    ocorr_t = max(1, min(1000, int(item_t.get("ocorrencias", 1))))
                except (TypeError, ValueError):
                    rejeitados += 1
                    continue
                if not math.isfinite(peso_t_bruto):
                    rejeitados += 1
                    continue
                peso_t = max(0.1, min(2.0, peso_t_bruto))

                cur.execute(
                    """
                    INSERT INTO aprendizado_termos (classe, termo, peso, ocorrencias, atualizado_em)
                    VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
                    ON CONFLICT(classe, termo) DO UPDATE SET
                        ocorrencias = aprendizado_termos.ocorrencias + excluded.ocorrencias,
                        peso = MIN(2.0, MAX(aprendizado_termos.peso, excluded.peso)),
                        atualizado_em = CURRENT_TIMESTAMP
                    """,
                    (cls_t, termos_validos[0], peso_t, ocorr_t),
                )
                termos_importados += 1
    finally:
        conn.close()

    return {
        "versao_schema": VERSAO_SCHEMA_EXPORT,
        "exemplos_importados": exemplos_importados,
        "termos_importados": termos_importados,
        "rejeitados": rejeitados,
    }


def obter_estatisticas_aprendizado(*, db_path: Optional[str] = None) -> Dict[str, Any]:
    """Retorna contagens e resumo do aprendizado incremental sem levantar exceção."""
    vazio = {
        "total_exemplos": 0,
        "total_termos": 0,
        "total_classes": 0,
        "total_rotulos": 0,
        "exemplos_por_classe": {},
    }
    try:
        caminho = _resolver_db_path(db_path)
        if not os.path.exists(caminho):
            return vazio
        conn = _conectar(caminho)
        try:
            cur = conn.cursor()
            tbls = {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
            total_ex = 0
            ex_por_cls: Dict[str, int] = {}
            if "aprendizado_exemplos" in tbls:
                total_ex = int(
                    cur.execute("SELECT COUNT(*) FROM aprendizado_exemplos WHERE ativo = 1").fetchone()[0] or 0
                )
                for r in cur.execute(
                    "SELECT classe_corrigida, COUNT(*) FROM aprendizado_exemplos WHERE ativo = 1 GROUP BY classe_corrigida"
                ).fetchall():
                    if r[0]:
                        ex_por_cls[str(r[0])] = int(r[1] or 0)

            total_term = 0
            if "aprendizado_termos" in tbls:
                total_term = int(cur.execute("SELECT COUNT(*) FROM aprendizado_termos").fetchone()[0] or 0)

            rotulos = obter_rotulos_aprendidos(db_path=caminho)
            total_rot = sum(len(v) for v in rotulos.values())

            return {
                "total_exemplos": total_ex,
                "total_termos": total_term,
                "total_classes": len(ex_por_cls),
                "total_rotulos": total_rot,
                "exemplos_por_classe": ex_por_cls,
            }
        finally:
            conn.close()
    except Exception as e:
        logger.debug("Falha ao obter estatísticas de aprendizado: %s", e)
        return vazio
