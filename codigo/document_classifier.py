"""
Classificador inteligente de documentos em múltiplas camadas (Heurística Ponderada + LLM Local).

Normaliza acentuação e tolera variações típicas de OCR para distinguir com precisão:
- Documentos Civis e de Identificação (RG, CNH, CPF, Certidões de Nascimento/Casamento/Óbito, Título Eleitoral)
- Documentos Acadêmicos e Escolares (Histórico Escolar, Declaração de Matrícula, Boletim, Diploma, Certificado, TCC, Artigo, Livro)
- Documentos Administrativos e Municipais (Guia/Taxa Municipal, Ofício/Portaria, Procuração/Declaração, Relatório, Formulário)
- Documentos Financeiros, Jurídicos, Médicos e Trabalhistas (Nota Fiscal, Boleto/PIX, Recibo, Contrato, Atestado Médico, Currículo, Holerite)
"""
from __future__ import annotations

import json
import re
import unicodedata
from typing import Any, Dict, List, Optional, Tuple


def _normalizar(texto: str) -> str:
    """Remove acentos e converte para minúsculas para casar padrões mesmo com ruído de OCR."""
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", str(texto))
    sem_acento = "".join(c for c in nfkd if not unicodedata.combining(c))
    return sem_acento.lower()


# Mapa aproximado de caracteres maiúsculos/minúsculos lidos de cabeça para baixo (180°) pelo OCR
# Usado apenas como resgate de classificação quando o texto legado foi salvo invertido
_TABELA_RESGATE_180 = str.maketrans({
    "v": "a", "w": "m", "m": "w", "u": "n", "d": "p", "p": "d",
    "b": "q", "q": "b", "y": "r", "l": "t", "3": "e", "4": "f",
    "6": "9", "9": "6", "0": "o",
})


def _decodificar_sinais_180(texto: str) -> str:
    """Reverte linhas curtas para detectar âncoras em textos legados extraídos a 180°."""
    linhas_rev = []
    for ln in _normalizar(texto).splitlines():
        s = ln.strip()
        if s:
            rev = s[::-1]
            # Padrões frequentes de dígrafos invertidos em fontes de documentos brasileiros
            rev = rev.replace("ah", "m").replace("ov", "da").replace("av", "da").replace("13", "e")
            linhas_rev.append(rev.translate(_TABELA_RESGATE_180))
    return "\n".join(linhas_rev)


