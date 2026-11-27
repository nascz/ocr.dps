"""
Script para sincronizar todos os arquivos de texto extraídos existentes na pasta
resultados/textos_extraidos para o banco SQLite (tabelas documentos e textos_extraidos)
e gerar a indexação de chunks vetoriais no RAG.
"""

import os
import glob
import sys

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
from codigo.document_classifier import classificar_documento
from codigo.rag import indexar_documento

def sincronizar():
    pasta_resultados = os.path.join(raiz, "resultados", "textos_extraidos")
    if not os.path.exists(pasta_resultados):
        print("Pasta de resultados não encontrada.")
        return

    db = Database(os.path.join(raiz, ".ocr_documentos.db"))
    arquivos_texto = glob.glob(os.path.join(pasta_resultados, "*_texto.txt"))

    print(f"Encontrados {len(arquivos_texto)} arquivos de texto extraídos.")
    sucessos = 0

    for arq in arquivos_texto:
        nome_base = os.path.basename(arq)
        # Reconstruir nome original do documento (remover sufixo _texto.txt)
        nome_doc_orig = nome_base[:-10]  # remove _texto.txt
        # Se for imagem comum, adicione .jpg/.png caso não tenha extensão
        if not any(nome_doc_orig.lower().endswith(ext) for ext in [".jpg", ".jpeg", ".png", ".pdf", ".tif"]):
            nome_doc_orig = nome_doc_orig + ".jpg"

        try:
            with open(arq, "r", encoding="utf-8", errors="ignore") as f:
                texto = f.read().strip()

            if not texto:
                continue

            tipo_det, conf = classificar_documento(texto, nome_doc_orig, usar_ia_local=False)

            # Inserir ou atualizar documento
            doc_id = db.adicionar_documento(
                nome_arquivo=nome_doc_orig,
                tipo=tipo_det,
                precisao=95.0,
                caminho_arquivo=arq,
                tamanho_bytes=len(texto.encode("utf-8"))
            )

            if doc_id:
                # Inserir texto extraído
                db.adicionar_texto_extraido(
                    documento_id=doc_id,
                    texto=texto,
                    precisao=95.0
                )

                # Indexar no RAG
                res = indexar_documento(doc_id)
                print(f"[OK] Doc {doc_id} ('{nome_doc_orig}') -> Tipo: {tipo_det} -> Chunks: {res.get('chunks_criados', 0)}")
                sucessos += 1

        except Exception as e:
            print(f"[ERRO] Falha ao processar {nome_base}: {e}")

    print(f"\nFinalizado! {sucessos} documentos sincronizados e indexados no RAG com sucesso.")

if __name__ == "__main__":
    sincronizar()
