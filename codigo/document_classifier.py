"""
Classificador inteligente de documentos usando Ollama local.

Análise de conteúdo OCR para detectar tipo de documento automaticamente.
SEM dependência de APIs externas (Groq, etc).

Tipos detectáveis:
  - Relatório
  - Contrato
  - Fatura/Invoice
  - Recibo
  - Currículo
  - Artigo/Pesquisa
  - Livro
  - Formulário
  - Autorização/Certificado
  - Outros
"""
import re
from typing import Tuple, Optional, Dict
from .ai_deepseek import run_completion_com_historico


def classificar_documento(
    texto: str,
    nome_arquivo: str = "",
    usar_ia_local: bool = True
) -> Tuple[str, float]:
    """
    Classifica um documento baseado em conteúdo e análise de padrões.
    
    Args:
        texto: Texto extraído via OCR
        nome_arquivo: Nome do arquivo original (para referência)
        usar_ia_local: Se True, usa Ollama; se False, análise por padrões
        
    Returns:
        (tipo_documento: str, confiança: float 0.0-1.0)
    """
    if not texto or not texto.strip():
        return ("desconhecido", 0.0)
    
    # Primeiramente: análise por padrões (fast, sem IA)
    tipo_padrao, confianca_padrao = _classificar_por_padrao(texto, nome_arquivo)
    
    # Se padrao é muito claro (confiança > 0.8), usar direto
    if confianca_padrao > 0.8 and not usar_ia_local:
        return (tipo_padrao, confianca_padrao)
    
    # Senão: usar Ollama para análise mais profunda
    if usar_ia_local:
        tipo_ia, confianca_ia = _classificar_por_ia(texto)
        
        # Combinar resultados: preferir confiança mais alta
        if confianca_ia > confianca_padrao:
            return (tipo_ia, confianca_ia)
    
    return (tipo_padrao, confianca_padrao)