# Catálogo estruturado de tipos:
# - primarios: expressões altamente específicas do documento (peso 2.5 por match)
# - secundarios: termos de apoio contextual (peso 0.6 por match, só contam se houver pelo menos 1 primário ou >= 3 secundários fortes)
# - exclusoes: se presentes com força, reduzem falso positivo
CATALOGO_TIPOS: Dict[str, Dict[str, Any]] = {
    # --- IDENTIFICAÇÃO CIVIL / PESSOAL ---
    "certidão de óbito": {
        "primarios": [
            r"certidao\s+de\s+[o0]bito",
            r"declaracao\s+de\s+[o0]bito",
            r"declaragao\s+de\s+[o0]bito",
            r"data\s+do\s+falecimento",
            r"local\s+de\s+falecimento",
            r"nome\s+do\s+falecido",
            r"causa\s+da\s+morte",
            r"sepultamento\s*:",
        ],
        "secundarios": [
            r"registro\s+civil\s+das\s+pessoas\s+naturais",
            r"falecido",
            r"obito",
            r"cartorio",
            r"nao\s+fetal",
        ],
        "fuzzy": [
            "certidao de obito",
            "declaracao de obito",
            "nome do falecido",
            "data do falecimento",
            "acidente ou violencia",
        ],
        "peso_base": 1.0,
    },
    "certidão de nascimento": {
        "primarios": [
            r"certidao\s+de\s+nascimento",
            r"data\s+de\s+nascimento\s+por\s+extenso",
            r"nascido\(a\)\s+aos",
            r"declaracao\s+de\s+nascido\s+vivo",
            r"dnv\b",
        ],
        "secundarios": [
            r"registro\s+civil\s+das\s+pessoas\s+naturais",
            r"avos\s+paternos",
            r"avos\s+maternos",
            r"gemeo",
        ],
        "fuzzy": [
            "certidao de nascimento",
            "declaracao de nascido vivo",
            "data de nascimento por extenso",
            "nascido(a) aos",
            "avos paternos",
            "avos maternos",
        ],
        "peso_base": 0.98,
    },
    "certidão de casamento": {
        "primarios": [
            r"certidao\s+de\s+casamento",
            r"regime\s+de\s+bens",
            r"comunhao\s+(?:parcial|universal)\s+de\s+bens",
            r"nome\s+que\s+passou\s+a\s+usar",
            r"contraentes",
            r"data\s+da\s+celebracao",
        ],
        "secundarios": [
            r"registro\s+civil\s+das\s+pessoas\s+naturais",
            r"conjuge",
            r"celebracao",
        ],
        "fuzzy": [
            "certidao de casamento",
            "regime de bens",
            "comunhao parcial de bens",
            "nome que passou a usar",
            "data da celebracao",
        ],
        "peso_base": 0.98,
    },
    "cnh": {
        "primarios": [
            r"carteira\s+nacional\s+de\s+habilitacao",
            r"permissao\s+para\s+dirigir",
            r"permiso\s+de\s+conduccion",
            r"driver\s*license",
            r"cat\.?\s*hab",
            r"senatran",
            r"denatran",
            r"detran",
            r"federativa\s+do\s+brasil[\s\S]{0,60}transito",
        ],
        "secundarios": [
            r"1a\s+habilitacao",
            r"primeira\s+habilitacao",
            r"transito",
            r"validade",
        ],
        "fuzzy": [
            "carteira nacional de habilitacao",
            "permissao para dirigir",
            "departamento estadual de transito",
        ],
        "peso_base": 1.0,
    },
    "rg / identidade": {
        "primarios": [
            r"carteira\s+de\s+identidade",
            r"registro\s+geral",
            r"secretaria\s+de\s+(?:estado\s+de\s+)?seguranca\s+public[a-z]",
            r"instituto\s+de\s+[ik]dentificac[a-z]{1,3}",
            r"politec",
            r"ssp[\s/\-][a-z]{2}",
            r"cardholder.?s\s+signature",
            r"valida\s+em\s+todo\s+o\s+territorio\s+nacional",
            r"lei\s+n[oº°]?\s*7\.?116",
        ],
        "secundarios": [
            r"filiacao",
            r"naturalidade",
            r"doc\.?\s*origem",
            r"orgao\s+expedidor",
            r"expe[dn]icao",
            r"data\s+de\s+nascimento",
            r"assinatura\s+do\s+titular",
            r"assinatura\s+do\s+diretor",
        ],
        "fuzzy": [
            "secretaria de seguranca publica",
            "seguranca publica",
            "instituto de identificacao",
            "carteira de identidade",
            "valida em todo o territorio nacional",
            "assinatura do diretor",
        ],
        "peso_base": 0.98,
    },
    "cpf / comprovante cadastral": {
        "primarios": [
            r"comprovante\s+de\s+(?:inscricao\s+e\s+de\s+)?situacao\s+cadastral\s+no\s+cpf",
            r"cadastro\s+de\s+pessoas?\s+fisicas?",
            r"secretaria\s+da\s+receita\s+federal",
            r"situacao\s+cadastral\s*:\s*regular",
            r"ministerio\s+da\s+fazenda[\s\S]{0,80}cpf",
            r"\bcic\b[\s\S]{0,80}(?:cpf|receita\s+federal|ministerio\s+da\s+fazenda|pessoa\s+fisica|nascimento)",
        ],
        "secundarios": [
            r"receita\s+federal",
            r"ministerio\s+da\s+fazenda",
            r"\bcic\b",
            r"numero\s+de\s+inscricao\s+no\s+cpf",
        ],
        "fuzzy": [
            "ministerio da fazenda",
            "cadastro de pessoas fisicas",
            "cadastro de pessoa fisica",
            "secretaria da receita federal",
            "comprovante de situacao cadastral",
        ],
        "peso_base": 0.96,
    },
    "título de eleitor": {
        "primarios": [
            r"titulo\s+eleitoral",
            r"[tp]itulo\s+de\s+eleitor",
            r"justica\s+eleitoral",
            r"zona\s+eleitoral",
        ],
        "secundarios": [
            r"secao",
            r"inscricao",
            r"tribunal\s+superior\s+eleitoral",
        ],
        "fuzzy": [
            "titulo de eleitor",
            "justica eleitoral",
        ],
        "peso_base": 0.96,
    },
    "certidão / registro cartorial": {
        "primarios": [
            r"servico\s+notarial\s+e\s+registral",
            r"tabelionato\s+de\s+notas",
            r"oficial\s+d[eo]\s+registro\s+civil",
            r"registro\s+civil[\s\S]{0,120}certid",
            r"liv\.?\s*\d+[\-\s]?[ab]?[\s\S]{0,25}fls\.?\s*\d+",
        ],
        "secundarios": [
            r"cartorio",
            r"comarca",
            r"distrito",
            r"certidao",
        ],
        "fuzzy": [
            "servico notarial e registral",
            "oficial do registro civil",
            "registro civil das pessoas naturais",
        ],
        "peso_base": 0.93,
    },

    # --- ACADÊMICO / ESCOLAR ---
    "histórico escolar": {
        "primarios": [
            r"historico\s+escolar",
            r"historico\s+academico",
            r"grade\s+curricular",
            r"coeficiente\s+de\s+rendimento",
            r"componentes?\s+curriculares?",
            r"unidades?\s+curriculares?",
            r"disciplinas\s+cursadas",
        ],
        "secundarios": [
            r"carga\s+horaria",
            r"integralizacao",
            r"semestre",
            r"aprovado",
        ],
        "peso_base": 0.99,
    },
    "declaração de matrícula": {
        "primarios": [
            r"declaracao\s+de\s+matricula",
            r"atestado\s+de\s+matricula",
            r"comprovante\s+de\s+matricula",
            r"regularmente\s+matriculado",
            r"vinculo\s+academico",
        ],
        "secundarios": [
            r"matricula",
            r"periodo\s+letivo",
            r"instituicao\s+de\s+ensino",
        ],
        "peso_base": 0.98,
    },
    "boletim": {
        "primarios": [
            r"boletim\s+escolar",
            r"boletim\s+de\s+notas",
            r"quadro\s+de\s+notas",
            r"quadro\s+de\s+rendimento\s+escolar",
            r"aproveitamento\s+escolar",
            r"rendimento\s+escolar",
        ],
        "secundarios": [
            r"media\s+final",
            r"media\s+global",
            r"bimestre",
            r"trimestre",
            r"frequencia",
        ],
        "peso_base": 0.97,
    },
    "certificado de conclusão": {
        "primarios": [
            r"certificado\s+de\s+conclusao",
            r"certificamos\s+que.*concluiu",
            r"concluiu\s+o\s+curso",
            r"certificado\s+de\s+participacao",
        ],
        "secundarios": [
            r"carga\s+horaria",
            r"certificado",
            r"conclusao\s+de\s+curso",
        ],
        "peso_base": 0.96,
    },
    "diploma": {
        "primarios": [
            r"\bdiploma\b",
            r"conferir\s+o\s+grau",
            r"confere\s+o\s+titulo\s+de",
            r"outorga\s+de\s+grau",
            r"titulo\s+de\s+(?:bacharel|licenciado|tecnologo|mestre|doutor)",
        ],
        "secundarios": [
            r"reitor",
            r"ministerio\s+da\s+educacao",
            r"universidade",
        ],
        "peso_base": 0.96,
    },
    "declaração de frequência": {
        "primarios": [
            r"declaracao\s+de\s+frequencia",
            r"atestado\s+de\s+frequencia",
            r"frequencia\s+escolar",
        ],
        "secundarios": [
            r"assiduidade",
            r"presenca",
        ],
        "peso_base": 0.95,
    },
    "ata de resultados": {
        "primarios": [
            r"ata\s+de\s+resultados",
            r"ata\s+final",
            r"conselho\s+de\s+classe",
        ],
        "secundarios": [
            r"reuniao\s+de\s+avaliacao",
            r"aprovados",
        ],
        "peso_base": 0.95,
    },
    "requerimento acadêmico": {
        "primarios": [
            r"requerimento\s+academico",
            r"solicitacao\s+de\s+matricula",
            r"aproveitamento\s+de\s+estudos",
            r"trancamento\s+de\s+matricula",
        ],
        "secundarios": [
            r"coordenacao\s+de\s+curso",
            r"secretaria\s+academica",
        ],
        "peso_base": 0.94,
    },
    "atividade / avaliação acadêmica": {
        "primarios": [
            r"lista\s+de\s+exercicios",
            r"avaliacao\s+(?:bimestral|semestral|parcial|final)",
            r"caderno\s+de\s+questoes",
            r"questao\s+0?1\b",
        ],
        "secundarios": [
            r"resolva",
            r"calcule",
            r"converta",
            r"professor",
        ],
        "peso_base": 0.92,
    },
    "trabalho acadêmico / tcc": {
        "primarios": [
            r"trabalho\s+de\s+conclusao\s+de\s+curso",
            r"monografia\s+apresentada",
            r"dissertacao\s+apresentada",
            r"tese\s+apresentada",
            r"pre[\-\s]?projeto\s+de\s+pesquisa",
            r"projeto\s+de\s+pesquisa",
            r"relatorio\s+final\s+de\s+estagio",
        ],
        "secundarios": [
            r"orientador\s*:",
            r"banca\s+examinadora",
            r"bacharelado\s+em",
            r"fundamentacao\s+teorica",
        ],
        "peso_base": 0.95,
    },
    "artigo": {
        "primarios": [
            r"\babstract\b",
            r"palavras[\-\s]chave\s*:",
            r"\bkeywords\s*:",
            r"\bdoi\s*:",
            r"\bissn\b",
        ],
        "secundarios": [
            r"introducao",
            r"metodologia",
            r"resultados\s+e\s+discussao",
            r"referencias",
        ],
        "peso_base": 0.90,
    },
    "livro": {
        "primarios": [
            r"\bisbn\b",
            r"ficha\s+catalografica",
            r"todos\s+os\s+direitos\s+reservados",
            r"apostila\s+d[eo]",
            r"sumario\b.*capitulo\s+1",
        ],
        "secundarios": [
            r"capitulo",
            r"prefacio",
            r"editora",
            r"edicao",
        ],
        "peso_base": 0.88,
    },

    # --- ADMINISTRATIVO / PÚBLICO / MUNICIPAL ---
    "guia / taxa municipal": {
        "primarios": [
            r"prefeitura\s+municipal",
            r"secretaria\s+municipal",
            r"taxa\s+de\s+sepultamento",
            r"documento\s+de\s+arrecadacao\s+municipal",
            r"departamento\s+de\s+cadastro.*tributacao",
            r"alvara\s+de",
            r"\biptu\b",
            r"\bissqn\b",
        ],
        "secundarios": [
            r"fiscalizacao",
            r"contribuinte",
            r"municipio\s+de",
        ],
        "peso_base": 0.95,
    },
    "ofício / portaria": {
        "primarios": [
            r"oficio\s+n[ºo°\.]",
            r"memorando\s+n[ºo°\.]",
            r"portaria\s+n[ºo°\.]",
            r"decreto\s+n[ºo°\.]",
            r"edital\s+n[ºo°\.]",
        ],
        "secundarios": [
            r"atenciosamente",
            r"vossa\s+senhoria",
            r"resolve\s*:",
        ],
        "peso_base": 0.94,
    },
    "declaração / procuração": {
        "primarios": [
            r"\bprocuracao\b",
            r"outorgante",
            r"outorgado",
            r"declaro\s+para\s+os\s+devidos\s+fins",
            r"declaramos\s+para\s+os\s+devidos\s+fins",
            r"termo\s+de\s+responsabilidade",
            r"termo\s+de\s+compromisso",
        ],
        "secundarios": [
            r"por\s+ser\s+verdade",
            r"firmo\s+o\s+presente",
        ],
        "peso_base": 0.91,
    },

    # --- SAÚDE ---
    "cartão sus / saúde": {
        "primarios": [
            r"cartao\s+nacional\s+(?:de\s+)?saude",
            r"\bcns\b\s*[:nº]*\s*\d{3}",
            r"\b\d{3}\s+\d{4}\s+\d{4}\s+\d{4}\b",
        ],
        "secundarios": [
            r"sistema\s+unico\s+de\s+saude",
            r"grupo\s+sanguineo",
            r"data\s+nasc",
        ],
        "fuzzy": [
            "cartao nacional de saude",
            "sistema unico de saude",
        ],
        "peso_base": 0.95,
    },
    "atestado / laudo médico": {
        "primarios": [
            r"atestado\s+medico",
            r"laudo\s+medico",
            r"receituario",
            r"prontuario\s+medico",
            r"\bcid[\-\s]?1?0?\s*:",
            r"\bcrm[\s/\-][a-z]{2}",
        ],
        "secundarios": [
            r"paciente",
            r"afastamento",
            r"unidade\s+de\s+pronto\s+atendimento",
            r"\bsus\b",
        ],
        "peso_base": 0.96,
    },

    # --- FINANCEIRO / FISCAL / COMERCIAL ---
    "fatura": {
        "primarios": [
            r"nota\s+fiscal",
            r"\bnf[\-\s]?e\b",
            r"\bdanfe\b",
            r"\bfatura\b",
            r"\binvoice\b",
        ],
        "secundarios": [
            r"valor\s+total",
            r"chave\s+de\s+acesso",
            r"cnpj",
            r"descricao\s+do\s+produto",
        ],
        "peso_base": 0.93,
    },
    "boleto / comprovante": {
        "primarios": [
            r"comprovante\s+de\s+(?:pagamento|transferencia|transacao|pix)",
            r"chave\s+pix",
            r"linha\s+digitavel",
            r"nosso\s+numero",
            r"beneficiario\s*/\s*cedente",
        ],
        "secundarios": [
            r"vencimento",
            r"agencia",
            r"instituicao\s+destinataria",
        ],
        "peso_base": 0.94,
    },
    "recibo": {
        "primarios": [
            r"\brecibo\b",
            r"recebi\s+de\b",
            r"recebemos\s+de\b",
            r"importancia\s+de\s+r\$",
        ],
        "secundarios": [
            r"referente\s+a",
            r"servico\s+prestado",
            r"quitacao",
        ],
        "peso_base": 0.90,
    },

    # --- JURÍDICO / CONTRATUAL ---
    "contrato": {
        "primarios": [
            r"contrato\s+de\b",
            r"clausula\s+primeira",
            r"partes\s+contratantes",
            r"contratante\s*:",
            r"contratad[oa]\s*:",
        ],
        "secundarios": [
            r"clausula",
            r"foro\s+da\s+comarca",
            r"testemunhas",
        ],
        "peso_base": 0.95,
    },
    "autorização": {
        "primarios": [
            r"termo\s+de\s+autorizacao",
            r"autorizacao\s+para",
            r"autorizo\s+expressamente",
            r"alvara\s+judicial",
        ],
        "secundarios": [
            r"permissao",
            r"validade",
        ],
        "peso_base": 0.88,
    },

    # --- RECURSOS HUMANOS ---
    "currículo": {
        "primarios": [
            r"curriculum\s+vitae",
            r"\bcurriculo\b",
            r"experiencia\s+profissional",
            r"objetivo\s+profissional",
            r"historico\s+profissional",
        ],
        "secundarios": [
            r"formacao\s+academica",
            r"idiomas",
            r"habilidades",
            r"cursos\s+complementares",
        ],
        "peso_base": 0.92,
    },
    "holerite / trabalhista": {
        "primarios": [
            r"demonstrativo\s+de\s+pagamento",
            r"recibo\s+de\s+pagamento\s+de\s+salario",
            r"contracheque",
            r"carteira\s+de\s+trabalho",
            r"\bctps\b",
        ],
        "secundarios": [
            r"\bfgts\b",
            r"\binss\b",
            r"proventos",
            r"descontos",
        ],
        "peso_base": 0.94,
    },

    # --- GENÉRICOS ESTRUTURAIS ---
    "relatório": {
        "primarios": [
            r"relatorio\s+(?:tecnico|mensal|anual|gerencial|de\s+atividades)",
            r"resumo\s+executivo",
            r"executive\s+summary",
        ],
        "secundarios": [
            r"conclusoes",
            r"analise\s+de\s+resultados",
        ],
        "peso_base": 0.86,
    },
    "formulário": {
        "primarios": [
            r"ficha\s+cadastral",
            r"ficha\s+de\s+inscricao",
            r"formulario\s+de",
            r"sim\s*\(\s*\)\s*nao",
        ],
        "secundarios": [
            r"preencha\s+os\s+campos",
            r"assinatura\s+do\s+solicitante",
        ],
        "peso_base": 0.84,
    },
}


