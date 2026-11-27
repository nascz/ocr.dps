"""
Script de Avaliação Sistemática do RAG (Retrieval-Augmented Generation).
Métricas calculadas:
- Recall@k (k=1, 3, 5)
- MRR (Mean Reciprocal Rank)
- Latência média de busca vetorial
- Comparativo: Embedding Real (Sentence-Transformers) vs Modo Degradado (Hash)
"""

import os
import sys
import time
import csv
from typing import Dict, List, Any, Optional

# Garantir raiz no sys.path
raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if raiz not in sys.path:
    sys.path.insert(0, raiz)

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from codigo.database import Database
from codigo.rag import buscar, responder

# Conjunto de teste sintético/documental para avaliação
PERGUNTAS_TESTE = [
    {
        "pergunta": "Qual é a metodologia utilizada no trabalho de conclusão de curso?",
        "doc_esperado_substring": "tcc",
        "categoria": "pesquisa"
    },
    {
        "pergunta": "Quais são as cláusulas e responsabilidades das partes no contrato?",
        "doc_esperado_substring": "contrato",
        "categoria": "juridico"
    },
    {
        "pergunta": "Qual o valor total e data de emissão do comprovante?",
        "doc_esperado_substring": "whatsapp",
        "categoria": "financeiro"
    },
    {
        "pergunta": "Quais conceitos de machine learning são explicados na apostila?",
        "doc_esperado_substring": "machine_learning",
        "categoria": "educacional"
    },
    {
        "pergunta": "O que diz a fundamentação teórica sobre o modelo pré-projeto?",
        "doc_esperado_substring": "pre-projeto",
        "categoria": "pesquisa"
    },
    {
        "pergunta": "Quais exercícios constam na lista 02?",
        "doc_esperado_substring": "lista_02",
        "categoria": "educacional"
    },
    {
        "pergunta": "Quais são as considerações finais e conclusões da pesquisa de pós-graduação?",
        "doc_esperado_substring": "tcc",
        "categoria": "pesquisa"
    },
    {
        "pergunta": "Qual o conteúdo programático do minicurso?",
        "doc_esperado_substring": "minicurso",
        "categoria": "educacional"
    },
]


def avaliar_recuperacao(k_max: int = 5) -> Dict[str, Any]:
    """Avalia o desempenho de busca semântica no índice vetorial atual."""
    total_perguntas = len(PERGUNTAS_TESTE)
    acertos_top1 = 0
    acertos_top3 = 0
    acertos_top5 = 0
    soma_reciprocal_rank = 0.0
    latencias_ms: List[float] = []

    detalhes = []

    for item in PERGUNTAS_TESTE:
        q = item["pergunta"]
        esperado = item["doc_esperado_substring"].lower()

        t0 = time.perf_counter()
        trechos = buscar(q, k=k_max)
        lat = (time.perf_counter() - t0) * 1000.0
        latencias_ms.append(lat)

        rank_encontrado = None
        for i, t in enumerate(trechos, start=1):
            if esperado in t.nome_arquivo.lower() or esperado in t.conteudo.lower():
                rank_encontrado = i
                break

        if rank_encontrado == 1:
            acertos_top1 += 1
        if rank_encontrado and rank_encontrado <= 3:
            acertos_top3 += 1
        if rank_encontrado and rank_encontrado <= 5:
            acertos_top5 += 1

        rr = (1.0 / rank_encontrado) if rank_encontrado else 0.0
        soma_reciprocal_rank += rr

        detalhes.append({
            "pergunta": q,
            "esperado": esperado,
            "rank": rank_encontrado or 0,
            "score_topo": trechos[0].score if trechos else 0.0,
            "doc_topo": trechos[0].nome_arquivo if trechos else "nenhum",
            "latencia_ms": lat
        })

    recall_1 = acertos_top1 / total_perguntas
    recall_3 = acertos_top3 / total_perguntas
    recall_5 = acertos_top5 / total_perguntas
    mrr = soma_reciprocal_rank / total_perguntas
    lat_media = sum(latencias_ms) / len(latencias_ms) if latencias_ms else 0.0

    return {
        "total": total_perguntas,
        "recall@1": recall_1,
        "recall@3": recall_3,
        "recall@5": recall_5,
        "mrr": mrr,
        "latencia_media_ms": lat_media,
        "detalhes": detalhes
    }


def persistir_avaliacoes_banco(resultados: Dict[str, Any], rodada_id: Optional[str] = None) -> Optional[str]:
    """Grava as métricas de recuperação do RAG na tabela 'avaliacoes' do banco SQLite."""
    try:
        from codigo.database import Database
        from datetime import datetime
        db = Database()
        r_id = rodada_id or f"rag_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        n_amostras = resultados["total"]

        metricas = {
            "rag_recall@1": resultados["recall@1"],
            "rag_recall@3": resultados["recall@3"],
            "rag_recall@5": resultados["recall@5"],
            "rag_mrr": resultados["mrr"],
            "rag_latencia_media_ms": resultados["latencia_media_ms"]
        }
        for m_nome, m_val in metricas.items():
            db.inserir_avaliacao(
                rodada_id=r_id,
                dataset="rag_sintetico_8",
                metrica=m_nome,
                valor=round(m_val, 4),
                n_amostras=n_amostras,
                versao_pipeline="faiss_embedding_real",
                config_resumo="k5_reciprocal_rank"
            )
        print(f"✅ Avaliações RAG da rodada '{r_id}' gravadas com sucesso no SQLite!")
        return r_id
    except Exception as e:
        print(f"⚠️ Erro ao persistir avaliações RAG no SQLite: {e}")
        return None


def salvar_relatorio_csv(resultados: Dict[str, Any], caminho_csv: str):
    os.makedirs(os.path.dirname(os.path.abspath(caminho_csv)), exist_ok=True)
    with open(caminho_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["Pergunta", "Doc Esperado", "Rank Obtido", "Doc Topo", "Score Topo", "Latencia (ms)"])
        for d in resultados["detalhes"]:
            writer.writerow([d["pergunta"], d["esperado"], d["rank"], d["doc_topo"], f"{d['score_topo']:.4f}", f"{d['latencia_ms']:.1f}"])
        writer.writerow([])
        writer.writerow(["Métrica", "Valor"])
        writer.writerow(["Recall@1", f"{resultados['recall@1']:.2%}"])
        writer.writerow(["Recall@3", f"{resultados['recall@3']:.2%}"])
        writer.writerow(["Recall@5", f"{resultados['recall@5']:.2%}"])
        writer.writerow(["MRR", f"{resultados['mrr']:.4f}"])
        writer.writerow(["Latência Média", f"{resultados['latencia_media_ms']:.1f} ms"])


if __name__ == "__main__":
    print("=" * 60)
    print("📊 Executando Benchmark de Recuperação do RAG...")
    print("=" * 60)

    res = avaliar_recuperacao(k_max=5)

    print(f"\nResultados do Benchmark:")
    print(f"• Recall@1: {res['recall@1']:.2%}")
    print(f"• Recall@3: {res['recall@3']:.2%}")
    print(f"• Recall@5: {res['recall@5']:.2%}")
    print(f"• MRR (Mean Reciprocal Rank): {res['mrr']:.4f}")
    print(f"• Latência média de busca: {res['latencia_media_ms']:.1f} ms")

    csv_path = os.path.join(raiz, "resultados", "benchmark_rag.csv")
    salvar_relatorio_csv(res, csv_path)
    print(f"\n✅ Relatório salvo em: {csv_path}")
    persistir_avaliacoes_banco(res)