def _classificar_por_padrao(texto: str, nome_arquivo: str = "") -> Tuple[str, float]:
    """
    Classificação rápida por padrões de palavras-chave e referências.
    
    Returns:
        (tipo: str, confiança: float)
    """
    texto_lower = texto.lower()
    
    # Padrões para cada tipo de documento
    padroes = {
        "relatório": {
            "keywords": [
                r"relatório", r"report", r"análise", r"analysis",
                r"conclusões", r"conclusions", r"metodologia", r"methodology",
                r"resumo executivo", r"executive summary"
            ],
            "peso": 1.0
        },
        "contrato": {
            "keywords": [
                r"contrato", r"agreement", r"cláusula", r"clause",
                r"partes contratantes", r"hereby agree", r"termo de",
                r"condições", r"conditions", r"responsabilidades", r"obligations"
            ],
            "peso": 0.95
        },
        "fatura": {
            "keywords": [
                r"fatura", r"invoice", r"nota fiscal", r"nf-e",
                r"valor total", r"total amount", r"cnpj", r"cpf",
                r"descrição produto", r"quantidade", r"unitário",
                r"data de emissão", r"data da emissão"
            ],
            "peso": 0.9
        },
        "recibo": {
            "keywords": [
                r"recibo", r"receipt", r"comprovante", r"proof",
                r"recebi", r"received", r"data", r"assinado",
                r"referente a", r"serviço prestado", r"pagamento",
                r"recebemos"
            ],
            "peso": 0.85
        },
        "currículo": {
            "keywords": [
                r"curriculum", r"currículo", r"cv", r"experiência profissional",
                r"formação acadêmica", r"academic background", r"education",
                r"habilidades", r"skills", r"objetivo profissional",
                r"dados pessoais", r"personal data", r"telefone", r"email"
            ],
            "peso": 0.88
        },
        "artigo": {
            "keywords": [
                r"abstract", r"resumo", r"introdução", r"introduction",
                r"metodologia", r"método", r"resultados", r"results",
                r"discussão", r"discussion", r"referências", r"references",
                r"palavras-chave", r"keywords", r"doi", r"issn"
            ],
            "peso": 0.9
        },
        "livro": {
            "keywords": [
                r"capítulo", r"chapter", r"prólogo", r"epilogue",
                r"índice", r"table of contents", r"prefácio", r"preface",
                r"edição", r"edition", r"editora", r"publisher",
                r"isbn", r"páginas", r"pages", r"título"
            ],
            "peso": 0.87
        },
        "formulário": {
            "keywords": [
                r"formulário", r"form", r"preenchimento", r"preencha",
                r"campo", r"signature", r"assinatura", r"data",
                r"sim\s*\(\s*\)\s*não", r"yes\s*\(\s*\)\s*no",
                r"caixa de seleção", r"checkbox", r"___+",  # linhas para preenchimento
                r"solicitante", r"requerente", r"requester"
            ],
            "peso": 0.86
        },
        "autorização": {
            "keywords": [
                r"autorização", r"authorization", r"certificado", r"certificate",
                r"licença", r"license", r"permissão", r"permission",
                r"aprovado", r"approved", r"validade", r"validity",
                r"válido até", r"valid until", r"emissor", r"issuer"
            ],
            "peso": 0.84
        },
        "histórico escolar": {
            "keywords": [
                r"hist[óo]rico\s+escolar", r"hist[óo]rico\s+acad[êe]mico",
                r"grade\s+curricular", r"coeficiente\s+de\s+rendimento",
                r"unidades?\s+curriculares?", r"componentes?\s+curriculares?",
                r"integraliza[çc][ãa]o"
            ],
            "peso": 0.98
        },
        "declaração de matrícula": {
            "keywords": [
                r"declara[çc][ãa]o\s+de\s+matr[íi]cula", r"atestado\s+de\s+matr[íi]cula",
                r"comprovante\s+de\s+matr[íi]cula", r"regularmente\s+matriculado",
                r"v[íi]nculo\s+acad[êe]mico"
            ],
            "peso": 0.96
        },
        "boletim": {
            "keywords": [
                r"boletim\s+escolar", r"boletim\s+de\s+notas",
                r"quadro\s+de\s+notas", r"m[ée]dia\s+final",
                r"aproveitamento\s+escolar", r"rendimento\s+escolar"
            ],
            "peso": 0.95
        },
        "certificado de conclusão": {
            "keywords": [
                r"certificado\s+de\s+conclus[ãa]o", r"certificamos\s+que",
                r"concluiu\s+o\s+curso", r"conclus[ãa]o\s+de\s+curso",
                r"outorga\s+de\s+grau"
            ],
            "peso": 0.95
        },
        "diploma": {
            "keywords": [
                r"diploma", r"rep[úu]blica\s+federativa\s+do\s+brasil",
                r"minist[ée]rio\s+da\s+educa[çc][ãa]o", r"conferir\s+o\s+grau"
            ],
            "peso": 0.95
        },
        "declaração de frequência": {
            "keywords": [
                r"declara[çc][ãa]o\s+de\s+frequ[êe]ncia", r"atestado\s+de\s+frequ[êe]ncia",
                r"frequ[êe]ncia\s+escolar", r"assiduidade"
            ],
            "peso": 0.94
        },
        "ata de resultados": {
            "keywords": [
                r"ata\s+de\s+resultados", r"ata\s+final",
                r"conselho\s+de\s+classe", r"reuni[ãa]o\s+de\s+avalia[çc][ãa]o"
            ],
            "peso": 0.94
        },
        "requerimento acadêmico": {
            "keywords": [
                r"requerimento\s+acad[êe]mico", r"solicita[çc][ãa]o\s+de\s+matr[íi]cula",
                r"aproveitamento\s+de\s+estudos", r"trancamento\s+de\s+matr[íi]cula"
            ],
            "peso": 0.93
        }
    }
    
    # Contar matches por tipo
    scores = {}
    for tipo, config in padroes.items():
        matches = 0
        for keyword in config["keywords"]:
            if re.search(keyword, texto_lower):
                matches += 1
        
        if matches > 0:
            # Score = (matches encontrados) * peso
            scores[tipo] = (matches / len(config["keywords"])) * config["peso"]
    
    # Se nenhum padrão encontrado
    if not scores:
        # Heurística final: procurar extensão do arquivo
        if nome_arquivo:
            ext = nome_arquivo.split('.')[-1].lower()
            if ext in ['pdf', 'docx', 'doc']:
                return ("documento", 0.5)
        return ("outros", 0.3)
    
    # Retornar tipo com maior score
    tipo_melhor = max(scores, key=scores.get)
    confianca = min(scores[tipo_melhor], 0.95)  # Cap em 0.95 para deixar room for IA
    
    return (tipo_melhor, confianca)