TIPOS_PRIORITARIOS: Tuple[str, ...] = (
    # Civis / Identificação
    "cpf / comprovante cadastral",
    "rg / identidade",
    "certidão de nascimento",
    "certidão de casamento",
    "certidão de óbito",
    "certidão / registro cartorial",
    # Escolares / Acadêmicos
    "histórico escolar",
    "declaração de matrícula",
    "boletim",
    "certificado de conclusão",
    "diploma",
    "declaração de frequência",
    "ata de resultados",
    "requerimento acadêmico",
    "atividade / avaliação acadêmica",
    "trabalho acadêmico / tcc",
)

TIPOS_SECUNDARIOS_CADASTRADOS: Tuple[str, ...] = (
    "cnh",
    "título de eleitor",
    "guia / taxa municipal",
    "artigo",
    "livro",
    "ofício / portaria",
    "declaração / procuração",
    "cartão sus / saúde",
    "atestado / laudo médico",
    "fatura",
    "boleto / comprovante",
    "recibo",
    "contrato",
    "autorização",
    "currículo",
    "holerite / trabalhista",
    "relatório",
    "formulário",
)

LIMIAR_RECONHECIMENTO_PADRAO = 0.45
_BONUS_PRIORITARIO_SELETIVO = 0.06
_TETO_BONUS_APRENDIZADO = 0.35


