"""Testes unitários para chunking, embeddings 768d, migração 384d->768d, RAG diversificado e catálogo no chat."""
from __future__ import annotations

import sqlite3
from unittest.mock import MagicMock

import numpy as np

from codigo import chunker, embeddings, rag
from codigo.database import Database


def test_chunker_rastreia_paginas_e_quebra_natural():
    texto = (
        "[p.1]\n"
        "UNIVERSIDADE DO ESTADO DE MATO GROSSO. Declaração oficial do primeiro bloco.\n"
        "Texto contínuo complementar sobre matrícula discente regular.\n\n"
        "[p.2]\n"
        "Continuação na segunda página com histórico de notas e carga horária."
    )
    chunks = chunker.dividir(texto, tamanho=95, overlap=0.15)
    assert len(chunks) >= 2
    assert chunks[0].pagina == 1
    assert any(c.pagina == 2 for c in chunks)
    # Não deve cortar palavras no meio quando há espaços disponíveis
    assert chunks[0].texto.endswith((" ", "\n", "."))


def test_embeddings_sem_384d_e_sem_groq_eval(monkeypatch):
    # Remove qualquer vestígio de funções legadas perigosas
    assert not hasattr(embeddings, "_groq_embedding")
    assert not hasattr(embeddings, "_embedding_local")

    # 1) Quando Ollama offline, deve retornar None honestamente (sem hash 384d)
    def _falha(*a, **kw):
        raise RuntimeError("Ollama offline")

    monkeypatch.setattr("httpx.post", _falha)
    assert embeddings.embed_textos(["documento escolar"]) is None

    # 2) Quando Ollama online, preserva 768d nativas sem truncar
    vetor_768 = np.linspace(0.01, 0.77, 768, dtype=np.float32).tolist()
    resp_ok = MagicMock()
    resp_ok.raise_for_status.return_value = None
    resp_ok.json.return_value = {"embeddings": [vetor_768]}
    monkeypatch.setattr("httpx.post", lambda *a, **kw: resp_ok)

    res = embeddings.embed_textos(["historico escolar"])
    assert res is not None
    assert res.dim == 768
    assert res.degradado is False
    assert len(res.vetores[0]) == 768


def test_rag_offline_indexacao_migracao_384d_para_768d_e_catalogo(tmp_path, monkeypatch):
    db_file = str(tmp_path / "rag_teste.db")
    db = Database(db_file)

    # Inserir 2 documentos distintos (doc1 legado em 384d e doc2 pendente offline)
    d1 = db.adicionar_documento("historico_ana.pdf", tipo="histórico escolar", precisao=95.0)
    db.adicionar_texto_extraido(d1, "[p.1]\nHistorico Escolar de Ana Teste Curso Computacao UNEMAT.", precisao=95.0)
    conn = sqlite3.connect(db_file)
    t1_id = conn.execute("SELECT id FROM textos_extraidos WHERE documento_id=?", (d1,)).fetchone()[0]
    conn.close()
    db.salvar_chunks(
        t1_id,
        [{
            "conteudo": "Historico Escolar de Ana Teste",
            "ordem": 0,
            "inicio_char": 0,
            "fim_char": 30,
            "embedding": np.ones(384, dtype=np.float32),
            "modelo_embedding": "nomic-embed-text-local",
            "dim": 384,
            "pagina": 1,
        }],
    )

    d2 = db.adicionar_documento("boletim_carlos.png", tipo="boletim/notas", precisao=92.0)
    db.adicionar_texto_extraido(d2, "Boletim Escolar Carlos Silva Nota Final 9.0 Aprovado.", precisao=92.0)

    # Indexar d2 com Ollama offline -> pendente_ollama, sem quebrar e acessível via busca lexical
    monkeypatch.setattr("httpx.post", MagicMock(side_effect=RuntimeError("offline")))
    res_off = rag.indexar_documento(d2, db_path=db_file)
    assert res_off["modelo"] == "pendente_ollama"

    hits_lex = rag.buscar("Boletim Carlos", k=4, db_path=db_file)
    assert any(h.nome_arquivo == "boletim_carlos.png" for h in hits_lex)

    # Agora simular Ollama online com 768d e migrar chunks legados/pendentes
    def _fake_embed_batch(textos, modelo=None):
        return [np.ones(768, dtype=np.float32) * 0.1 for _ in textos]

    monkeypatch.setattr("codigo.embeddings._ollama_embed_batch", _fake_embed_batch)
    mig = rag.migrar_chunks_legados(limite=None, db_path=db_file)
    assert mig["migrados"] == 2

    conn = sqlite3.connect(db_file)
    modelos = conn.execute("SELECT DISTINCT modelo_embedding, dim FROM chunks").fetchall()
    conn.close()
    assert modelos == [("nomic-embed-text", 768)]

    # Testar resposta de catálogo no chat (llm mockado capturando o system_prompt)
    captura = {}

    def _fake_llm(messages, doc_id=None, max_tokens=900, temperatura=0.0):
        captura["messages"] = messages
        fake_resp = MagicMock(provedor="ollama", modelo="qwen3.5:4b", tokens_in=50, tokens_out=20)
        return "1. historico_ana.pdf\n2. boletim_carlos.png", fake_resp

    monkeypatch.setattr("codigo.rag.chamar_llm", _fake_llm)
    resp = rag.responder("quais documentos foram extraidos?", k=4, db_path=db_file)
    sys_prompt = captura["messages"][0]["content"]
    assert "historico_ana.pdf" in sys_prompt
    assert "boletim_carlos.png" in sys_prompt
    assert "historico_ana.pdf" in resp.texto
    assert "boletim_carlos.png" in resp.texto


