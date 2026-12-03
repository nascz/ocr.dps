"""
Módulo para gerenciamento de histórico e metadados.

Classes:
  GerenciadorDocumentos: Gerencia histórico em SQLite (com fallback CSV)

Funções:
  exportar_para_csv: Exporta histórico para CSV
"""
import os
import csv
from datetime import datetime
from typing import Dict, List, Optional, Tuple

from .database import Database
from .document_classifier import (
    TIPOS_PRIORITARIOS,
    TIPOS_SECUNDARIOS_CADASTRADOS,
    classificar_documento,
    classificar_documento_detalhado,
    obter_icone_tipo,
    obter_macro_categoria,
)
from .metricas import registrar as registrar_metrica


class GerenciadorDocumentos:
    """Gerencia o histórico de documentos processados usando SQLite."""
    
    def __init__(self, resultados_dir: str, db_path: Optional[str] = None):
        """Inicializa gerenciador com diretório de resultados e caminho opcional do banco."""
        self.resultados_dir = resultados_dir
        self.arquivo_historico = os.path.join(resultados_dir, "historico_documentos.csv")
        
        # Inicializar banco de dados parametrizado
        if db_path is None:
            candidato_res = os.path.join(resultados_dir, ".ocr_documentos.db")
            if os.path.exists(candidato_res):
                db_path = candidato_res
        self.db = Database(db_path)
        
        # Tentar migrar CSV antigo se existir
        self._migrar_csv_se_existir()
        
        # Garantir que a pasta existe (apenas se caminho não vazio)
        if self.resultados_dir:
            os.makedirs(self.resultados_dir, exist_ok=True)
    
    def _migrar_csv_se_existir(self) -> None:
        """Migra histórico CSV antigo para SQLite se existir."""
        if os.path.exists(self.arquivo_historico):
            try:
                migrados, erros = self.db.migrar_csv_para_sqlite(self.arquivo_historico)
                if migrados > 0:
                    print(f"Migração CSV: {migrados} documentos importados para SQLite")
            except Exception as e:
                print(f"Erro na migração CSV: {e}")
    
    def adicionar_documento(
        self,
        nome_arquivo: str,
        tipo_documento: Optional[str] = None,
        precisao: float = 0.0,
        texto_conteudo: str = "",
        confianca_ocr: Optional[float] = None,
        caminho_arquivo: Optional[str] = None,
        categoria_padrao: Optional[str] = None,
        tamanho_bytes: int = 0
    ) -> Tuple[str, float]:
        """
        Adiciona documento ao histórico com classificação automática e gravação de métricas.
        
        Args:
            nome_arquivo: Nome do arquivo
            tipo_documento: Tipo manual (se None ou genérico, classifica automaticamente)
            precisao: Precisão do OCR (0-100)
            texto_conteudo: Conteúdo extraído (para classificação e indexação)
            confianca_ocr: Confiança do OCR (0-100). Se None, tenta extrair de texto_conteudo
            caminho_arquivo: Caminho completo para o arquivo (opcional)
            categoria_padrao: Macro-categoria padronizada (opcional)
            tamanho_bytes: Tamanho do arquivo em bytes (opcional)
            
        Returns:
            (tipo_detectado, confianca)
        """
        # 1. Resolver confiança do OCR
        if confianca_ocr is None:
            conf_attr = getattr(texto_conteudo, "confianca_ocr", None)
            if conf_attr is not None:
                try:
                    confianca_ocr = float(conf_attr)
                except (ValueError, TypeError):
                    confianca_ocr = 0.0
            elif precisao > 0:
                confianca_ocr = float(precisao)
            else:
                confianca_ocr = 0.0

        if precisao == 0.0 and confianca_ocr > 0.0:
            precisao = confianca_ocr

        # 2. Se tipo não informado, classificar automaticamente com seletividade
        escopo_doc = "nao_reconhecido"
        reconhecido_doc = False
        if not tipo_documento or tipo_documento.strip().lower() in ("genérico", "generico"):
            det = classificar_documento_detalhado(
                texto=str(texto_conteudo),
                nome_arquivo=nome_arquivo,
                usar_ia_local=False,
                modo_seletivo=True,
                db_path=self.db.db_path,
            )
            tipo_documento = det["tipo"]
            tipo_confianca = float(det["confianca"])
            confianca = tipo_confianca
            escopo_doc = det["escopo"]
            reconhecido_doc = bool(det["reconhecido"])
        else:
            tipo_confianca = 1.0
            confianca = 1.0
            tipo_norm_low = tipo_documento.strip().lower()
            if tipo_norm_low in TIPOS_PRIORITARIOS:
                escopo_doc = "prioritario"
                reconhecido_doc = True
            elif tipo_norm_low in TIPOS_SECUNDARIOS_CADASTRADOS:
                escopo_doc = "secundario"
                reconhecido_doc = True
            elif tipo_norm_low not in ("documento não reconhecido", "outros", "desconhecido"):
                escopo_doc = "secundario"
                reconhecido_doc = True

        # 3. Macro-categoria padronizada
        if not categoria_padrao:
            categoria_padrao = obter_macro_categoria(tipo_documento)

        try:
            doc_id = self.db.adicionar_documento(
                nome_arquivo=nome_arquivo,
                tipo=tipo_documento,
                caminho_arquivo=caminho_arquivo,
                tamanho_bytes=tamanho_bytes,
                precisao=precisao,
                categoria_padrao=categoria_padrao,
                confianca_ocr=confianca_ocr,
                tipo_confianca=tipo_confianca
            )
            
            # Garantir ingestão no RAG e persistência do texto extraído
            if texto_conteudo and doc_id:
                try:
                    self.db.adicionar_texto_extraido(
                        documento_id=doc_id,
                        texto=str(texto_conteudo),
                        precisao=precisao,
                        confianca_ocr=confianca_ocr
                    )
                    from .rag import indexar_documento
                    indexar_documento(doc_id, db_path=self.db.db_path)
                except Exception as ex_rag:
                    print(f"Erro ao indexar no RAG: {ex_rag}")
                try:
                    from .kie import extrair_campos
                    extrair_campos(
                        texto=str(texto_conteudo),
                        tipo=tipo_documento,
                        doc_id=doc_id,
                        db_path=self.db.db_path,
                        usar_llm=False,
                    )
                except Exception:
                    pass
            
            # Registrar métrica operacional da classificação
            try:
                registrar_metrica(
                    etapa="classificacao",
                    provedor="heuristica",
                    doc_id=doc_id,
                    status="ok",
                    extra={
                        "tipo": tipo_documento,
                        "tipo_confianca": tipo_confianca,
                        "categoria_padrao": categoria_padrao,
                        "escopo": escopo_doc,
                        "reconhecido": reconhecido_doc,
                    }
                )
            except Exception:
                pass

            # Log da classificação
            icone = obter_icone_tipo(tipo_documento)
            confianca_pct = int(confianca * 100)
            try:
                print(f"[OK] {icone} Documento adicionado: {nome_arquivo} ({tipo_documento} [{categoria_padrao}] - {confianca_pct}%)")
            except Exception:
                try:
                    print(f"[OK] Documento adicionado: {nome_arquivo} ({tipo_documento} [{categoria_padrao}] - {confianca_pct}%)")
                except Exception:
                    pass
            
            return (tipo_documento, confianca)
        except (IOError, OSError) as e:
            print(f"Erro ao salvar histórico: {e}")
            return (tipo_documento, 0.0)
    
    def buscar_documentos(self, tipo: Optional[str] = None) -> List[Tuple]:
        """Busca documentos no histórico."""
        try:
            if tipo:
                documentos = self.db.buscar_por_tipo(tipo)
            else:
                documentos = self.db.listar_documentos(limite=10000)
            
            # Compatibilidade: retornar como tuplas (ID, Arquivo, Tipo, Data, Precisão)
            resultado = []
            for doc in documentos:
                resultado.append((
                    doc.get('id', ''),
                    doc.get('nome_arquivo', ''),
                    doc.get('tipo', ''),
                    doc.get('data_processamento', ''),
                    doc.get('precisao', 0)
                ))
            return resultado
        except (IOError, OSError) as e:
            print(f"Erro ao ler histórico: {e}")
            return []
    
    def obter_estatisticas(self) -> Dict:
        """Retorna estatísticas dos documentos processados."""
        return self.db.obter_estatisticas()

    def reclassificar_todos(self, usar_ia_local: bool = False) -> Dict[str, int]:
        """Reclassifica todos os documentos salvos no banco usando os textos extraídos."""
        import sqlite3
        conn = sqlite3.connect(self.db.db_path, timeout=10.0)
        conn.row_factory = sqlite3.Row
        try:
            cur = conn.cursor()
            cur.execute("""
                SELECT d.id, d.nome_arquivo, d.tipo, t.texto
                FROM documentos d
                LEFT JOIN textos_extraidos t ON d.id = t.documento_id
            """)
            rows = cur.fetchall()

            alterados = 0
            total = len(rows)
            for r in rows:
                texto = r["texto"] or ""
                nome = r["nome_arquivo"] or ""
                if not texto.strip() and not nome.strip():
                    continue
                det = classificar_documento_detalhado(
                    texto=texto,
                    nome_arquivo=nome,
                    usar_ia_local=usar_ia_local,
                    modo_seletivo=True,
                    db_path=self.db.db_path,
                )
                novo_tipo = det["tipo"]
                nova_conf = float(det["confianca"])
                nova_macro = det.get("macro_categoria") or obter_macro_categoria(novo_tipo)
                if novo_tipo != (r["tipo"] or ""):
                    alterados += 1
                cur.execute(
                    """
                    UPDATE documentos
                    SET tipo = ?, categoria_padrao = ?, tipo_confianca = ?
                    WHERE id = ?
                    """,
                    (novo_tipo, nova_macro, nova_conf, r["id"]),
                )
                try:
                    registrar_metrica(
                        etapa="reclassificacao",
                        provedor="heuristica",
                        doc_id=int(r["id"]),
                        status="ok",
                        extra={
                            "tipo": novo_tipo,
                            "tipo_confianca": nova_conf,
                            "escopo": det.get("escopo", "nao_reconhecido"),
                            "reconhecido": bool(det.get("reconhecido")),
                        },
                    )
                except Exception:
                    pass
            conn.commit()
            return {"total": total, "alterados": alterados}
        finally:
            conn.close()


