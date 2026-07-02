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
from .document_classifier import classificar_documento, obter_icone_tipo


class GerenciadorDocumentos:
    """Gerencia o histórico de documentos processados usando SQLite."""
    
    def __init__(self, resultados_dir: str):
        """Inicializa gerenciador com diretório de resultados."""
        self.resultados_dir = resultados_dir
        self.arquivo_historico = os.path.join(resultados_dir, "historico_documentos.csv")
        
        # Inicializar banco de dados
        base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.db = Database(os.path.join(base, '.ocr_documentos.db'))
        
        # Tentar migrar CSV antigo se existir
        self._migrar_csv_se_existir()
        
        # Garantir que a pasta existe
        os.makedirs(self.resultados_dir, exist_ok=True)
    
    def _migrar_csv_se_existir(self) -> None:
        """Migra histórico CSV antigo para SQLite se existir."""
        if os.path.exists(self.arquivo_historico):
            try:
                migrados, erros = self.db.migrar_csv_para_sqlite(self.arquivo_historico)
                if migrados > 0:
                    print(f"✅ Migração CSV: {migrados} documentos importados para SQLite")
            except Exception as e:
                print(f"⚠️ Erro na migração CSV: {e}")
    
    def adicionar_documento(self, nome_arquivo: str, tipo_documento: str = None, precisao: float = 0, texto_conteudo: str = "") -> Tuple[str, float]:
        """
        Adiciona documento ao histórico com classificação automática.
        
        Args:
            nome_arquivo: Nome do arquivo
            tipo_documento: Tipo manual (se None, classifica automaticamente)
            precisao: Precisão do OCR (0-100)
            texto_conteudo: Conteúdo extraído (para classificação inteligente)
            
        Returns:
            (tipo_detectado, confianca)
        """
        # Se tipo não informado, classificar automaticamente
        if not tipo_documento or tipo_documento == "genérico":
            tipo_detectado, confianca = classificar_documento(
                texto=texto_conteudo,
                nome_arquivo=nome_arquivo,
                usar_ia_local=True
            )
            tipo_documento = tipo_detectado
        else:
            confianca = 1.0
        
        try:
            self.db.adicionar_documento(
                nome_arquivo=nome_arquivo,
                tipo=tipo_documento,
                precisao=precisao
            )
            
            # Log da classificação
            icone = obter_icone_tipo(tipo_documento)
            confianca_pct = int(confianca * 100)
            print(f"✅ {icone} Documento adicionado: {nome_arquivo} ({tipo_documento} - {confianca_pct}%)")
            
            return (tipo_documento, confianca)
        except (IOError, OSError) as e:
            print(f"❌ Erro ao salvar histórico: {e}")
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
            print(f"❌ Erro ao ler histórico: {e}")
            return []
    
    def obter_estatisticas(self) -> Dict:
        """Retorna estatísticas dos documentos processados."""
        return self.db.obter_estatisticas()


def exportar_para_csv(gerenciador: 'GerenciadorDocumentos', dest_dir: Optional[str] = None) -> Optional[str]:
    """Exporta dados do gerenciador para CSV."""
    documentos = gerenciador.buscar_documentos()
    if len(documentos) == 0:
        print("❌ Nenhum documento para exportar.")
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
        
        print(f"✅ Exportado para: {arquivo_export}")
        return arquivo_export
    except (IOError, OSError) as e:
        print(f"❌ Erro ao exportar: {e}")
        return None
        print(f"✅ Dados exportados para: {arquivo_export}")
        return arquivo_export
    except Exception as e:
        print(f"❌ Erro ao exportar: {e}")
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
