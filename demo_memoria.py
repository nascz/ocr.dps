#!/usr/bin/env python3
"""
Script de demonstração rápida do sistema de memória.
Execute este arquivo para ver o sistema funcionando.
"""

from codigo.memory import ConversaAI, GerenciadorSessoes

print("""
╔════════════════════════════════════════════════════════════╗
║          🧠 SISTEMA DE MEMÓRIA DE CONVERSA COM IA         ║
║                   OCR_DOCUMENTOS v2.0                      ║
╚════════════════════════════════════════════════════════════╝
""")

def demo_1():
    """Demo 1: Conversa com Histórico"""
    print("""
╭─ DEMO 1: Conversa com Histórico ─────────────────────────╮
│                                                           │
│ Mostra como a IA mantém contexto de mensagens           │
│ anteriores usando o sistema de memória.                 │
╰───────────────────────────────────────────────────────────╯
""")
    
    chat = ConversaAI("demo_usuario_001")
    
    # Limpar para demo limpa
    chat.limpar_sessao()
    
    # Adicionar histórico simulado
    mensagens = [
        ("user", "O que é OCR?"),
        ("assistant", "OCR é Optical Character Recognition: tecnologia que converte imagens de texto em texto digital."),
        ("user", "E qual é o melhor motor para português?"),
        ("assistant", "Para português, Tesseract é excelente e gratuito. DeepSeek pode entender melhor o contexto."),
    ]
    
    for role, conteudo in mensagens:
        chat.adicionar_mensagem(conteudo, role=role)
    
    print("📊 Histórico armazenado:")
    for i, msg in enumerate(chat.obter_historico(), 1):
        print(f"  {i}. [{msg['role'].upper()}] {msg['content'][:60]}...")
    
    print(f"\n✅ Total: {chat.contar_mensagens()} mensagens salvas no BD")


def demo_2():
    """Demo 2: Múltiplas Sessões"""
    print("""
╭─ DEMO 2: Múltiplas Sessões Independentes ────────────────╮
│                                                           │
│ Cada usuário tem sua própria conversa com contexto      │
│ independente. Histórico é mantido separadamente.        │
╰───────────────────────────────────────────────────────────╯
""")
    
    gerenciador = GerenciadorSessoes()
    
    # Criar 3 sessões de teste
    usuarios = [
        ("alice_001", "Alice - Aprendendo Python"),
        ("bob_002", "Bob - Entendendo ML"),
        ("carlos_003", "Carlos - OCR para documentos"),
    ]
    
    for user_id, titulo in usuarios:
        conv = gerenciador.criar_conversa(user_id, titulo=titulo)
        conv.adicionar_mensagem(f"Olá, sou {user_id}", role="user")
        conv.adicionar_mensagem(f"Bem-vindo! Vamos discutir {titulo.split('-')[1].strip()}", role="assistant")
    
    print("👥 Todos os usuários em conversa:")
    for sessao in gerenciador.listar_sessoes():
        print(f"  • {sessao['titulo']}")
        print(f"    └─ ID: {sessao['sessao_id']}")
    
    print(f"\n✅ {len(gerenciador.listar_sessoes())} sessões ativas no BD")


def demo_3():
    """Demo 3: Buscar e Recuperar"""
    print("""
╭─ DEMO 3: Busquei Recuperação de Histórico ────────────────╮
│                                                           │
│ Mostra como recuperar conversas anteriores mantendo      │
│ o contexto completo.                                    │
╰───────────────────────────────────────────────────────────╯
""")
    
    gerenciador = GerenciadorSessoes()
    
    # Buscar por palavra-chave
    print("🔍 Buscando em títulos com 'Python'...")
    resultado = gerenciador.buscar_sessoes_por_titulo("Python")
    
    if resultado:
        for r in resultado:
            print(f"  ✓ {r['titulo']} ({r['sessao_id']})")
            
            # Recuperar conversa
            conv = gerenciador.obter_conversa(r['sessao_id'])
            print(f"    → Histórico: {conv.contar_mensagens()} mensagens")
    else:
        print("  (Nenhuma encontrada)")