def exportar_para_csv(gerenciador: 'GerenciadorDocumentos', dest_dir: Optional[str] = None) -> Optional[str]:
    """Exporta dados do gerenciador para CSV."""
    documentos = gerenciador.buscar_documentos()
    if len(documentos) == 0:
        print("Nenhum documento para exportar.")
        return None
    
    if dest_dir:
        pasta_resultados = dest_dir
    else:
        pasta_resultados = os.path.dirname(gerenciador.arquivo_historico)
    
    os.makedirs(pasta_resultados, exist_ok=True)
    arquivo_export = os.path.join(pasta_resultados, "exportacao_documentos.csv")
    
    try:
        with open(arquivo_export, 'w', newline='', encoding='utf-8') as arquivo:
            writer = csv.writer(arquivo)
            writer.writerow(['ID', 'Arquivo', 'Tipo', 'Data Processamento', 'Precisão'])
            for doc in documentos:
                writer.writerow(doc)
        
        print(f"Exportado para: {arquivo_export}")
        return arquivo_export
    except (IOError, OSError) as e:
        print(f"Erro ao exportar: {e}")
        return None
        print(f"Dados exportados para: {arquivo_export}")
        return arquivo_export
    except Exception as e:
        print(f"Erro ao exportar: {e}")
        return None


