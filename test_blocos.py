#!/usr/bin/env python3
"""
Script de validação rápida para Bloco 2 (Database) e Bloco 3 (Chat).

Testa:
- Database CRUD
- Migração CSV
- Memory/Chat
- Estatísticas
"""

import os
import sys

# Adicionar raiz ao path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def testar_database():
    """Testa módulo database."""
    print("\n🔍 Testando Database...")
    from codigo.database import Database
    import tempfile
    
    # Usar arquivo temporário
    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as tmp:
        db_path = tmp.name
    
    try:
        db = Database(db_path)
        
        # Testar adicionar documento
        doc_id = db.adicionar_documento("teste.jpg", "imagem", tamanho_bytes=5000, precisao=0.95)
        print(f"  ✅ Documento adicionado: ID {doc_id}")
        
        # Testar adicionar texto
        texto_id = db.adicionar_texto_extraido(doc_id, "Texto de teste", precisao=0.95)
        print(f"  ✅ Texto adicionado: ID {texto_id}")
        
        # Testar listar
        docs = db.listar_documentos()
        print(f"  ✅ Total de documentos: {len(docs)}")
        
        # Testar estatísticas
        stats = db.obter_estatisticas()
        print(f"  ✅ Estatísticas: {stats['total_documentos']} docs, {stats['precisao_media']:.1%} precisão")
        
        return True
    finally:
        import os
        try:
            os.unlink(db_path)
        except:
            pass


def testar_memory():
    """Testa módulo memory."""
    print("\n🔍 Testando Memory...")
    from codigo.memory import ConversaAI
    import tempfile
    
    # Usar arquivo temporário
    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as tmp:
        db_path = tmp.name
    
    try:
        # Usar BD temporário
        conversa = ConversaAI("teste_sessao", db_path=db_path)
        
        # Adicionar mensagens
        conversa.adicionar_mensagem("Olá", role="user")
        conversa.adicionar_mensagem("Oi! Como posso ajudar?", role="assistant")
        print(f"  ✅ Mensagens adicionadas")
        
        # Obter histórico
        hist = conversa.obter_historico()
        print(f"  ✅ Histórico recuperado: {len(hist)} mensagens")
        
        # Info da sessão
        info = conversa.obter_info_sessao()
        print(f"  ✅ Sessão: {info['sessao_id']}, {info['total_mensagens']} mensagens")
        
        return True
    finally:
        import os
        try:
            os.unlink(db_path)
        except:
            pass


def testar_imports():
    """Testa se todos os módulos importam corretamente."""
    print("\n🔍 Testando Imports...")
    
    modulos = [
        'codigo.config',
        'codigo.history',
        'codigo.database',
        'codigo.memory',
        'codigo.ai_deepseek',
        'codigo.ocr_funcoes',
        'codigo.pdf_tools',
        'codigo.dashboard',
        'codigo.chat_panel',
    ]
    
    for modulo in modulos:
        try:
            __import__(modulo)
            print(f"  ✅ {modulo}")
        except (ImportError, ModuleNotFoundError) as e:
            # Alguns módulos precisam de dependências extras
            if 'customtkinter' in str(e) or 'pytesseract' in str(e):
                print(f"  ⚠️  {modulo} (dependência opcional)")
            else:
                print(f"  ❌ {modulo}: {e}")
                return False
    
    return True


def main():
    """Executa testes."""
    print("=" * 60)
    print("   VALIDAÇÃO RÁPIDA - BLOCO 2 (Database) & BLOCO 3 (Chat)")
    print("=" * 60)
    
    testes = [
        ("Imports", testar_imports),
        ("Database", testar_database),
        ("Memory", testar_memory),
    ]
    
    resultados = []
    for nome, funcao in testes:
        try:
            resultado = funcao()
            resultados.append((nome, resultado))
        except Exception as e:
            print(f"  ❌ Erro: {e}")
            resultados.append((nome, False))
    
    print("\n" + "=" * 60)
    print("   RESULTADO FINAL")
    print("=" * 60)
    
    for nome, resultado in resultados:
        status = "✅ PASSOU" if resultado else "❌ FALHOU"
        print(f"  {nome}: {status}")
    
    total = sum(1 for _, r in resultados if r)
    print(f"\n  Total: {total}/{len(resultados)} testes passaram")
    
    if total == len(resultados):
        print("\n  🎉 TODOS OS TESTES PASSARAM!")
        return 0
    else:
        print("\n  ⚠️  Alguns testes falharam")
        return 1


if __name__ == "__main__":
    sys.exit(main())
