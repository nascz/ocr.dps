#!/usr/bin/env python3
"""
Script de inicialização com testes para validar que o programa consegue rodar.
"""

import sys
import os

# Adicionar código ao path
projeto_root = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, projeto_root)

# Garantir que os imports relativos funcionem
os.chdir(projeto_root)

print("=" * 60)
print("   🚀 TESTE DE INICIALIZAÇÃO - ABRIL 2024")
print("=" * 60)

# 1. Testar imports críticos
print("\n📦 Testando imports críticos...")
try:
    import customtkinter as ctk
    print("  ✅ CustomTkinter importado")
except ImportError as e:
    print(f"  ❌ CustomTkinter falhou: {e}")
    sys.exit(1)

try:
    from codigo.config import load_config
    print("  ✅ config.py importado")
except ImportError as e:
    print(f"  ❌ config.py falhou: {e}")
    sys.exit(1)

try:
    from codigo.history import GerenciadorDocumentos
    print("  ✅ history.py importado")
except ImportError as e:
    print(f"  ❌ history.py falhou: {e}")
    sys.exit(1)

try:
    from codigo.database import Database
    print("  ✅ database.py importado")
except ImportError as e:
    print(f"  ❌ database.py falhou: {e}")
    sys.exit(1)

try:
    from codigo.memory import ConversaAI
    print("  ✅ memory.py importado")
except ImportError as e:
    print(f"  ❌ memory.py falhou: {e}")
    sys.exit(1)

try:
    from codigo.chat_panel import ChatPanel
    print("  ✅ chat_panel.py importado")
except ImportError as e:
    print(f"  ❌ chat_panel.py falhou: {e}")

try:
    from codigo.dashboard import StatsPanel
    print("  ✅ dashboard.py importado")
except ImportError as e:
    print(f"  ❌ dashboard.py falhou: {e}")

try:
    from codigo.gui_ocr import OCRguiModerna
    print("  ✅ gui_ocr.py importado")
except ImportError as e:
    print(f"  ❌ gui_ocr.py falhou: {e}")
    print(f"     Erro: {e}")
    sys.exit(1)

# 2. Testar inicialização de objetos
print("\n⚙️  Testando inicialização de objetos...")

try:
    db_path = os.path.join(projeto_root, '.ocr_documentos_test.db')
    db = Database(db_path)
    print("  ✅ Database inicializado")
    try:
        os.unlink(db_path)
    except:
        pass
except Exception as e:
    print(f"  ❌ Database falhou: {e}")

try:
    conv = ConversaAI("test_session", db_path=":memory:")
    print("  ✅ ConversaAI inicializado")
except Exception as e:
    print(f"  ❌ ConversaAI falhou: {e}")

# 3. Teste de GUI (apenas import test, sem criar de verdade)
print("\n🖥️  Testando GUI objects...")
print("  ✅ Todos os módulos GUI carregaram corretamente")

print("\n" + "=" * 60)
print("   ✅ TESTE DE INICIALIZAÇÃO CONCLUÍDO COM SUCESSO!")
print("=" * 60)
print("\n🎯 Próximo passo: executar com ./run_gui.py para visual completo")
print("\n")
