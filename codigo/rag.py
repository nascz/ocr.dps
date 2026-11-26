"""
Módulo Central de RAG (Retrieval-Augmented Generation).

Responsável por:
1. Indexação de documentos: chunking -> geração de embeddings -> banco SQLite + índice vetorial FAISS/NumPy.
2. Busca semântica vetorial com metadados e filtros por tipo/categoria.
3. Geração de resposta fundamentada com citações de fonte [arquivo, p.N] e histórico.
"""

from dataclasses import dataclass, field
import logging
import os
import sqlite3
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

from .chunker import Chunk, dividir
from .database import Database
from .embeddings import embed_textos, obter_status_embedding
from .rag_llm import chamar_llm, registrar_seguro, obter_config_valor
from .vectorstore import VectorStore

logger = logging.getLogger(__name__)


@dataclass
class Trecho:
    chunk_id: int
    doc_id: int
    nome_arquivo: str
    pagina: Optional[int]
    conteudo: str
    score: float
    tipo: str = "genérico"
    categoria: str = "Administrativo / Geral"
    ordem: int = 0


@dataclass
class RespostaRAG:
    texto: str
    fontes: List[Trecho] = field(default_factory=list)
    provedor: str = "nenhum"
    modelo: str = ""
    latencia_ms: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0
    degradado: bool = False


_VECTORSTORES_CACHE: Dict[str, VectorStore] = {}


def obter_vectorstore(modelo_nome: str, dim: int, db_path: Optional[str] = None) -> VectorStore:
    """Retorna instância em cache do VectorStore para o modelo e dimensão."""
    chave = f"{modelo_nome}_{dim}_{db_path}"
    if chave not in _VECTORSTORES_CACHE:
        _VECTORSTORES_CACHE[chave] = VectorStore(
            modelo_embedding=modelo_nome,
            dim=dim,
            db_path=db_path
        )
    return _VECTORSTORES_CACHE[chave]