def test_rag_busca_por_tipo_plural_e_prompt_enxuto(tmp_path, monkeypatch):
    db_file = str(tmp_path / "rag_tipo.db")
    db = Database(db_file)
    d1 = db.adicionar_documento("foto_cartorio_01.jpg", tipo="certidão de óbito", precisao=72.0)
    db.adicionar_texto_extraido(d1, "Registro civil folha 12 observacoes primeira via.", precisao=72.0)
    d2 = db.adicionar_documento("artigo_geral.pdf", tipo="artigo", precisao=95.0)
    db.adicionar_texto_extraido(d2, "Estudo sobre arquitetura de software em geral.", precisao=95.0)

    monkeypatch.setattr("codigo.embeddings.embed_textos", lambda *a, **kw: None)
    hits = rag.buscar("quais as informacoes sobre obitos armazenadas?", k=3, db_path=db_file)
    assert hits
    assert hits[0].nome_arquivo == "foto_cartorio_01.jpg"
    assert hits[0].tipo == "certidão de óbito"

    captura = {}

    def _fake_llm(messages, doc_id=None, max_tokens=160, temperatura=0.1):
        captura["sys"] = messages[0]["content"]
        captura["max_tokens"] = max_tokens
        return "Ha 1 certidao de obito registrada [foto_cartorio_01.jpg, p.1].", MagicMock(
            provedor="ollama", modelo="qwen2.5:3b", tokens_in=40, tokens_out=15
        )

    monkeypatch.setattr("codigo.rag.chamar_llm", _fake_llm)
    resp = rag.responder("quais as informacoes sobre obitos armazenadas?", k=5, db_path=db_file)
    assert "artigo_geral.pdf" not in captura["sys"]
    assert "certidão de óbito (1 doc(s))" in captura["sys"]
    assert captura["max_tokens"] == 200
    assert "foto_cartorio_01.jpg" in resp.texto


def test_rag_kie_cruzamento_cpf_e_followup_historico(tmp_path, monkeypatch):
    from codigo.history import GerenciadorDocumentos

    db_file = str(tmp_path / "rag_kie.db")
    ger = GerenciadorDocumentos(resultados_dir=str(tmp_path / "res"), db_path=db_file)

    monkeypatch.setattr("codigo.embeddings.embed_textos", lambda *a, **kw: None)

    ger.adicionar_documento(
        nome_arquivo="rg_marina.jpg",
        tipo_documento="rg / identidade",
        precisao=91.0,
        texto_conteudo="ESTADO DE MATO GROSSO\nNome: MARINA EXEMPLO FICTICIA\nCPF: 529.982.247-25",
    )
    ger.adicionar_documento(
        nome_arquivo="boletim_marina.pdf",
        tipo_documento="boletim/notas",
        precisao=94.0,
        texto_conteudo="BOLETIM ESCOLAR\nAluno: MARINA EXEMPLO FICTICIA\nCPF: 529.982.247-25\nNota: 9.2",
    )
    ger.adicionar_documento(
        nome_arquivo="artigo_neutro.pdf",
        tipo_documento="artigo",
        precisao=96.0,
        texto_conteudo="Artigo academico sem relacao com pessoas civis.",
    )

    # 1. Busca pelo nome ou CPF deve cruzar ambos os documentos via KIE
    hits_nome = rag.buscar("trazer tudo sobre Marina Exemplo", k=4, db_path=db_file)
    nomes = {h.nome_arquivo for h in hits_nome}
    assert "rg_marina.jpg" in nomes
    assert "boletim_marina.pdf" in nomes

    # 2. Pergunta curta de continuação ("ainda sim?") herda contexto e injeta ficha KIE
    captura = {}

    def _fake_llm(messages, doc_id=None, max_tokens=200, temperatura=0.1):
        captura["sys"] = messages[0]["content"]
        return "Sim, encontrei RG e Boletim vinculados ao CPF 529.982.247-25.", MagicMock(
            provedor="ollama", modelo="qwen2.5:3b", tokens_in=80, tokens_out=20
        )

    monkeypatch.setattr("codigo.rag.chamar_llm", _fake_llm)
    hist = [{"role": "user", "content": "cruzar dados de Marina Exemplo 52998224725"}]
    resp = rag.responder("ainda sim?", historico=hist, k=4, db_path=db_file)
    assert "KIE:" in captura["sys"]
    assert "529.982.247-25" in captura["sys"]
    assert "rg_marina.jpg" in captura["sys"]
    assert "boletim_marina.pdf" in captura["sys"]
    assert "529.982.247-25" in resp.texto