def _pista_por_nome_arquivo(nome_arquivo: str) -> Optional[Tuple[str, float]]:
    nome_norm = _normalizar(nome_arquivo)
    if not nome_norm:
        return None
    pistas_nome = [
        ("historico", "histórico escolar"),
        ("boletim", "boletim"),
        ("matricula", "declaração de matrícula"),
        ("diploma", "diploma"),
        ("tcc", "trabalho acadêmico / tcc"),
        ("pre-projeto", "trabalho acadêmico / tcc"),
        ("apostila", "livro"),
        ("minicurso", "livro"),
        ("lista_", "atividade / avaliação acadêmica"),
        ("certidao", "certidão / registro cartorial"),
        ("recibo", "recibo"),
        ("contrato", "contrato"),
        ("relatorio", "relatório"),
    ]
    for chave, tipo_alvo in pistas_nome:
        if chave in nome_norm:
            return (tipo_alvo, 0.38)
    if re.search(r"\b\d{4}\.\d{4,5}v\d+\b", nome_norm):
        # Padrão arXiv (ex.: 2011.13534v2.pdf) — apoio secundário apenas
        return ("artigo", 0.40)
    return None


def _contar_alfanumericos(texto: str) -> int:
    return sum(1 for c in (texto or "") if c.isalnum())