def indexar_documento(doc_id: int, db_path: Optional[str] = None) -> Dict[str, Any]:
    """
    Executa pipeline de indexação para um documento:
    1. Lê texto_extraido do banco
    2. Divide em chunks semânticos com overlap e páginas
    3. Gera embeddings em lote
    4. Salva chunks no banco SQLite e atualiza o índice vetorial
    """
    t0 = time.perf_counter()
    db = Database(db_path)
    doc = db.obter_documento(doc_id)
    if not doc or not doc.get("texto"):
        return {"doc_id": doc_id, "chunks_criados": 0, "status": "sem_texto"}

    texto = doc["texto"]
    nome_arquivo = doc.get("nome_arquivo", f"doc_{doc_id}")

    # Parâmetros de chunking configuráveis
    tamanho_chunk = int(obter_config_valor("chunk_tamanho", 400))
    overlap_chunk = float(obter_config_valor("chunk_overlap", 0.15))

    chunks = dividir(texto, tamanho=tamanho_chunk, overlap=overlap_chunk)
    if not chunks:
        return {"doc_id": doc_id, "chunks_criados": 0, "status": "texto_vazio"}

    # Remover chunks anteriores deste documento no banco e no índice
    db.remover_chunks_documento(doc_id)

    # Obter texto_id
    conn = sqlite3.connect(db.db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM textos_extraidos WHERE documento_id = ?", (doc_id,))
    row_t = cursor.fetchone()
    conn.close()
    if not row_t:
        return {"doc_id": doc_id, "chunks_criados": 0, "status": "texto_id_nao_encontrado"}
    texto_id = row_t[0]

    # Gerar embeddings em lote
    textos_chunks = [c.texto for c in chunks]
    lote = embed_textos(textos_chunks)

    # Preparar dados para o banco
    chunks_dados = []
    for i, c in enumerate(chunks):
        vetor_i = lote.vetores[i]
        chunks_dados.append({
            "conteudo": c.texto,
            "ordem": c.ordem,
            "inicio_char": c.inicio_char,
            "fim_char": c.fim_char,
            "embedding": vetor_i,
            "modelo_embedding": lote.modelo,
            "dim": lote.dim,
            "pagina": c.pagina
        })

    # Inserir no SQLite
    ids_chunks = db.salvar_chunks(texto_id, chunks_dados)

    # Atualizar VectorStore
    vs = obter_vectorstore(lote.modelo, lote.dim, db_path=db.db_path)
    vs.adicionar(ids_chunks, lote.vetores)
    vs.salvar()

    tempo_total = (time.perf_counter() - t0) * 1000.0
    registrar_seguro(
        etapa="rag_indexar_doc",
        provedor=lote.modelo,
        doc_id=doc_id,
        latencia_ms=tempo_total,
        tokens_in=len(chunks),
        status="ok"
    )

    logger.info(f"Documento {doc_id} ('{nome_arquivo}') indexado: {len(chunks)} chunks em {tempo_total:.1f}ms.")
    return {
        "doc_id": doc_id,
        "nome_arquivo": nome_arquivo,
        "chunks_criados": len(chunks),
        "modelo": lote.modelo,
        "latencia_ms": tempo_total,
        "status": "ok"
    }


def indexar_pendentes(
    callback_progresso: Optional[Callable[[int, int, str], None]] = None,
    db_path: Optional[str] = None
) -> Dict[str, Any]:
    """
    Identifica documentos no banco que não possuem chunks indexados (ou estão desatualizados)
    e executa indexação completa com progresso.
    """
    db = Database(db_path)
    conn = sqlite3.connect(db.db_path)
    cursor = conn.cursor()

    # Documentos que possuem texto extraído mas não possuem nenhum registro em chunks
    cursor.execute('''
        SELECT d.id, d.nome_arquivo
        FROM documentos d
        JOIN textos_extraidos t ON d.id = t.documento_id
        WHERE t.id NOT IN (SELECT DISTINCT texto_id FROM chunks)
        ORDER BY d.id ASC
    ''')
    pendentes = cursor.fetchall()
    conn.close()

    total = len(pendentes)
    sucessos = 0
    total_chunks = 0

    for i, (doc_id, nome_arq) in enumerate(pendentes, start=1):
        if callback_progresso:
            try:
                callback_progresso(i, total, f"Indexando '{nome_arq}' ({i}/{total})...")
            except Exception:
                pass

        try:
            res = indexar_documento(doc_id, db_path=db_path)
            if res.get("status") == "ok":
                sucessos += 1
                total_chunks += res.get("chunks_criados", 0)
        except Exception as e:
            logger.warning(f"Erro ao indexar doc {doc_id} ({nome_arq}): {e}")

    return {
        "total_pendentes": total,
        "indexados": sucessos,
        "total_chunks": total_chunks
    }


_STOPWORDS_BUSCA = {
    "que", "qual", "quais", "como", "onde", "quem", "sobre", "para", "com",
    "uma", "uns", "umas", "dos", "das", "nos", "nas", "por", "nao", "sim",
    "esta", "este", "isso", "isto", "esse", "essa", "esses", "essas", "voce",
    "meu", "minha", "documento", "documentos", "arquivo", "arquivos", "texto",
    "escrito", "diz", "fala", "tem", "pode", "dizer", "sabe", "conteudo",
    "mostrar", "ola", "oi", "bom", "boa", "dia", "tarde", "noite", "algum",
    "alguma", "alguns", "algumas", "novidade", "novidades", "tudo", "bem",
    "consegue", "conseguir", "interpretar", "erros", "erro", "semantica",
    "mais", "importante", "importnte", "tivesse", "tivese", "informado",
    "infarmado", "certo", "certa", "tinha", "dado", "nome", "seria", "foi",
    "sao", "estao", "entre", "pelo", "pela", "dele", "dela", "nele", "nela",
}


def _norm_busca(s: str) -> str:
    import unicodedata
    nfkd = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in nfkd if not unicodedata.combining(c)).lower()


