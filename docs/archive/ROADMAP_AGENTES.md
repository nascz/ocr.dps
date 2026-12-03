# Roadmap de implementação: uma tarefa por dia, um agente por tarefa

Base: `AGENTE_A_MOTORES_ROTEADOR_KIE.md` (tarefas A0 a A5) e `AGENTE_B_RAG_APLICATIVO.md` (tarefas B0 a B7). Este arquivo diz **quem executa cada tarefa, em que dia e com que prompt**.

> Aviso sobre limites: os planos gratuitos de ferramentas de IA mudam de limite e de regra com frequência. Eu não verifiquei os limites atuais de nenhum deles. Confira no próprio app antes de planejar, e trate qualquer número que você já viu por aí como provisório.

## 1. Os 4 compartimentos

Cada compartimento é um tipo de agente. Uma tarefa nasce no compartimento adequado à sua complexidade e só sobe para o próximo se falhar.

| # | Compartimento | O que é | Serve para | Não serve para |
|---|---|---|---|---|
| L | **Local** (custo zero, sem limite, lento) | Modelo de código de 7B a 8B quantizado (por exemplo, Qwen2.5-Coder 7B Instruct) rodando no `llama-server` com Vulkan ou no LM Studio, ligado a uma extensão de IDE (Continue, Cline) | Tarefa de **um arquivo**, função pura, spec precisa, teste já descrito. Contexto curto | Refatoração em vários arquivos, qualquer coisa que exija ler o projeto inteiro. **Não usar o 27B**: não cabe na sua VRAM e foi o que levou 8 horas |
| N | **Nuvem grátis por chave/CLI** | Gemini CLI com conta Google, Qwen Code CLI, ou Cline/Continue com chave gratuita (Groq, Gemini API, OpenRouter modelos `:free`) | Tarefa média: 2 a 3 arquivos, lógica com alguns casos de borda, escrita de testes | Trabalho que precise rodar benchmark pesado na sua máquina |
| G | **Antigravity** (2 contas) | Agente na IDE com terminal. Conta 1 = faixa A (IDE), conta 2 = faixa B (app) | Tarefa complexa: vários arquivos, executar código, benchmark, ler documentação e lidar com APIs diferentes | Tarefas triviais (desperdiça limite) |
| R | **Revisores** (planos de terceiros com limite grátis: Claude, ChatGPT, Gemini no app) | Chat sem acesso ao repositório | **Revisar diff** (cole o diff, não o repositório), segunda opinião, criar fixtures sintéticas, redigir texto do TCC, desempatar decisão de design | Executar tarefas de código no repositório |

**Escada de escalonamento:** L → N → G → você + revisor. Se o agente não entregar em **2 horas**, o time-box estoura: troque de agente em vez de esperar.

## 2. Regras que valem para toda tarefa (compartimento fechado)

1. **Uma tarefa por sessão, contexto limpo.** Nova tarefa = novo chat.
2. **Só mexe nos arquivos da tarefa** (listados no cartão). Qualquer outro arquivo no `git diff --stat` é motivo de rejeitar.
3. **Branch por faixa:** `feat/motores-roteador` (A) e `feat/rag-app` (B). **Um commit por tarefa.**
4. **Pronto = teste passando + commit + `PROGRESSO_A.md` / `PROGRESSO_B.md` atualizado** (tarefa, commit, pendências). Esse arquivo é a memória entre sessões.
5. **Revisão de 10 minutos antes de ir para o próximo dia:** `git diff --stat` só com os arquivos permitidos; `pytest` verde; a GUI ainda abre; nenhum dado pessoal real; nenhuma função pública mudou de assinatura sem aviso.
6. **Prompt padrão** (troque o arquivo e o código da tarefa):

```
Leia as seções 1 a 3 de <ARQUIVO.md> (contexto, posse de arquivos, contrato).
Execute SOMENTE a tarefa <CÓDIGO> (seção 4). Não toque em arquivos fora da lista da tarefa.
Ao terminar: rode pytest, faça um commit, atualize PROGRESSO_<A|B>.md e PARE.
```

   Para o compartimento **L**, cole **só a seção da tarefa + o contrato** (seção 3), não o documento inteiro: o contexto do modelo local é curto.

## 3. Calendário (duas faixas em paralelo, 11 dias)

| Dia | Faixa A (conta 1) | Faixa B (conta 2) | Você |
|---|---|---|---|
| 1 | **A1** métricas, **L** | **B1** chunker, **L** | Instalar llama.cpp (Vulkan) e medir tokens/s |
| 2 | **A0** desempenho do OCR, **G** | **B0** higiene (bugs do chat/GUI), **N** | Criar repositório no GitHub |
| 3 | **A2** motores de OCR, **G** | **B2** embeddings, **G** | Tirar 10 a 20 fotos de documentos fictícios impressos |
| 4 | **A3** roteador local-first, **G** | **B3** índice vetorial FAISS, **N** | Escolher o modelo local pelo resultado do dia 1 |
| 5 | **A5** verificação, **L** | **B4** RAG, **G** | |
| 6 | **A4** KIE escolar, **G** | **B5** integração na GUI, **G** | |
| 7 | folga/atraso da faixa A | **B6** avaliação do RAG, **N** | |
| 8 | folga | **B7** empacotamento (documento), **L** | Cronometrar o lançamento manual de 10 a 20 documentos |
| 9 | **Merge A** na `main` | folga | |
| 10 | **Merge B** (rebase) + testes integrados, **G** | | |
| 11 | Benchmark e avaliação RAG completos, **você + R** | | Rodar tudo no seu PC e anotar os números |