def demo_4():
    """Demo 4: Exportar para JSON"""
    print("""
╭─ DEMO 4: Exportação para JSON ────────────────────────────╮
│                                                           │
│ Exporta conversa para JSON para backup, análise,        │
│ compartilhamento ou integração com outros sistemas.     │
╰───────────────────────────────────────────────────────────╯
""")
    
    gerenciador = GerenciadorSessoes()
    
    # Criar conversa de teste
    conv = gerenciador.criar_conversa("export_demo_001", titulo="Conversa para exportar")
    conv.adicionar_mensagem("Como usar memória?", role="user")
    conv.adicionar_mensagem("Memória permite à IA lembrar contexto anterior.", role="assistant")
    
    # Exportar
    caminho = "resultados/demo_export.json"
    if gerenciador.exportar_sessao_json("export_demo_001", caminho):
        print(f"📤 Exportado para: {caminho}")
        
        import json
        with open(caminho, 'r', encoding='utf-8') as f:
            dados = json.load(f)
        
        print(f"   Mensagens: {len(dados['mensagens'])}")
        print("   Conteúdo:")
        for msg in dados['mensagens']:
            print(f"     - [{msg['role']}] {msg['content'][:50]}...")


def demo_5():
    """Demo 5: Gerenciar Ciclo de Vida"""
    print("""
╭─ DEMO 5: Ciclo de Vida - Criar, Usar, Deletar ──────────╮
│                                                           │
│ Demonstra operações completas em uma sessão.            │
╰───────────────────────────────────────────────────────────╯
""")
    
    conv = ConversaAI("lifecycle_demo_001")
    conv.definir_titulo_contexto("Demo de Life Cycle", "Demonstração")
    
    print(f"1️⃣ Criar: sessão_id = 'lifecycle_demo_001'")
    print(f"   └─ Criada em: {conv.obter_info_sessao()['criada_em']}")
    
    print(f"\n2️⃣ Usar: adicionar 3 mensagens")
    for i in range(1, 4):
        conv.adicionar_mensagem(f"Mensagem {i}", role="user")
    print(f"   └─ Total: {conv.contar_mensagens()} mensagens")
    
    print(f"\n3️⃣ Recuperar: histórico persiste")
    conv2 = ConversaAI("lifecycle_demo_001")
    print(f"   └─ Histórico recuperado: {conv2.contar_mensagens()} mensagens")
    
    print(f"\n4️⃣ Limpar: remove mensagens mas mantém sessão")
    conv2.limpar_sessao()
    print(f"   └─ Mensagens após limpar: {conv2.contar_mensagens()}")
    
    print(f"\n5️⃣ Deletar: remove sessão completamente")
    conv2.deletar_sessao()
    print(f"   └─ ✅ Sessão deletada")


def menu():
    """Menu interativo"""
    demos = {
        "1": ("Conversa com Histórico", demo_1),
        "2": ("Múltiplas Sessões", demo_2),
        "3": ("Buscar e Recuperar", demo_3),
        "4": ("Exportar para JSON", demo_4),
        "5": ("Gerenciar Ciclo de Vida", demo_5),
    }
    
    while True:
        print("\n" + "="*60)
        print("ESCOLHA UMA DEMO:")
        print("="*60)
        
        for key, (nome, _) in demos.items():
            print(f"{key}. {nome}")
        print("0. Rodar todas")
        print("Q. Sair")
        
        escolha = input("\nOpção: ").strip().upper()
        
        if escolha == "Q":
            print("\n👋 Até logo!")
            break
        elif escolha == "0":
            for _, demo_func in demos.values():
                demo_func()
                input("\n[Pressione ENTER para continuar...]")
        elif escolha in demos:
            demos[escolha][1]()
        else:
            print("❌ Opção inválida")


if __name__ == "__main__":
    import sys
    
    if len(sys.argv) > 1 and sys.argv[1] == "--auto":
        # Modo automático: roda todas as demos
        demo_1()
        demo_2()
        demo_3()
        demo_4()
        demo_5()
        print("\n✅ Todas as demos completadas!")
    else:
        # Menu interativo
        try:
            menu()
        except KeyboardInterrupt:
            print("\n\n👋 Interrompido pelo usuário. Até logo!")