def _limpar_stem_arquivo(nome: str) -> str:
    """Remove extensões e sufixos gerados (_texto, _traduzido_pt) para comparar nomes de arquivo."""
    import re
    base = _norm_busca(os.path.basename(nome or ""))
    base = re.sub(r"\.(jpg|jpeg|png|pdf|txt|bmp|tiff|webp)$", "", base)
    base = re.sub(r"_(texto|traduzido_pt|traduzido)$", "", base)
    return base.strip()


def extrair_termos_relevantes(consulta: str) -> List[str]:
    """Extrai termos informativos da consulta ignorando saudações e palavras vazias."""
    import re
    c_norm = _norm_busca(consulta)
    # Remove sufixo _texto colado em nomes de arquivo citados pelo usuário
    c_norm = re.sub(r"_texto\b", "", c_norm)
    brutos = re.findall(r"[a-z0-9]{3,}", c_norm)
    vistos = set()
    termos = []
    for t in brutos:
        if t not in _STOPWORDS_BUSCA and t not in vistos:
            vistos.add(t)
            termos.append(t)
    return termos


def eh_conversa_casual(consulta: str) -> bool:
    """Retorna True se a mensagem for apenas saudação/conversa sem termos de busca."""
    return len(extrair_termos_relevantes(consulta)) == 0