def _classificar_por_ia(texto: str) -> Tuple[str, float]:
    """
    Classificação usando Ollama local (LLM).
    
    Envia análise profunda ao modelo local.
    Retorna categorização mais precisa e confiança.
    """
    # Limitar tamanho do texto enviado (economizar tokens)
    texto_resumido = texto[:1000] if len(texto) > 1000 else texto
    
    prompt = f"""Você é um classificador de documentos. Analise o texto abaixo e determine o tipo de documento.

TEXTO:
{texto_resumido}

TIPOS POSSÍVEIS:
1. Relatório (análises, estudos, conclusions)
2. Contrato (agreements, legal terms)
3. Fatura (invoices, nota fiscal)
4. Recibo (receipts, comprovantes)
5. Currículo (resume, cv)
6. Artigo (research papers, academic)
7. Livro (chapters, books)
8. Formulário (forms, surveys)
9. Autorização (certificates, licenses)
10. Outros

RESPONDA EXATAMENTE neste formato JSON (sem markdown):
{{"tipo": "nome_tipo", "confianca": 0.75, "motivo": "breve razão"}}

Confiança: 0.0-1.0 (1.0 = 100% seguro)"""

    try:
        # Usar IA local (DeepSeek ou Ollama)
        resposta = run_completion_com_historico(
            prompt=prompt,
            sessao_id="doc_classifier",
            max_tokens_resposta=200
        )
        
        if not resposta:
            return ("desconhecido", 0.3)
        
        # Parse JSON response
        import json
        try:
            resultado = json.loads(resposta)
            tipo = resultado.get("tipo", "outros").lower()
            confianca = float(resultado.get("confianca", 0.5))
            
            return (tipo, min(confianca, 1.0))
        except json.JSONDecodeError:
            # Fallback se JSON malformado
            return ("desconhecido", 0.2)
    
    except Exception as e:
        print(f"⚠️ Erro na classificação por IA: {e}")
        return ("desconhecido", 0.2)


MAPA_MACRO_CATEGORIAS: Dict[str, str] = {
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
    "artigo": "Acadêmico / Escolar",
    "livro": "Acadêmico / Escolar",

    # Financeiro / Fiscal
    "fatura": "Financeiro / Fiscal",
    "recibo": "Financeiro / Fiscal",
    "nota fiscal": "Financeiro / Fiscal",

    # Jurídico / Legal
    "contrato": "Jurídico / Legal",
    "autorização": "Jurídico / Legal",

    # Recursos Humanos
    "currículo": "Recursos Humanos",

    # Administrativo / Geral
    "relatório": "Administrativo / Geral",
    "formulário": "Administrativo / Geral",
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
    """Retorna emoji apropriado para cada tipo."""
    iconos = {
        "relatório": "📊",
        "contrato": "📋",
        "fatura": "💰",
        "recibo": "🧾",
        "currículo": "👤",
        "artigo": "📄",
        "livro": "📚",
        "formulário": "✍️",
        "autorização": "✅",
        "histórico escolar": "📜",
        "declaração de matrícula": "🎓",
        "boletim": "📋",
        "certificado de conclusão": "🎖️",
        "diploma": "🏆",
        "declaração de frequência": "📅",
        "ata de resultados": "📑",
        "requerimento acadêmico": "📝",
        "outros": "📁",
        "desconhecido": "❓"
    }
    return iconos.get(tipo_documento.lower(), "📁")


def formatar_resultado_classificacao(
    tipo: str,
    confianca: float,
    nome_arquivo: str = ""
) -> str:
    """Formata resultado legível para exibição."""
    icone = obter_icone_tipo(tipo)
    confianca_pct = int(confianca * 100)
    
    # Barra visual de confiança
    barra_tamanho = 10
    barra_preenchida = int(confianca * barra_tamanho)
    barra = "█" * barra_preenchida + "░" * (barra_tamanho - barra_preenchida)
    
    resultado = f"{icone} Tipo: {tipo.title()}\n"
    resultado += f"Confiança: [{barra}] {confianca_pct}%"
    
    if nome_arquivo:
        resultado = f"{nome_arquivo}\n" + resultado
    
    return resultado