Os dias de folga (7, 8, 9) existem de propósito: quase sempre uma tarefa estoura. Se nada atrasar, adiante a integração.

## 4. Cartões das tarefas

### A1: métricas (Dia 1, **L**) · nível 1
- **Arquivos:** `codigo/metricas.py`, `codigo/db_metricas.py`, `tests/test_metricas.py`.
- **Por que L:** SQLite simples, funções pequenas, spec precisa.
- **Cole no agente:** seção A1 + contrato (seção 3).
- **Pronto quando:** `registrar()` nunca levanta exceção (teste com banco inacessível); `resumo_por_provedor()` e `exportar_csv()` funcionam.
- **Plano B:** estourou 2 h → compartimento N.

### B1: chunker (Dia 1, **L**) · nível 1
- **Arquivos:** `codigo/chunker.py`, `tests/test_chunker.py`.
- **Por que L:** função pura, fácil de testar.
- **Cole no agente:** seção B1.
- **Pronto quando:** offsets reproduzem o texto; nenhum chunk cruza página; overlap correto nos testes.
- **Plano B:** → N.

### A0: desempenho do OCR (Dia 2, **G conta 1**) · nível 2
- **Arquivos:** `codigo/ocr_funcoes.py`, `scripts/benchmark_ocr.py`.
- **Por que G:** precisa **rodar o benchmark** no seu PC e comparar antes/depois.
- **Pronto quando:** mediana < 8 s; CER médio sem piorar mais que 0,005; comparação antes/depois no `PROGRESSO_A.md`.
- **Plano B:** se o limite do G acabar, N consegue a parte de "uma passada do Tesseract", mas você roda o benchmark manualmente.

### B0: higiene (Dia 2, **N**) · nível 1-2
- **Arquivos:** `codigo/chat_panel.py`, `codigo/gui_ocr.py`, `codigo/dashboard.py`.
- **Por que N:** três correções pequenas, mas em 3 arquivos (L teria dificuldade com o contexto).
- **Pronto quando:** `import os` presente; atualizações de widget em `self.after`; tags configuradas; botão de atualização desabilitado com aviso enquanto o repositório for placeholder; GUI abre.
- **Plano B:** → G.

### A2: motores de OCR (Dia 3, **G conta 1**) · nível 3
- **Arquivos:** `codigo/ocr_engines.py`, `scripts/benchmark_ocr.py`, `requirements-ocr-extra.txt`, `tests/test_motores.py`.
- **Por que G:** instalar EasyOCR/PaddleOCR, lidar com a **versão da API do PaddleOCR**, medir.
- **Pronto quando:** interface única; motor ausente não quebra nada; benchmark comparativo roda com os motores instalados e o relatório **diz quais não foram testados**.
- **Plano B:** instalar só o EasyOCR e deixar o Paddle como pendência.

### B2: embeddings (Dia 3, **G conta 2**) · nível 2-3
- **Arquivos:** `codigo/embeddings.py`, `tests/test_embeddings.py` (com embedder falso).
- **Por que G:** download de modelo, carregamento preguiçoso, regra de privacidade, medição de tempo.
- **Pronto quando:** vetores normalizados; dimensão e modelo retornados; comparação entre dimensões diferentes dá erro; modo degradado sinalizado.
- **Plano B:** → N, com o modelo já baixado por você.

### A3: roteador local-first (Dia 4, **G conta 1**) · nível 3 (a mais crítica)
- **Arquivos:** `codigo/llm_router.py`, `codigo/ai_deepseek.py`, `docs/LLM_LOCAL_VULKAN.md`, `tests/test_router.py`.
- **Por que G:** refatora um módulo usado por vários outros mantendo a compatibilidade, e o **modo privado** precisa ser à prova de falha.
- **Pronto quando:** os 4 testes do cartão A3 passam, **incluindo o que prova zero chamada externa em modo privado**; funções públicas de `ai_deepseek.py` mantêm assinatura.
- **Revisão extra (R):** cole o diff num revisor e peça para procurar **qualquer caminho** em que um provedor externo possa ser chamado em modo privado.
- **Plano B:** nenhum. Se travar, divida em A3a (provedores + cadeia) e A3b (modo privado + refatoração) em dois dias.

### B3: índice vetorial (Dia 4, **N**) · nível 2
- **Arquivos:** `codigo/vectorstore.py`, `codigo/database.py` (só a migração), `tests/test_vectorstore.py`.
- **Por que N:** módulo contido; testa com vetores aleatórios, sem depender do B2.
- **Pronto quando:** adicionar/buscar/remover/persistir funcionam; fallback NumPy funciona sem `faiss`.
- **Plano B:** → G.