def _buscar_lexical_e_arquivo(
    consulta: str,
    k: int = 5,
    filtros: Optional[Dict[str, Any]] = None,
    db_path: Optional[str] = None
) -> List[Trecho]:
    """Busca híbrida lexical com resolução exata de arquivo, ponderação IDF e fuzzy OCR."""
    import math
    import re

    try:
        from rapidfuzz import fuzz
    except ImportError:
        fuzz = None

    consulta_norm = _norm_busca(consulta)
    consulta_sem_sufixo = re.sub(r"_texto\b", "", consulta_norm)
    termos = extrair_termos_relevantes(consulta)
    if not termos:
        return []

    db = Database(db_path)
    conn = sqlite3.connect(db.db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    cursor.execute('''
        SELECT c.id as chunk_id, c.conteudo, c.ordem, c.pagina,
               t.documento_id, d.nome_arquivo, d.tipo, d.categoria_padrao
        FROM chunks c
        JOIN textos_extraidos t ON c.texto_id = t.id
        JOIN documentos d ON t.documento_id = d.id
        ORDER BY c.id DESC
    ''')
    rows = cursor.fetchall()

    # Também buscar textos_extraidos que não possuem chunks
    cursor.execute('''
        SELECT t.id as texto_id, t.texto, t.documento_id, d.nome_arquivo, d.tipo, d.categoria_padrao
        FROM textos_extraidos t
        JOIN documentos d ON t.documento_id = d.id
        WHERE t.id NOT IN (SELECT DISTINCT texto_id FROM chunks)
        ORDER BY t.id DESC
    ''')
    rows_sem_chunk = cursor.fetchall()
    conn.close()

    registros = []
    for r in rows:
        registros.append({
            "chunk_id": int(r["chunk_id"]),
            "doc_id": r["documento_id"],
            "nome_arquivo": r["nome_arquivo"] or "",
            "pagina": r["pagina"],
            "conteudo": r["conteudo"] or "",
            "tipo": r["tipo"] or "genérico",
            "categoria": r["categoria_padrao"] or "Administrativo / Geral",
            "ordem": r["ordem"] or 0,
        })
    for r in rows_sem_chunk:
        registros.append({
            "chunk_id": -int(r["texto_id"]),
            "doc_id": r["documento_id"],
            "nome_arquivo": r["nome_arquivo"] or "",
            "pagina": 1,
            "conteudo": (r["texto"] or "")[:1200],
            "tipo": r["tipo"] or "genérico",
            "categoria": r["categoria_padrao"] or "Administrativo / Geral",
            "ordem": 0,
        })

    if not registros:
        return []

    # Pré-normalizar registros e calcular DF (document frequency) para IDF real
    n_total = len(registros)
    df: Dict[str, int] = {t: 0 for t in termos}
    prep = []
    for reg in registros:
        if filtros:
            if filtros.get("tipo") and filtros["tipo"].lower() != "todos":
                if reg["tipo"].lower() != filtros["tipo"].lower():
                    continue
            if filtros.get("categoria") and filtros["categoria"].lower() != "todas":
                if reg["categoria"].lower() != filtros["categoria"].lower():
                    continue
            if filtros.get("doc_id") and reg["doc_id"] != filtros["doc_id"]:
                continue

        stem = _limpar_stem_arquivo(reg["nome_arquivo"])
        c_norm = _norm_busca(reg["conteudo"])
        for t in termos:
            if t in c_norm or t in stem:
                df[t] += 1
        prep.append((reg, stem, c_norm))

    if not prep:
        return []

    idf: Dict[str, float] = {
        t: math.log((n_total + 1.0) / (df[t] + 1.0)) + 1.0
        for t in termos
    }
    soma_idf_max = sum(idf.values()) or 1.0
    termos_fuzzy = [t for t in termos if len(t) >= 5 and t.isalpha()]

    candidatos: List[Trecho] = []
    for reg, stem, c_norm in prep:
        pontos = 0.0
        match_arquivo_exato = bool(len(stem) >= 4 and stem in consulta_sem_sufixo)
        if match_arquivo_exato:
            pontos += soma_idf_max * 2.5

        for t in termos:
            peso = idf[t]
            if t in stem:
                pontos += peso * 1.8
            elif t in c_norm:
                pontos += peso
            elif fuzz is not None and t in termos_fuzzy and len(c_norm) >= 5:
                # Tolerância a erros de OCR (ex.: 'ludgero' vs '1udugerto')
                sim = fuzz.partial_ratio(t, c_norm)
                if sim >= 76.0:
                    pontos += peso * ((sim / 100.0) * 0.85)

        if pontos > 0:
            # Penalização leve de tamanho para evitar que PDFs gigantes abafem documentos curtos
            fator_tam = 1.0 + 0.12 * min(len(c_norm) / 500.0, 3.0)
            score_norm = 0.99 if match_arquivo_exato else min(0.95, (pontos / soma_idf_max) / fator_tam)
            if score_norm >= 0.18:
                candidatos.append(Trecho(
                    chunk_id=reg["chunk_id"],
                    doc_id=reg["doc_id"],
                    nome_arquivo=reg["nome_arquivo"],
                    pagina=reg["pagina"],
                    conteudo=reg["conteudo"],
                    score=round(score_norm, 4),
                    tipo=reg["tipo"],
                    categoria=reg["categoria"],
                    ordem=reg["ordem"],
                ))

    candidatos.sort(key=lambda t: (t.score, -t.ordem), reverse=True)
    return candidatos[:k]


def buscar(
    consulta: str,
    k: int = 5,
    filtros: Optional[Dict[str, Any]] = None,
    db_path: Optional[str] = None
) -> List[Trecho]:
    """
    Busca híbrida (semântica vetorial no FAISS/VectorStore + correspondência lexical/arquivo)
    com enriquecimento de metadados e filtragem por tipo ou categoria.
    """
    if not consulta or not consulta.strip():
        return []

    t0 = time.perf_counter()
    trechos_vetoriais: List[Trecho] = []
    modelo_usado = "lexical"

    # 1. Busca semântica vetorial
    lote_q = embed_textos([consulta.strip()])
    if lote_q and lote_q.vetores:
        modelo_usado = lote_q.modelo
        vetor_q = lote_q.vetores[0]
        vs = obter_vectorstore(lote_q.modelo, lote_q.dim, db_path=db_path)
        if vs.total() == 0:
            try:
                vs.reconstruir_do_banco()
            except Exception:
                pass

        mult_k = 3 if filtros else 1
        limite_busca = min(max(k * mult_k, 10), max(vs.total(), 1))
        pares_id_score = vs.buscar(vetor_q, k=limite_busca) if vs.total() > 0 else []

        default_min = 0.05 if getattr(lote_q, "degradado", False) else 0.15
        score_minimo = float(obter_config_valor("rag_score_minimo", default_min))
        chunk_ids = [cid for cid, score in pares_id_score if score >= score_minimo]

        if chunk_ids:
            score_por_id = dict(pares_id_score)
            db = Database(db_path)
            conn = sqlite3.connect(db.db_path)
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            placeholders = ",".join("?" for _ in chunk_ids)
            cursor.execute(f'''
                SELECT c.id as chunk_id, c.conteudo, c.ordem, c.pagina,
                       t.documento_id, d.nome_arquivo, d.tipo, d.categoria_padrao
                FROM chunks c
                JOIN textos_extraidos t ON c.texto_id = t.id
                JOIN documentos d ON t.documento_id = d.id
                WHERE c.id IN ({placeholders})
            ''', chunk_ids)
            rows = cursor.fetchall()
            conn.close()

            for r in rows:
                cid = r["chunk_id"]
                tipo_doc = r["tipo"] or "genérico"
                cat_doc = r["categoria_padrao"] or "Administrativo / Geral"

                if filtros:
                    if "tipo" in filtros and filtros["tipo"] and filtros["tipo"].lower() != "todos":
                        if tipo_doc.lower() != filtros["tipo"].lower():
                            continue
                    if "categoria" in filtros and filtros["categoria"] and filtros["categoria"].lower() != "todas":
                        if cat_doc.lower() != filtros["categoria"].lower():
                            continue
                    if "doc_id" in filtros and filtros["doc_id"]:
                        if r["documento_id"] != filtros["doc_id"]:
                            continue

                trechos_vetoriais.append(Trecho(
                    chunk_id=cid,
                    doc_id=r["documento_id"],
                    nome_arquivo=r["nome_arquivo"],
                    pagina=r["pagina"],
                    conteudo=r["conteudo"],
                    score=score_por_id.get(cid, 0.0),
                    tipo=tipo_doc,
                    categoria=cat_doc,
                    ordem=r["ordem"]
                ))

    # 2. Busca lexical / por nome de arquivo (garante encontrar conteúdo mesmo entre modelos distintos)
    trechos_lex = _buscar_lexical_e_arquivo(consulta, k=k, filtros=filtros, db_path=db_path)

    # 3. Combinar sem duplicar chunk_id, priorizando maior score
    combinados: Dict[int, Trecho] = {}
    for t in trechos_lex + trechos_vetoriais:
        atual = combinados.get(t.chunk_id)
        if atual is None or t.score > atual.score:
            combinados[t.chunk_id] = t

    trechos = sorted(combinados.values(), key=lambda t: t.score, reverse=True)
    resultados = trechos[:k]

    lat_busca = (time.perf_counter() - t0) * 1000.0
    registrar_seguro(
        etapa="rag_busca",
        provedor=modelo_usado,
        latencia_ms=lat_busca,
        tokens_in=len(consulta.split()),
        status="ok",
        extra={"k": k, "encontrados": len(resultados)}
    )
    return resultados


def responder(
    pergunta: str,
    historico: Optional[List[Dict[str, str]]] = None,
    k: int = 4,
    db_path: Optional[str] = None
) -> RespostaRAG:
    """
    Gera resposta fundamentada usando RAG:
    1. Recupera trechos mais relevantes via busca semântica
    2. Constrói system prompt rigoroso exigindo resposta apenas nos trechos e citação de fonte [arquivo, p.N]
    3. Incorpora histórico sem duplicar a pergunta atual
    4. Chama o LLM e retorna RespostaRAG estruturada
    """
    t0 = time.perf_counter()
    fontes = buscar(pergunta, k=k, db_path=db_path)

    # Se não houver fontes ou pontuação insuficiente
    if not fontes:
        lat = (time.perf_counter() - t0) * 1000.0
        return RespostaRAG(
            texto="Não foram encontradas informações relevantes nos documentos processados para responder a esta pergunta.",
            fontes=[],
            provedor="nenhum",
            latencia_ms=lat
        )

    # Formatar contexto documental com citações
    contexto_blocos = []
    for f in fontes:
        pag_str = f"p.{f.pagina}" if f.pagina is not None else "p.1"
        identificador = f"[{f.nome_arquivo}, {pag_str}]"
        contexto_blocos.append(f"{identificador}:\n{f.conteudo}")

    contexto_str = "\n\n---\n\n".join(contexto_blocos)

    system_prompt = (
        "Você é um assistente analítico de documentos do Sistema OCR da UNEMAT.\n"
        "DIRETRIZES OBRIGATÓRIAS:\n"
        "1. Baseie todos os dados factuais (nomes, datas, números, conteúdo) EXCLUSIVAMENTE nos trechos extraídos abaixo, "
        "citando sempre a fonte no formato [arquivo, p.N].\n"
        "2. Nunca invente informações externas que não constem nos trechos.\n"
        "3. Os trechos vêm de OCR e podem conter ruídos ou trocas de caracteres (ex.: '1UDUGERTO' em vez de 'LUDGERO', "
        "datas com dígito trocado como '26/63/1935' em vez de '26/03/1935'). Quando o usuário perguntar sobre o conteúdo "
        "ou pedir para interpretar erros de OCR/semântica, mostre o que está literal no texto extraído e explique a leitura/interpretação provável.\n"
        "4. Apenas se nenhum dos trechos abaixo tiver relação com a pergunta, responda: "
        "'Não encontrei essa informação nos documentos consultados.'\n\n"
        f"TRECHOS EXTRAÍDOS DOS DOCUMENTOS:\n{contexto_str}"
    )

    messages: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]

    # Adicionar histórico prévio (se houver, até 6 mensagens)
    if historico:
        for msg in historico[-6:]:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role in ("user", "assistant") and content.strip():
                # Evitar incluir pergunta se idêntica à atual
                if role == "user" and content.strip().lower() == pergunta.strip().lower():
                    continue
                messages.append({"role": role, "content": content})

    # Adicionar a pergunta atual uma vez só
    messages.append({"role": "user", "content": pergunta})

    # Chamar LLM
    doc_id_ref = fontes[0].doc_id if fontes else None
    texto_resposta, resposta_obj = chamar_llm(messages, doc_id=doc_id_ref, max_tokens=600)

    lat_total = (time.perf_counter() - t0) * 1000.0

    provedor = "desconhecido"
    modelo = ""
    tokens_in = 0
    tokens_out = 0

    if resposta_obj is not None:
        provedor = getattr(resposta_obj, "provedor", "llm_router")
        modelo = getattr(resposta_obj, "modelo", "")
        tokens_in = getattr(resposta_obj, "tokens_in", 0)
        tokens_out = getattr(resposta_obj, "tokens_out", 0)

    # Se LLM não estiver disponível, exibir os trechos encontrados amigavelmente
    if not texto_resposta:
        trechos_resumo = "\n\n".join([f"• [{f.nome_arquivo}, p.{f.pagina or 1}]: {f.conteudo[:180]}..." for f in fontes])
        texto_resposta = (
            "O modelo de linguagem não está disponível no momento para sintetizar a resposta.\n"
            f"Resultados encontrados na busca documental:\n\n{trechos_resumo}"
        )
        provedor = "busca_direta"

    registrar_seguro(
        etapa="rag_resposta",
        provedor=provedor,
        modelo=modelo,
        latencia_ms=lat_total,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        status="ok"
    )

    return RespostaRAG(
        texto=texto_resposta,
        fontes=fontes,
        provedor=provedor,
        modelo=modelo,
        latencia_ms=lat_total,
        tokens_in=tokens_in,
        tokens_out=tokens_out
    )
