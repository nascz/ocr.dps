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
import re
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

    # Gerar embeddings em lote (768d reais via Ollama local; se offline, mantém busca lexical sem poluir índice)
    textos_chunks = [c.texto for c in chunks]
    lote = embed_textos(textos_chunks)

    chunks_dados = []
    if lote and lote.vetores:
        modelo_idx = lote.modelo
        dim_idx = lote.dim
        for i, c in enumerate(chunks):
            chunks_dados.append({
                "conteudo": c.texto,
                "ordem": c.ordem,
                "inicio_char": c.inicio_char,
                "fim_char": c.fim_char,
                "embedding": lote.vetores[i],
                "modelo_embedding": modelo_idx,
                "dim": dim_idx,
                "pagina": c.pagina,
            })
        ids_chunks = db.salvar_chunks(texto_id, chunks_dados)
        vs = obter_vectorstore(modelo_idx, dim_idx, db_path=db.db_path)
        vs.adicionar(ids_chunks, lote.vetores)
        vs.salvar()
    else:
        modelo_idx = "pendente_ollama"
        dim_idx = 0
        for c in chunks:
            chunks_dados.append({
                "conteudo": c.texto,
                "ordem": c.ordem,
                "inicio_char": c.inicio_char,
                "fim_char": c.fim_char,
                "embedding": None,
                "modelo_embedding": modelo_idx,
                "dim": 0,
                "pagina": c.pagina,
            })
        db.salvar_chunks(texto_id, chunks_dados)

    tempo_total = (time.perf_counter() - t0) * 1000.0
    registrar_seguro(
        etapa="rag_indexar_doc",
        provedor=modelo_idx,
        doc_id=doc_id,
        latencia_ms=tempo_total,
        tokens_in=len(chunks),
        status="ok"
    )

    logger.info(f"Documento {doc_id} ('{nome_arquivo}') indexado: {len(chunks)} chunks ({modelo_idx}) em {tempo_total:.1f}ms.")
    return {
        "doc_id": doc_id,
        "nome_arquivo": nome_arquivo,
        "chunks_criados": len(chunks),
        "modelo": modelo_idx,
        "latencia_ms": tempo_total,
        "status": "ok"
    }