def _obter_limiar_reconhecimento() -> float:
    try:
        from .config import get_config_value
        val = float(get_config_value("classificador_limiar_reconhecimento", LIMIAR_RECONHECIMENTO_PADRAO))
        return min(max(val, 0.1), 0.95)
    except Exception:
        return LIMIAR_RECONHECIMENTO_PADRAO


def _obter_seletividade_estrita_padrao() -> bool:
    try:
        from .config import get_config_value
        return bool(get_config_value("seletividade_estrita_prioritarios", False))
    except Exception:
        return False


def classificar_documento_detalhado(
    texto: str,
    nome_arquivo: str = "",
    usar_ia_local: bool = True,
    modo_seletivo: bool = True,
    apenas_prioritarios: Optional[bool] = None,
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Classifica documento com seletividade explícita para tipos cadastrados.

    Retorna dicionário estruturado com escopo ('prioritario' | 'secundario' | 'nao_reconhecido'),
    sinalização clara de 'documento não reconhecido' quando fora de escopo ou abaixo do limiar,
    e flag 'precisa_inspecao_alternativa' para acionar fallback seguro entre motores.
    """
    texto_str = "" if texto is None else str(texto)
    pista = _pista_por_nome_arquivo(nome_arquivo)
    estrito = _obter_seletividade_estrita_padrao() if apenas_prioritarios is None else bool(apenas_prioritarios)
    limiar = _obter_limiar_reconhecimento()

    # Regra 1: texto vazio ou < 10 alfanuméricos nunca é promovido pelo nome do arquivo
    if not texto_str.strip() or _contar_alfanumericos(texto_str) < 10:
        cands_vazios = [(pista[0], round(min(pista[1], 0.40), 3))] if pista else []
        motivo_vazio = "texto_vazio" if not texto_str.strip() else "texto_insuficiente"
        return {
            "tipo": "documento não reconhecido",
            "confianca": 0.0,
            "macro_categoria": obter_macro_categoria("documento não reconhecido"),
            "reconhecido": False,
            "escopo": "nao_reconhecido",
            "prioritario": False,
            "motivo_nao_reconhecido": motivo_vazio,
            "precisa_inspecao_alternativa": True,
            "candidatos": cands_vazios,
        }

    texto_norm = _normalizar(texto_str)
    scores = _pontuar_catalogo(texto_norm, usar_fuzzy=True)

    # Resgate de texto legado invertido (180°) se nada pontuou em orientação normal
    if not scores and len(texto_norm) >= 12:
        texto_180 = _decodificar_sinais_180(texto_str)
        scores_180 = _pontuar_catalogo(texto_180, usar_fuzzy=True, limiar_fuzzy=78.0)
        for t_180, s_180 in scores_180.items():
            scores[t_180] = round(min(s_180 * 0.90, 0.88), 3)

    # Gancho seguro M2->M3: aprendizado incremental local-first (bônus calibrado <= 0.35)
    try:
        from .aprendizado_incremental import obter_penalidades_aprendizado, pontuar_aprendizado
        bonus_aprend = pontuar_aprendizado(texto_norm, db_path=db_path) or {}
        for classe_ap, val_ap in bonus_aprend.items():
            classe_k = str(classe_ap or "").strip().lower()
            if classe_k in CATALOGO_TIPOS:
                boost = min(max(float(val_ap), 0.0), _TETO_BONUS_APRENDIZADO)
                if boost > 0.0:
                    novo_sc = scores.get(classe_k, 0.0) + boost
                    if boost >= 0.22:
                        # Forte correspondência a exemplo ensinado: garante superação do limiar mínimo
                        novo_sc = max(novo_sc, 0.50 + (boost - 0.22))
                    scores[classe_k] = min(0.97, novo_sc)

        penalidades_aprend = obter_penalidades_aprendizado(texto_norm, db_path=db_path) or {}
        for classe_ant, val_pen in penalidades_aprend.items():
            classe_ant_k = str(classe_ant or "").strip().lower()
            if classe_ant_k in scores and float(val_pen) > 0.0:
                scores[classe_ant_k] = max(0.0, scores[classe_ant_k] - min(0.38, float(val_pen)))
    except ImportError:
        pass
    except Exception:
        pass

    # Bônus calibrado de especificidade/desempate para TIPOS_PRIORITARIOS em modo seletivo
    if modo_seletivo:
        for tipo_cand in list(scores.keys()):
            if tipo_cand in TIPOS_PRIORITARIOS and scores[tipo_cand] > 0.0:
                scores[tipo_cand] = min(0.97, scores[tipo_cand] + _BONUS_PRIORITARIO_SELETIVO)

    candidatos: List[Tuple[str, float]] = sorted(
        [(t, round(min(float(s), 0.97), 3)) for t, s in scores.items() if float(s) > 0.0],
        key=lambda item: item[1],
        reverse=True,
    )

    if candidatos:
        melhor_tipo, melhor_conf = candidatos[0]
    else:
        melhor_tipo, melhor_conf = ("outros", 0.30)
        if pista:
            pista_tipo, pista_conf = pista
            pista_cap = round(min(float(pista_conf), 0.40), 3)
            candidatos = [(pista_tipo, pista_cap)]
            melhor_tipo, melhor_conf = (pista_tipo, pista_cap)

    # Fallback IA local somente quando padrão é insuficiente e explicitamente permitido
    if melhor_conf < 0.62 and usar_ia_local:
        tipo_ia, conf_ia = _classificar_por_ia(texto_str)
        if tipo_ia not in ("desconhecido", "outros", "documento não reconhecido") and conf_ia > melhor_conf:
            melhor_tipo = tipo_ia
            melhor_conf = round(float(conf_ia), 3)
            candidatos = [(melhor_tipo, melhor_conf)] + [c for c in candidatos if c[0] != melhor_tipo]

    # Decisão final de seletividade
    if modo_seletivo:
        if melhor_tipo in ("outros", "desconhecido", "documento não reconhecido", "") or melhor_conf < limiar:
            motivo = "sem_correspondencia_no_catalogo" if not scores else "abaixo_do_limiar"
            return {
                "tipo": "documento não reconhecido",
                "confianca": round(melhor_conf if candidatos else 0.0, 3),
                "macro_categoria": obter_macro_categoria("documento não reconhecido"),
                "reconhecido": False,
                "escopo": "nao_reconhecido",
                "prioritario": False,
                "motivo_nao_reconhecido": motivo,
                "precisa_inspecao_alternativa": True,
                "candidatos": candidatos,
            }

        if estrito and melhor_tipo not in TIPOS_PRIORITARIOS:
            return {
                "tipo": "documento não reconhecido",
                "confianca": round(melhor_conf, 3),
                "macro_categoria": obter_macro_categoria("documento não reconhecido"),
                "reconhecido": False,
                "escopo": "nao_reconhecido",
                "prioritario": False,
                "motivo_nao_reconhecido": "fora_dos_tipos_prioritarios",
                "precisa_inspecao_alternativa": True,
                "candidatos": candidatos,
            }

    eh_prio = melhor_tipo in TIPOS_PRIORITARIOS
    escopo = "prioritario" if eh_prio else ("secundario" if melhor_tipo in TIPOS_SECUNDARIOS_CADASTRADOS else "nao_reconhecido")
    return {
        "tipo": melhor_tipo,
        "confianca": round(min(melhor_conf, 0.97), 3),
        "macro_categoria": obter_macro_categoria(melhor_tipo),
        "reconhecido": True,
        "escopo": escopo,
        "prioritario": eh_prio,
        "motivo_nao_reconhecido": "",
        "precisa_inspecao_alternativa": False,
        "candidatos": candidatos,
    }


def classificar_documento(
    texto: str,
    nome_arquivo: str = "",
    usar_ia_local: bool = True,
    *,
    db_path: Optional[str] = None,
) -> Tuple[str, float]:
    """
    Classifica um documento combinando padrões exatos, similaridade fuzzy tolerante a OCR,
    regras estruturais de frente/verso, resgate de texto invertido (180°), aprendizado
    incremental e fallback IA, retornando (tipo, confianca).
    """
    det = classificar_documento_detalhado(
        texto=texto,
        nome_arquivo=nome_arquivo,
        usar_ia_local=usar_ia_local,
        modo_seletivo=True,
        apenas_prioritarios=False,
        db_path=db_path,
    )
    return (det["tipo"], det["confianca"])


def _pontuar_catalogo(texto_norm: str, usar_fuzzy: bool = True, limiar_fuzzy: float = 83.5) -> Dict[str, float]:
    try:
        from rapidfuzz import fuzz
    except ImportError:
        fuzz = None

    scores: Dict[str, float] = {}
    texto_compacto = re.sub(r"\s+", " ", texto_norm).strip()

    for tipo, cfg in CATALOGO_TIPOS.items():
        primarios = cfg["primarios"]
        secundarios = cfg["secundarios"]
        fuzzy_list = cfg.get("fuzzy", [])
        peso_base = cfg["peso_base"]

        hits_prim = sum(1 for p in primarios if re.search(p, texto_norm))
        hits_sec = sum(1 for s in secundarios if re.search(s, texto_norm))

        hits_fuzzy = 0
        if usar_fuzzy and fuzz is not None and hits_prim == 0 and len(texto_compacto) >= 12:
            for ancor_f in fuzzy_list:
                limiar_efetivo = max(limiar_fuzzy, 87.5) if ancor_f.startswith("certidao de ") else limiar_fuzzy
                if fuzz.partial_ratio(ancor_f, texto_compacto) >= limiar_efetivo:
                    hits_fuzzy += 1

        # Regra estrutural para verso de RG (sem cabeçalho 'Carteira de Identidade'):
        # presença de 'filiacao' + pelo menos 1 campo típico de verso de RG
        bonus_estrutural = 0.0
        if tipo == "rg / identidade" and hits_prim == 0 and hits_fuzzy == 0:
            tem_filiacao = bool(re.search(r"filiacao", texto_norm)) or (
                fuzz is not None and fuzz.partial_ratio("filiacao", texto_compacto) >= 85.0
            )
            if tem_filiacao and hits_sec >= 2:
                bonus_estrutural = 0.55

        # Regra estrutural para cartão CPF antigo / comprovante minimalista sem cabeçalho completo
        if tipo == "cpf / comprovante cadastral" and hits_prim == 0 and hits_fuzzy == 0:
            tem_cpf_num = bool(re.search(r"\bcpf\b[^\n]{0,40}\d{3}[.,]?\d{3}[.,]?\d{3}-\d{2}", texto_norm))
            tem_dados_pessoais = bool(re.search(r"\bnome\b", texto_norm)) and bool(
                re.search(r"(?:nascimento|inscricao|regular)", texto_norm)
            )
            tem_outro_doc = bool(
                re.search(
                    r"(?:carteira\s+de\s+identidade|registro\s+geral|certidao\s+de|habilitacao|historico\s+escolar|boletim|declaracao\s+de\s+matricula)",
                    texto_norm,
                )
            )
            if tem_cpf_num and tem_dados_pessoais and not tem_outro_doc:
                bonus_estrutural = 0.55

        if hits_prim == 0 and hits_fuzzy == 0 and bonus_estrutural == 0.0 and hits_sec < 3:
            continue

        bruto = (hits_prim * 0.52) + (hits_fuzzy * 0.46) + (hits_sec * 0.14) + bonus_estrutural
        if (hits_prim + hits_fuzzy) >= 2:
            bruto += 0.18
        scores[tipo] = min(0.97, bruto * peso_base)

    return scores


def _classificar_por_padrao(texto: str, nome_arquivo: str = "") -> Tuple[str, float]:
    """Classificação determinística multicamada: Regex -> Fuzzy OCR -> Frente/Verso -> Resgate 180°."""
    texto_norm = _normalizar(texto)
    scores = _pontuar_catalogo(texto_norm, usar_fuzzy=True)

    # Se não pontuou na orientação normal, testar se é texto legado salvo a 180°
    if not scores and len(texto_norm) >= 12:
        texto_180 = _decodificar_sinais_180(texto)
        scores_180 = _pontuar_catalogo(texto_180, usar_fuzzy=True, limiar_fuzzy=78.0)
        if scores_180:
            melhor_180 = max(scores_180, key=scores_180.get)
            return (melhor_180, round(min(scores_180[melhor_180] * 0.90, 0.88), 3))

    if not scores:
        pista = _pista_por_nome_arquivo(nome_arquivo)
        if pista:
            return pista
        return ("outros", 0.30)

    tipo_melhor = max(scores, key=scores.get)
    confianca = round(min(scores[tipo_melhor], 0.96), 3)
    return (tipo_melhor, confianca)


def _classificar_por_ia(texto: str) -> Tuple[str, float]:
    """Classificação complementar via roteador local-first quando o padrão é ambíguo."""
    texto_resumido = texto[:1400] if len(texto) > 1400 else texto
    tipos_validos = list(CATALOGO_TIPOS.keys()) + ["outros"]
    lista_str = ", ".join(tipos_validos)

    prompt = (
        "Classifique o texto OCR abaixo em EXATAMENTE UM dos tipos da lista.\n"
        "Atenção: cabeçalhos como 'República Federativa do Brasil' aparecem em RG, CNH e Certidões — "
        "NÃO classifique como diploma a menos que seja realmente um diploma universitário.\n\n"
        f"TIPOS VÁLIDOS: {lista_str}\n\n"
        f"TEXTO OCR:\n{texto_resumido}\n\n"
        'Responda APENAS JSON válido no formato: {"tipo": "nome_exato_da_lista", "confianca": 0.85}'
    )

    try:
        from .llm_router import completar
        resp = completar(
            prompt=prompt,
            sensivel=True,
            etapa="classificacao_ia",
            max_tokens=120,
            temperatura=0.0,
        )
        if not resp or resp.status != "ok" or not resp.texto:
            return ("desconhecido", 0.2)

        inicio = resp.texto.find("{")
        fim = resp.texto.rfind("}")
        if inicio != -1 and fim > inicio:
            resultado = json.loads(resp.texto[inicio: fim + 1])
            tipo = str(resultado.get("tipo", "outros")).strip().lower()
            confianca = float(resultado.get("confianca", 0.5))
            if tipo in MAPA_MACRO_CATEGORIAS:
                return (tipo, min(max(confianca, 0.0), 0.95))
    except Exception:
        pass

    return ("desconhecido", 0.2)


MAPA_MACRO_CATEGORIAS: Dict[str, str] = {
    # Identificação Civil / Pessoal
    "rg / identidade": "Identificação / Civil",
    "cnh": "Identificação / Civil",
    "cpf / comprovante cadastral": "Identificação / Civil",
    "certidão de nascimento": "Identificação / Civil",
    "certidão de casamento": "Identificação / Civil",
    "certidão de óbito": "Identificação / Civil",
    "título de eleitor": "Identificação / Civil",
    "certidão / registro cartorial": "Identificação / Civil",

    # Acadêmico / Escolar
    "histórico escolar": "Acadêmico / Escolar",
    "declaração de matrícula": "Acadêmico / Escolar",
    "boletim": "Acadêmico / Escolar",
    "boletim/notas": "Acadêmico / Escolar",
    "certificado de conclusão": "Acadêmico / Escolar",
    "diploma": "Acadêmico / Escolar",
    "declaração de frequência": "Acadêmico / Escolar",
    "ata de resultados": "Acadêmico / Escolar",
    "requerimento acadêmico": "Acadêmico / Escolar",
    "atividade / avaliação acadêmica": "Acadêmico / Escolar",
    "trabalho acadêmico / tcc": "Acadêmico / Escolar",
    "artigo": "Acadêmico / Escolar",
    "livro": "Acadêmico / Escolar",

    # Administrativo / Público
    "guia / taxa municipal": "Administrativo / Público",
    "ofício / portaria": "Administrativo / Público",
    "declaração / procuração": "Administrativo / Público",
    "relatório": "Administrativo / Geral",
    "formulário": "Administrativo / Geral",

    # Saúde
    "cartão sus / saúde": "Saúde / Médico",
    "atestado / laudo médico": "Saúde / Médico",

    # Financeiro / Fiscal
    "fatura": "Financeiro / Fiscal",
    "nota fiscal": "Financeiro / Fiscal",
    "boleto / comprovante": "Financeiro / Fiscal",
    "recibo": "Financeiro / Fiscal",

    # Jurídico / Legal
    "contrato": "Jurídico / Legal",
    "autorização": "Jurídico / Legal",

    # Recursos Humanos
    "currículo": "Recursos Humanos",
    "holerite / trabalhista": "Recursos Humanos",

    # Outros / Não reconhecido
    "documento não reconhecido": "Fora de Escopo / Não Reconhecido",
    "outros": "Administrativo / Geral",
    "desconhecido": "Administrativo / Geral",
}


def obter_macro_categoria(tipo: str) -> str:
    """Retorna a macro-categoria padronizada para um tipo de documento."""
    if not tipo:
        return "Administrativo / Geral"
    tipo_norm = tipo.strip().lower()
    return MAPA_MACRO_CATEGORIAS.get(tipo_norm, "Administrativo / Geral")


def obter_icone_tipo(tipo_documento: str) -> str:
    """Retorna sigla textual limpa sem emojis para cada tipo."""
    siglas = {
        "rg / identidade": "[RG]",
        "cnh": "[CNH]",
        "cpf / comprovante cadastral": "[CPF]",
        "certidão de nascimento": "[NASC]",
        "certidão de casamento": "[CASAM]",
        "certidão de óbito": "[OBITO]",
        "título de eleitor": "[ELEIT]",
        "certidão / registro cartorial": "[CART]",
        "histórico escolar": "[HIST]",
        "declaração de matrícula": "[MATR]",
        "boletim": "[BOLETIM]",
        "certificado de conclusão": "[CERT]",
        "diploma": "[DIPLOMA]",
        "declaração de frequência": "[FREQ]",
        "ata de resultados": "[ATA]",
        "requerimento acadêmico": "[REQ]",
        "atividade / avaliação acadêmica": "[AVAL]",
        "trabalho acadêmico / tcc": "[TCC]",
        "artigo": "[ARTIGO]",
        "livro": "[LIVRO]",
        "guia / taxa municipal": "[GUIA]",
        "ofício / portaria": "[OFICIO]",
        "declaração / procuração": "[DECL]",
        "cartão sus / saúde": "[SUS]",
        "atestado / laudo médico": "[MED]",
        "fatura": "[NF]",
        "boleto / comprovante": "[COMP]",
        "recibo": "[RECIBO]",
        "contrato": "[CONTR]",
        "autorização": "[AUT]",
        "currículo": "[CV]",
        "holerite / trabalhista": "[RH]",
        "relatório": "[REL]",
        "formulário": "[FORM]",
        "documento não reconhecido": "[NAO_REC]",
        "outros": "[DOC]",
        "desconhecido": "[?]",
    }
    return siglas.get((tipo_documento or "").lower(), "[DOC]")


def formatar_resultado_classificacao(
    tipo: str,
    confianca: float,
    nome_arquivo: str = ""
) -> str:
    """Formata resultado legível para exibição."""
    icone = obter_icone_tipo(tipo)
    confianca_pct = int(confianca * 100)
    barra_tamanho = 10
    barra_preenchida = int(confianca * barra_tamanho)
    barra = "█" * barra_preenchida + "░" * (barra_tamanho - barra_preenchida)

    resultado = f"{icone} Tipo: {tipo.title()}\n"
    resultado += f"Confiança: [{barra}] {confianca_pct}%"
    if nome_arquivo:
        resultado = f"{nome_arquivo}\n" + resultado
    return resultado