def gerar_relatorio_estatisticas(gerenciador):
    documentos = gerenciador.buscar_documentos()
    relatorio = []
    relatorio.append('='*60)
    relatorio.append('RELATÓRIO DO SISTEMA OCR')
    relatorio.append('='*60)
    relatorio.append(f"Total de documentos processados: {len(documentos)}")

    if len(documentos) == 0:
        relatorio.append('Nenhum documento processado ainda.')
        return '\n'.join(relatorio)

    tipos = {}
    for doc in documentos:
        if len(doc) > 2:
            tipo = doc[2]
            tipos[tipo] = tipos.get(tipo, 0) + 1

    relatorio.append('\nDocumentos por tipo:')
    for tipo, quantidade in tipos.items():
        relatorio.append(f"   {tipo}: {quantidade}")

    precisoes = []
    for doc in documentos:
        if len(doc) > 4:
            try:
                prec = float(doc[4])
                if prec > 0:
                    precisoes.append(prec)
            except:
                pass

    if precisoes:
        relatorio.append(f"\nPrecisão média: {sum(precisoes)/len(precisoes):.2f}%")

    relatorio.append(f"\nÚltimo processamento: {documentos[-1][3] if len(documentos) > 0 and len(documentos[-1]) > 3 else 'N/A'}")
    return '\n'.join(relatorio)


def menu_avancado(gerenciador):
    while True:
        print("\n" + "="*50)
        print("          MENU AVANÇADO - SISTEMA OCR")
        print("="*50)
        print("1 - Ver relatório estatístico")
        print("2 - Buscar documentos por tipo")
        print("3 - Exportar dados para CSV")
        print("4 - Voltar ao menu principal")
        print("="*50)
        opcao = input("Escolha uma opção: ").strip()

        if opcao == "1":
            print(gerar_relatorio_estatisticas(gerenciador))
            input("\nPressione Enter para continuar...")
        elif opcao == "2":
            tipo = input("Digite o tipo de documento: ")
            documentos = gerenciador.buscar_documentos(tipo)
            if documentos:
                print(f"\nDocumentos do tipo '{tipo}':")
                for doc in documentos:
                    if len(doc) > 3:
                        print(f"   - {doc[1]} (Processado em: {doc[3]})")
            else:
                print(f"Nenhum documento do tipo '{tipo}' encontrado.")
            input("\nPressione Enter para continuar...")
        elif opcao == "3":
            exportar_para_csv(gerenciador)
            input("\nPressione Enter para continuar...")
        elif opcao == "4":
            break
        else:
            print("Opção inválida!")
            input("\nPressione Enter para continuar...")