def migrar_chunks_legados(
    modelo_alvo: str = "nomic-embed-text",
    dim_alvo: int = 768,
    limite: Optional[int] = None,
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Reindexa documentos cujos chunks ainda estejam sem embedding ou com modelo legado (ex.: 384d)."""
    db = Database(db_path)
    conn = sqlite3.connect(db.db_path)
    cursor = conn.cursor()
    sql = '''
        SELECT DISTINCT t.documento_id
        FROM textos_extraidos t
        JOIN chunks c ON t.id = c.texto_id
        WHERE c.embedding IS NULL
           OR c.dim != ?
           OR c.modelo_embedding != ?
        ORDER BY t.documento_id ASC
    '''
    params: Tuple[Any, ...] = (int(dim_alvo), modelo_alvo)
    if limite is not None and limite > 0:
        sql += " LIMIT ?"
        params = (int(dim_alvo), modelo_alvo, int(limite))
    cursor.execute(sql, params)
    doc_ids = [int(r[0]) for r in cursor.fetchall()]
    conn.close()

    if not doc_ids:
        return {"pendentes": 0, "migrados": 0}

    migrados = 0
    for did in doc_ids:
        try:
            res = indexar_documento(did, db_path=db.db_path)
            if res.get("modelo") == modelo_alvo:
                migrados += 1
        except Exception as e:
            logger.debug("Falha ao migrar chunks legados do doc %s: %s", did, e)
    return {"pendentes": len(doc_ids), "migrados": migrados}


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
    "infarmado", "certo", "certa", "tinha", "dado", "dados", "nome", "seria",
    "foi", "sao", "estao", "entre", "pelo", "pela", "dele", "dela", "nele",
    "nela", "informacao", "informacoes", "armazenada", "armazenadas",
    "armazenado", "armazenados", "salva", "salvas", "salvo", "salvos",
    "consta", "constam", "registrado", "registrada", "registrados",
    "registradas", "arquivado", "arquivada", "arquivados", "arquivadas",
    "ainda", "gentileza", "poderia", "exemplo", "especifico", "especifica",
    "pessoa", "cruzar", "cruzamento", "relacionar", "trazer", "traga", "individual",
}


def _termo_presente(termo: str, texto_norm: str) -> bool:
    """Verifica presença do termo aceitando flexão simples de plural em português."""
    if not termo or not texto_norm:
        return False
    if termo in texto_norm:
        return True
    if len(termo) >= 5 and termo.endswith("oes"):
        if f"{termo[:-3]}ao" in texto_norm:
            return True
    if len(termo) >= 4 and termo.endswith("s"):
        if termo[:-1] in texto_norm:
            return True
    return False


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
        tipo_norm = _norm_busca(reg["tipo"])
        cat_norm = _norm_busca(reg["categoria"])
        c_norm = _norm_busca(reg["conteudo"])
        for t in termos:
            if _termo_presente(t, c_norm) or _termo_presente(t, stem) or _termo_presente(t, tipo_norm):
                df[t] += 1
        prep.append((reg, stem, tipo_norm, cat_norm, c_norm))

    if not prep:
        return []

    idf: Dict[str, float] = {
        t: math.log((n_total + 1.0) / (df[t] + 1.0)) + 1.0
        for t in termos
    }
    soma_idf_max = sum(idf.values()) or 1.0
    termos_fuzzy = [t for t in termos if len(t) >= 5 and t.isalpha()]

    candidatos: List[Trecho] = []
    for reg, stem, tipo_norm, cat_norm, c_norm in prep:
        pontos = 0.0
        match_arquivo_exato = bool(len(stem) >= 4 and stem in consulta_sem_sufixo)
        if match_arquivo_exato:
            pontos += soma_idf_max * 2.5

        for t in termos:
            peso = idf[t]
            if _termo_presente(t, stem):
                pontos += peso * 1.8
            elif _termo_presente(t, tipo_norm):
                pontos += peso * 1.35
            elif _termo_presente(t, c_norm):
                pontos += peso
            elif _termo_presente(t, cat_norm):
                pontos += peso * 0.65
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


def sincronizar_kie_pendentes(db_path: Optional[str] = None, limite: int = 120) -> int:
    """Gera extração KIE determinística (sem LLM) para documentos ainda sem registro em 'extracoes_kie'."""
    db = Database(db_path)
    try:
        from . import db_metricas
        from .kie import extrair_campos
        db_metricas.inicializar_db(db.db_path)
    except Exception:
        return 0

    conn = sqlite3.connect(db.db_path, timeout=5.0)
    conn.row_factory = sqlite3.Row
    try:
        pendentes = conn.execute(
            """
            SELECT d.id, d.tipo, t.texto
            FROM documentos d
            JOIN textos_extraidos t ON t.documento_id = d.id
            WHERE length(trim(COALESCE(t.texto, ''))) > 0
              AND d.id NOT IN (
                  SELECT DISTINCT doc_id FROM extracoes_kie WHERE doc_id IS NOT NULL
              )
            ORDER BY d.id DESC
            LIMIT ?
            """,
            (int(limite),),
        ).fetchall()
    except Exception:
        return 0
    finally:
        conn.close()

    processados = 0
    for r in pendentes:
        try:
            extrair_campos(
                texto=str(r["texto"]),
                tipo=r["tipo"],
                doc_id=int(r["id"]),
                db_path=db.db_path,
                usar_llm=False,
            )
            processados += 1
        except Exception:
            continue
    return processados


def _extrair_info_kie_json(json_str: str) -> Dict[str, Any]:
    """Extrai resumo compacto, CPF limpo, nome normalizado e texto indexável de um JSON KIE."""
    import json
    import re
    vazio = {"resumo": "", "cpf_dig": "", "nome_norm": "", "texto_norm": ""}
    if not json_str:
        return vazio
    try:
        dados = json.loads(json_str)
    except Exception:
        return vazio

    campos = dados.get("campos") or {}
    extras = dados.get("extras_civis") or {}
    partes: List[str] = []
    valores_brutos: List[str] = []

    ordem_campos = (
        ("aluno_nome", "Titular"),
        ("cpf", "CPF"),
        ("data_nascimento", "Nasc"),
        ("instituicao", "Órgão/Inst"),
        ("curso", "Curso"),
        ("data_emissao", "Emissão"),
        ("periodo_letivo", "Período"),
    )
    for k_c, rot in ordem_campos:
        info = campos.get(k_c) or {}
        val = info.get("valor") if isinstance(info, dict) else info
        if val is not None and str(val).strip():
            v_str = str(val).strip()
            partes.append(f"{rot}={v_str}")
            valores_brutos.append(v_str)

    ordem_extras = (
        ("rg", "RG"),
        ("cns_sus", "SUS"),
        ("matricula_cartorio", "Matrícula"),
        ("naturalidade", "Naturalidade"),
    )
    for k_e, rot in ordem_extras:
        info = extras.get(k_e)
        val = info.get("valor") if isinstance(info, dict) else info
        if val is not None and str(val).strip():
            v_str = str(val).strip()
            partes.append(f"{rot}={v_str}")
            valores_brutos.append(v_str)

    for disc in (dados.get("disciplinas") or [])[:5]:
        nm = (disc.get("nome") or {}).get("valor") if isinstance(disc, dict) else None
        if nm:
            valores_brutos.append(str(nm))

    cpf_val = (campos.get("cpf") or {}).get("valor") if isinstance(campos.get("cpf"), dict) else ""
    cpf_dig = re.sub(r"\D", "", str(cpf_val or ""))
    nome_val = (campos.get("aluno_nome") or {}).get("valor") if isinstance(campos.get("aluno_nome"), dict) else ""
    nome_norm = _norm_busca(str(nome_val or ""))
    if cpf_dig:
        valores_brutos.append(cpf_dig)

    return {
        "resumo": " | ".join(partes),
        "cpf_dig": cpf_dig,
        "nome_norm": nome_norm,
        "texto_norm": _norm_busca(" ".join(valores_brutos)),
    }


def _mapa_kie_por_doc(doc_ids: List[int], db_path: Optional[str] = None) -> Dict[int, str]:
    """Retorna {doc_id: 'Titular=... | CPF=...'} usando a ficha KIE mais recente de cada documento."""
    ids_unicos = list(dict.fromkeys(int(i) for i in doc_ids if i is not None))
    if not ids_unicos:
        return {}
    db = Database(db_path)
    conn = sqlite3.connect(db.db_path, timeout=5.0)
    conn.row_factory = sqlite3.Row
    try:
        marks = ",".join("?" for _ in ids_unicos)
        rows = conn.execute(
            f"""
            SELECT k.doc_id, k.json
            FROM extracoes_kie k
            INNER JOIN (
                SELECT doc_id, MAX(id) AS max_id
                FROM extracoes_kie
                WHERE doc_id IN ({marks})
                GROUP BY doc_id
            ) ult ON ult.max_id = k.id
            """,
            ids_unicos,
        ).fetchall()
    except Exception:
        return {}
    finally:
        conn.close()

    mapa: Dict[int, str] = {}
    for r in rows:
        info = _extrair_info_kie_json(r["json"])
        if info["resumo"]:
            mapa[int(r["doc_id"])] = info["resumo"]
    return mapa


def _buscar_kie_e_vincular(
    consulta: str,
    k: int = 5,
    filtros: Optional[Dict[str, Any]] = None,
    db_path: Optional[str] = None,
) -> List[Trecho]:
    """Busca entidades/campos nas fichas KIE e cruza documentos do mesmo CPF ou titular."""
    import re
    termos = extrair_termos_relevantes(consulta)
    digitos_consulta = [
        d for d in (re.sub(r"\D", "", m) for m in re.findall(r"\d[\d.\-/]{4,}\d", consulta))
        if len(d) >= 5
    ]
    if not termos and not digitos_consulta:
        return []

    sincronizar_kie_pendentes(db_path=db_path, limite=120)
    db = Database(db_path)
    conn = sqlite3.connect(db.db_path, timeout=5.0)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            """
            SELECT k.doc_id, k.json, d.nome_arquivo, d.tipo, d.categoria_padrao, t.texto
            FROM extracoes_kie k
            INNER JOIN (
                SELECT doc_id, MAX(id) AS max_id
                FROM extracoes_kie
                WHERE doc_id IS NOT NULL
                GROUP BY doc_id
            ) ult ON ult.max_id = k.id
            JOIN documentos d ON d.id = k.doc_id
            LEFT JOIN textos_extraidos t ON t.documento_id = d.id
            ORDER BY d.id DESC
            """
        ).fetchall()
    except Exception:
        return []
    finally:
        conn.close()

    if not rows:
        return []

    cpfs_encontrados: set[str] = set()
    nomes_encontrados: set[str] = set()
    registros_kie: List[Tuple[Dict[str, Any], Dict[str, Any], float]] = []

    for r in rows:
        tipo_doc = r["tipo"] or "genérico"
        cat_doc = r["categoria_padrao"] or "Administrativo / Geral"
        doc_id = int(r["doc_id"])
        if filtros:
            if filtros.get("tipo") and filtros["tipo"].lower() != "todos" and tipo_doc.lower() != filtros["tipo"].lower():
                continue
            if filtros.get("categoria") and filtros["categoria"].lower() != "todas" and cat_doc.lower() != filtros["categoria"].lower():
                continue
            if filtros.get("doc_id") and doc_id != filtros["doc_id"]:
                continue

        info = _extrair_info_kie_json(r["json"])
        txt_doc_norm = _norm_busca(r["texto"] or "")
        txt_digs = re.sub(r"\D", "", r["texto"] or "")
        score = 0.0

        for dig in digitos_consulta:
            if info["cpf_dig"] and dig in info["cpf_dig"]:
                score += 1.0
            elif dig in info["texto_norm"] or dig in txt_digs:
                score += 0.92

        for t in termos:
            if info["nome_norm"] and _termo_presente(t, info["nome_norm"]):
                score += 0.85
            elif info["texto_norm"] and _termo_presente(t, info["texto_norm"]):
                score += 0.72
            elif _termo_presente(t, txt_doc_norm):
                score += 0.48

        reg_dict = {
            "doc_id": doc_id,
            "nome_arquivo": r["nome_arquivo"] or f"doc_{doc_id}",
            "tipo": tipo_doc,
            "categoria": cat_doc,
            "texto": r["texto"] or "",
        }
        if score >= 0.48:
            if len(info["cpf_dig"]) == 11:
                cpfs_encontrados.add(info["cpf_dig"])
            if len(info["nome_norm"]) >= 6:
                nomes_encontrados.add(info["nome_norm"])
        registros_kie.append((reg_dict, info, score))

    # Cruzamento automático de todos os documentos ligados ao mesmo CPF ou titular
    resultados: List[Trecho] = []
    for reg_dict, info, score in registros_kie:
        vinculado = (
            (len(info["cpf_dig"]) == 11 and info["cpf_dig"] in cpfs_encontrados)
            or (len(info["nome_norm"]) >= 6 and info["nome_norm"] in nomes_encontrados)
        )
        if vinculado:
            score = max(score, 0.94)
        if score < 0.45:
            continue

        trecho_txt = reg_dict["texto"][:600] if reg_dict["texto"] else info["resumo"]
        resultados.append(
            Trecho(
                chunk_id=-(100000 + reg_dict["doc_id"]),
                doc_id=reg_dict["doc_id"],
                nome_arquivo=reg_dict["nome_arquivo"],
                pagina=1,
                conteudo=trecho_txt,
                score=round(min(score, 0.98), 4),
                tipo=reg_dict["tipo"],
                categoria=reg_dict["categoria"],
                ordem=0,
            )
        )

    resultados.sort(key=lambda t: t.score, reverse=True)
    return resultados[:max(k, 8)]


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

    # 1. Busca semântica vetorial (768d reais via Ollama)
    lote_q = embed_textos([consulta.strip()])
    if lote_q and lote_q.vetores:
        modelo_usado = lote_q.modelo
        vetor_q = lote_q.vetores[0]
        # Como Ollama acabou de responder com sucesso, aproveita para migrar lote pequeno de chunks legados/pendentes
        try:
            migrar_chunks_legados(modelo_alvo=lote_q.modelo, dim_alvo=lote_q.dim, limite=3, db_path=db_path)
        except Exception:
            pass
        vs = obter_vectorstore(lote_q.modelo, lote_q.dim, db_path=db_path)
        if vs.total() == 0:
            try:
                vs.reconstruir_do_banco()
            except Exception:
                pass

        mult_k = 4 if filtros else 3
        limite_busca = min(max(k * mult_k, 15), max(vs.total(), 1))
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

    # 2. Busca lexical / por nome de arquivo + busca estruturada KIE com cruzamento de titular/CPF
    trechos_lex = _buscar_lexical_e_arquivo(consulta, k=max(k * 2, 10), filtros=filtros, db_path=db_path)
    trechos_kie = _buscar_kie_e_vincular(consulta, k=max(k, 6), filtros=filtros, db_path=db_path)

    # 3. Combinar sem duplicar chunk_id/doc_id redundante do KIE, priorizando maior score
    combinados: Dict[int, Trecho] = {}
    docs_presentes: Dict[int, int] = {}
    for t in trechos_lex + trechos_vetoriais:
        atual = combinados.get(t.chunk_id)
        if atual is None or t.score > atual.score:
            combinados[t.chunk_id] = t
        prev_cid = docs_presentes.get(t.doc_id)
        if prev_cid is None or t.score > combinados[prev_cid].score:
            docs_presentes[t.doc_id] = t.chunk_id

    for tkie in trechos_kie:
        if tkie.doc_id in docs_presentes:
            cid_exist = docs_presentes[tkie.doc_id]
            if tkie.score > combinados[cid_exist].score:
                combinados[cid_exist].score = tkie.score
        else:
            combinados[tkie.chunk_id] = tkie
            docs_presentes[tkie.doc_id] = tkie.chunk_id

    ordenados = sorted(combinados.values(), key=lambda t: t.score, reverse=True)
    if k >= 3 and ordenados:
        # Evitar que um único PDF longo domine todos os k trechos (exceto match exato de nome de arquivo)
        consulta_sem_suf = re.sub(r"_texto\b", "", _norm_busca(consulta))
        top_stem = _limpar_stem_arquivo(ordenados[0].nome_arquivo)
        foco_arquivo = bool(len(top_stem) >= 4 and top_stem in consulta_sem_suf)
        if foco_arquivo:
            resultados = ordenados[:k]
        else:
            diversificados: List[Trecho] = []
            sobras: List[Trecho] = []
            contagem_doc: Dict[int, int] = {}
            max_por_doc = max(2, k // 2) if len({t.doc_id for t in ordenados}) > 1 else k
            for tr in ordenados:
                if contagem_doc.get(tr.doc_id, 0) < max_por_doc:
                    diversificados.append(tr)
                    contagem_doc[tr.doc_id] = contagem_doc.get(tr.doc_id, 0) + 1
                else:
                    sobras.append(tr)
                if len(diversificados) >= k:
                    break
            if len(diversificados) < k:
                diversificados.extend(sobras[: k - len(diversificados)])
            resultados = diversificados
    else:
        resultados = ordenados[:k]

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


def _eh_consulta_catalogo(pergunta: str) -> bool:
    """Detecta perguntas amplas sobre o inventário de documentos armazenados no banco."""
    p = _norm_busca(pergunta)
    gatilhos = (
        "quais documentos",
        "quais arquivos",
        "todos documentos",
        "todos os documentos",
        "lista de documentos",
        "listar documentos",
        "cite os documentos",
        "documentos foram extraidos",
        "documentos extraidos",
        "documentos no banco",
        "documentos voce tem",
        "tem no sistema",
        "acervo",
        "quantos documentos",
    )
    return any(g in p for g in gatilhos)


def _listar_catalogo_estruturado(db_path: Optional[str] = None, limite: int = 40) -> List[Dict[str, Any]]:
    """Retorna lista resumida dos documentos do banco para contextualizar o chat."""
    db = Database(db_path)
    conn = sqlite3.connect(db.db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()
    try:
        cursor.execute(
            '''
            SELECT d.id, d.nome_arquivo, d.tipo, d.categoria_padrao,
                   COALESCE(d.confianca_ocr, d.precisao, 0.0) AS conf_ocr,
                   substr(COALESCE(t.texto, ''), 1, 140) AS resumo_texto
            FROM documentos d
            LEFT JOIN textos_extraidos t ON d.id = t.documento_id
            ORDER BY d.id DESC
            LIMIT ?
            ''',
            (int(limite),),
        )
        return [dict(r) for r in cursor.fetchall()]
    except Exception:
        return []
    finally:
        conn.close()


def _obter_catalogo_documentos(db_path: Optional[str] = None, limite: int = 40, compacto: bool = False) -> str:
    """Formata o inventário de documentos cadastrados no SQLite para o prompt do LLM."""
    itens = _listar_catalogo_estruturado(db_path=db_path, limite=limite)
    if not itens:
        return ""
    linhas = [f"INVENTÁRIO DO ACERVO ({len(itens)} documento(s) armazenado(s)):"]
    for it in itens:
        previa = ""
        if not compacto:
            resumo = re.sub(r"\s+", " ", (it.get("resumo_texto") or "")).strip()
            if resumo:
                previa = f" | Prévia: {resumo[:75]}"
        linhas.append(
            f"- [ID {it['id']}] {it['nome_arquivo']} | Tipo: {it.get('tipo') or 'desconhecido'} "
            f"({it.get('categoria_padrao') or 'Geral'}) | Conf OCR: {float(it.get('conf_ocr') or 0):.1f}%{previa}"
        )
    return "\n".join(linhas)


def _resumo_tipos_acervo(tipos: List[str], db_path: Optional[str] = None) -> str:
    """Retorna uma linha enxuta com contagem no SQLite e alcance das fichas KIE."""
    tipos_unicos = list(dict.fromkeys(t for t in tipos if t))
    db = Database(db_path)
    conn = sqlite3.connect(db.db_path)
    try:
        rows = []
        if tipos_unicos:
            marks = ",".join("?" for _ in tipos_unicos)
            rows = conn.execute(
                f"SELECT tipo, COUNT(*) FROM documentos WHERE tipo IN ({marks}) GROUP BY tipo",
                tipos_unicos,
            ).fetchall()
        total_geral = int(conn.execute("SELECT COUNT(*) FROM documentos").fetchone()[0] or 0)
        kie_docs = 0
        try:
            kie_docs = int(
                conn.execute("SELECT COUNT(DISTINCT doc_id) FROM extracoes_kie WHERE doc_id IS NOT NULL").fetchone()[0] or 0
            )
        except Exception:
            pass
    except Exception:
        return ""
    finally:
        conn.close()
    if not rows and total_geral == 0:
        return ""
    partes = [f"{r[0]} ({r[1]} doc(s))" for r in rows] if rows else []
    tipos_txt = ", ".join(partes) if partes else f"{total_geral} doc(s)"
    return f"ACERVO ({total_geral} docs totais | {kie_docs} com ficha KIE): {tipos_txt}"


def _resolver_consulta_com_historico(
    pergunta: str,
    historico: Optional[List[Dict[str, str]]],
) -> str:
    """Expande perguntas curtas ou dependentes do diálogo com o contexto anterior do usuário."""
    import re
    p_limpa = re.sub(r"^\s*voc[eê]\s*:\s*", "", pergunta or "", flags=re.IGNORECASE).strip()
    termos = extrair_termos_relevantes(p_limpa)
    digs = re.findall(r"\d{5,}", re.sub(r"\D", "", p_limpa))
    pistas_continuacao = ("ainda", "sim", "isso", "mesmo", "dele", "dela", "disso", "cruzar", "quais", "mais")
    p_norm = _norm_busca(p_limpa)
    precisa_ctx = (
        not termos
        and not digs
    ) or (
        len(p_limpa.split()) <= 4 and any(pc in p_norm for pc in pistas_continuacao) and not digs
    )

    if not precisa_ctx or not historico:
        return p_limpa

    anteriores_uteis: List[str] = []
    for msg in reversed(historico):
        if msg.get("role") != "user":
            continue
        cand = re.sub(r"^\s*voc[eê]\s*:\s*", "", str(msg.get("content") or ""), flags=re.IGNORECASE).strip()
        if not cand or cand.lower() == p_limpa.lower():
            continue
        if len(cand.split()) <= 2 and not extrair_termos_relevantes(cand):
            continue
        anteriores_uteis.append(cand)
        if len(anteriores_uteis) >= 2:
            break

    if not anteriores_uteis:
        return p_limpa
    anteriores_uteis.reverse()
    return " ".join(anteriores_uteis + [p_limpa])


def responder(
    pergunta: str,
    historico: Optional[List[Dict[str, str]]] = None,
    k: int = 4,
    db_path: Optional[str] = None
) -> RespostaRAG:
    """
    Gera resposta fundamentada usando RAG + KIE + contexto conversacional:
    1. Expande follow-ups curtos usando o histórico do usuário
    2. Recupera trechos relevantes via busca híbrida (FAISS + lexical + fichas KIE/CPF)
    3. Anexa resumo KIE estruturado por documento e metadados do acervo
    4. Instrui o LLM com as capacidades reais de RAG + KIE sem alucinações
    """
    t0 = time.perf_counter()
    consulta_efetiva = _resolver_consulta_com_historico(pergunta, historico)
    consulta_catalogo = _eh_consulta_catalogo(consulta_efetiva)
    k_efetivo = max(k, 8) if consulta_catalogo else k
    fontes = buscar(consulta_efetiva, k=k_efetivo, db_path=db_path)
    # Em perguntas de inventário/listagem, incluir o catálogo completo; em buscas específicas, enviar só os trechos
    catalogo_itens = _listar_catalogo_estruturado(db_path=db_path, limite=40) if consulta_catalogo else []
    catalogo_str = _obter_catalogo_documentos(db_path=db_path, limite=40, compacto=True) if consulta_catalogo else ""

    if consulta_catalogo and catalogo_itens and not fontes:
        fontes = [
            Trecho(
                chunk_id=-int(it["id"]),
                doc_id=int(it["id"]),
                nome_arquivo=it["nome_arquivo"],
                pagina=1,
                conteudo=it.get("resumo_texto") or f"Documento tipo {it.get('tipo')}",
                score=0.90,
                tipo=it.get("tipo") or "genérico",
                categoria=it.get("categoria_padrao") or "Administrativo / Geral",
            )
            for it in catalogo_itens[:k_efetivo]
        ]

    sincronizar_kie_pendentes(db_path=db_path, limite=80)

    # Se busca retornou vazio para pergunta conceitual/sem entidade, puxar amostra representativa do acervo+KIE
    if not fontes:
        amostra_cat = catalogo_itens or _listar_catalogo_estruturado(db_path=db_path, limite=4)
        if amostra_cat:
            fontes = [
                Trecho(
                    chunk_id=-int(it["id"]),
                    doc_id=int(it["id"]),
                    nome_arquivo=it["nome_arquivo"],
                    pagina=1,
                    conteudo=it.get("resumo_texto") or f"Documento tipo {it.get('tipo')}",
                    score=0.50,
                    tipo=it.get("tipo") or "genérico",
                    categoria=it.get("categoria_padrao") or "Administrativo / Geral",
                )
                for it in amostra_cat[:4]
            ]

    # Se não houver documentos cadastrados no banco
    if not fontes and not catalogo_itens:
        lat = (time.perf_counter() - t0) * 1000.0
        return RespostaRAG(
            texto="Não foram encontradas informações relevantes nos documentos processados para responder a esta pergunta.",
            fontes=[],
            provedor="nenhum",
            latencia_ms=lat
        )

    # Formatar contexto documental enxuto com citações, tipo e ficha KIE estruturada
    trechos_llm = fontes if consulta_catalogo else fontes[:4]
    limite_chars = 420 if consulta_catalogo else 360
    mapa_kie = _mapa_kie_por_doc([f.doc_id for f in trechos_llm], db_path=db_path)
    contexto_blocos = []
    for f in trechos_llm:
        pag_str = f"p.{f.pagina}" if f.pagina is not None else "p.1"
        kie_info = mapa_kie.get(f.doc_id, "")
        kie_tag = f" | KIE: {kie_info}" if kie_info else ""
        identificador = f"[{f.nome_arquivo} | tipo: {f.tipo}, {pag_str}{kie_tag}]"
        contexto_blocos.append(f"{identificador}:\n{f.conteudo[:limite_chars]}")

    contexto_str = "\n\n---\n\n".join(contexto_blocos)
    if catalogo_str:
        secao_catalogo = f"\n\n{catalogo_str}"
    else:
        resumo_tipos = _resumo_tipos_acervo([f.tipo for f in fontes], db_path=db_path)
        secao_catalogo = f"\n\n{resumo_tipos}" if resumo_tipos else ""

    system_prompt = (
        "Você é o assistente do Sistema OCR (UNEMAT). Responda em português em 2 a 4 frases diretas.\n"
        "CAPACIDADES REAIS: Você TEM acesso tanto ao conteúdo OCR completo via RAG quanto às fichas estruturadas KIE (nomes, CPFs, datas, matrículas e instituições) para buscar e cruzar dados de pessoas ou documentos.\n"
        "REGRAS:\n"
        "1. Baseie fatos apenas nos metadados, fichas KIE e trechos abaixo, citando [arquivo, p.N]. Nunca invente nomes ou números.\n"
        "2. Sempre que houver campos extraídos em 'KIE:' ou dados individuais legíveis nos trechos, inclua-os diretamente na resposta.\n"
        "3. Se o usuário perguntar se você pode cruzar/buscar uma pessoa sem informar nome, CPF ou arquivo, confirme que SIM (via RAG + KIE) e peça qual nome, CPF ou arquivo deseja consultar.\n"
        "4. Nunca afirme que o sistema só lê 'tipos sem dados individuais'. Só diga que não encontrou relação se o assunto não existir nos documentos.\n"
        f"{secao_catalogo}\n\n"
        f"TRECHOS RECUPERADOS:\n{contexto_str}"
    )

    messages: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]

    # Adicionar histórico prévio (se houver, até 4 mensagens)
    if historico:
        for msg in historico[-4:]:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role in ("user", "assistant") and content.strip():
                if role == "user" and content.strip().lower() == pergunta.strip().lower():
                    continue
                messages.append({"role": role, "content": content})

    messages.append({"role": "user", "content": pergunta})

    doc_id_ref = fontes[0].doc_id if fontes else (catalogo_itens[0]["id"] if catalogo_itens else None)
    max_tok_resp = 480 if consulta_catalogo else 200
    texto_resposta, resposta_obj = chamar_llm(messages, doc_id=doc_id_ref, max_tokens=max_tok_resp, temperatura=0.1)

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

    # Se LLM não estiver disponível ou falhar, exibir os trechos encontrados amigavelmente
    status_llm = getattr(resposta_obj, "status", "ok") if resposta_obj is not None else "ok"
    if not texto_resposta or status_llm == "falha":
        trechos_resumo = "\n\n".join([f"• [{f.nome_arquivo}, p.{f.pagina or 1}]: {f.conteudo[:180]}..." for f in fontes[:3]])
        prefixo = (
            texto_resposta
            if texto_resposta
            else "O modelo de linguagem não está disponível no momento para sintetizar a resposta."
        )
        texto_resposta = f"{prefixo}\n\nResultados encontrados na busca documental:\n\n{trechos_resumo}"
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