### A5: verificação (Dia 5, **L**) · nível 1-2
- **Arquivos:** `codigo/verificacao.py`, `tests/test_verificacao.py`.
- **Por que L:** heurísticas simples sobre texto, sem dependência.
- **Pronto quando:** `avaliar()` retorna `score` e `linhas_suspeitas` em textos de teste limpos e ruidosos, com resultado coerente (o ruidoso pontua menos).
- **Plano B:** → N.

### B4: RAG (Dia 5, **G conta 2**) · nível 3
- **Arquivos:** `codigo/rag.py`, `codigo/rag_llm.py`, `codigo/semantic_search.py`, `tests/test_rag.py`.
- **Por que G:** integra chunker + embeddings + índice + LLM, com system prompt de citação de fontes.
- **Pronto quando:** teste com embedder e LLM falsos: indexa 3 documentos, a fonte correta aparece, a resposta cita o arquivo, e sem contexto relevante diz que não encontrou.
- **Plano B:** dividir em B4a (indexar/buscar) e B4b (responder).

### A4: KIE escolar (Dia 6, **G conta 1**) · nível 3
- **Arquivos:** `codigo/kie.py`, `codigo/document_classifier.py`, `codigo/history.py` (só a limpeza), `tests/test_kie.py`, `tests/fixtures/`.
- **Por que G:** prompt + JSON tolerante + ancoragem + validadores + taxonomia.
- **Pronto quando:** testes com LLM falso passam; valor que não está no texto vira `ancorado=False`; CPF inválido vira `valido=False`; termos de teste real e caminho pessoal removidos.
- **Dica:** peça as 3 fixtures sintéticas a um revisor (R) no dia anterior, para não gastar limite do G com isso.
- **Plano B:** dividir em A4a (taxonomia + limpeza + regex) e A4b (LLM + ancoragem).

### B5: integração na GUI (Dia 6, **G conta 2**) · nível 3
- **Arquivos:** `codigo/gui_ocr.py`, `codigo/processing_panel.py`, `codigo/results_viewer.py`, `codigo/chat_panel.py`.
- **Por que G:** threads com Tkinter são traiçoeiras e precisa abrir a GUI para testar.
- **Pronto quando:** indexação em thread que não trava a interface; aba "Buscar" funciona; chat mostra fontes; GUI abre sem `sentence-transformers`/`faiss`.
- **Plano B:** entregar só a aba Buscar no dia e a indexação automática no dia 7.

### B6: avaliação do RAG (Dia 7, **N**) · nível 2
- **Arquivos:** `scripts/avaliar_rag.py`, `tests/`.
- **Por que N:** script de métricas (Recall@k, MRR) bem definido.
- **Pronto quando:** gera `resultados/avaliacao_rag.csv` e compara modelo real × degradado.
- **Plano B:** → G.

### B7: empacotamento (Dia 8, **L**) · nível 1
- **Arquivos:** `requirements-rag.txt`, `docs/EMPACOTAMENTO_RAG.md`.
- **Por que L:** é só documento e lista de dependências.
- **Pronto quando:** documento com tamanho do executável medido (se possível) e estratégia proposta. **Sem editar `requirements.txt` nem `ocr.spec`.**

### Integração (Dias 9 e 10, **G** + você)
- Dia 9: merge da faixa A. Dia 10: B faz rebase, resolve conflitos (esperados só em `requirements.txt`, `ocr.spec`, `config.py`), roda `pytest` completo.
- **Pronto quando:** testes verdes, GUI abre, benchmark e avaliação do RAG rodam de ponta a ponta.

## 5. Tarefas que só você faz (agente nenhum resolve)

| Dia | Tarefa | Por que importa |
|---|---|---|
| 1 | Instalar o llama.cpp (Vulkan) e medir tokens/s com um 3B e um 7B | Decide o modelo local do roteador; é um dado do TCC |
| 2 | Criar o repositório no GitHub e ajustar `version.py` | Sem isso o botão de atualização não funciona |
| 3 | 10 a 20 fotos de documentos **fictícios** impressos, de ângulos diferentes, com o texto de gabarito | É o teste real do pré-processamento; sem isso o benchmark só prova o sintético |
| 8 | Cronometrar o lançamento manual desses documentos | Objetivo específico 4 do TCC: comparar a IA com a digitação humana |
| 11 | Rodar tudo no seu PC e anotar os números | Alimenta o capítulo de resultados |

## 6. Uso dos revisores (compartimento R)

- Depois de cada tarefa, cole **o diff** (não o repositório) e pergunte: "O que está errado, faltando ou inseguro? Há algo fora do escopo da tarefa?".
- Para o roteador (A3): peça especificamente a caça a qualquer caminho de chamada externa em modo privado.
- Peça a eles as fixtures sintéticas (documentos escolares fictícios, CPFs de teste válidos) e as perguntas/respostas do `dataset/qa.jsonl`.
- Reserve a capacidade deles para o texto do TCC (resultados e discussão), não para escrever código.
