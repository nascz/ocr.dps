# Pacote de Apresentação — Relatório Final de Estágio Supervisionado III

**Título:** Sistema OCR: Processamento Inteligente de Documentos  
**Aluno:** Marcus Vinicius do Nascimento  
**Orientador / Supervisor:** Prof. Luciano Zamperetti Wolski  
**Instituição:** Universidade do Estado de Mato Grosso (UNEMAT) — Câmpus Universitário de Barra do Bugres  
**Curso:** Bacharelado em Ciência da Computação | **Disciplina:** Estágio Supervisionado III (**2026/2**)  
**Material Complementar:** [Guia Completo de Estudo, Explicações Técnicas e Defesa (`GUIA_ESTUDO_DEFESA_ESTAGIO_III.md`)](GUIA_ESTUDO_DEFESA_ESTAGIO_III.md)

> **Regra de Ouro (CEP / LGPD):** Todo este material de apresentação — slides, exemplos visuais, textos extraídos, fixtures e pasta de demonstração ao vivo — utiliza **exclusivamente documentos sintéticos/fictícios (fora do CEP)**. Nenhum documento pessoal real de cemitério ou de terceiros deve ser exibido na banca.

> **Esclarecimento Desktop vs Web (R3):** O sistema é **100% aplicação desktop** (`CustomTkinter` em `run_gui.py` e `codigo/gui_ocr.py`). **Não existe** servidor HTTP, rota `/` nem geração de interface HTML (`httpx`/`urllib` atuam somente como clientes HTTP para APIs locais como Ollama/`llama-server` ou verificação de releases no GitHub).

---

## Parte 1 — Compilado Pronto para PowerPoint (15 Slides)

> **Dica visual para montar os slides:** use fundo claro (`#F8FAFC` ou branco) com títulos em azul-marinho (`#0F172A`) e destaques em azul-ciano (`#0284C7`), verde (`#15803D`) para ganhos medidos e âmbar (`#B45309`) para alertas éticos/privacidade. Fonte recomendada: **Segoe UI** (títulos 28–32 pt, corpo 16–20 pt) e **Consolas** para códigos/terminais.

### Slide 1 — Capa
- **Título Principal:** Sistema OCR: Processamento Inteligente de Documentos
- **Subtítulo:** Consolidação Arquitetural, Visão Computacional com OpenCV, Seletividade Documental e Roteamento Local-First
- **Metadados no rodapé:**
  - Relatório Final de Estágio Supervisionado III (2026/2)
  - Aluno: Marcus Vinicius do Nascimento
  - Orientador: Prof. Luciano Zamperetti Wolski
  - UNEMAT — Câmpus Universitário de Barra do Bugres / Ciência da Computação
- **Elemento visual:** Logo do sistema (`assets/logo_ocr.png`) + selo discreto *"Aplicação Desktop 100% Local & Privada (Fora do CEP)"*.

---

### Slide 2 — Contextualização e Problema
- **O problema no ambiente acadêmico e administrativo:**
  - Grande volume de documentos recebidos como **fotos de celular** (inclinadas, com sombras, baixa nitidez) ou **PDFs multipágina**.
  - Fluxos manuais de digitalização, classificação genérica e conferência são lentos e sujeitos a erros humanos.
  - Soluções em nuvem oferecem **risco de privacidade/LGPD** quando manipulam documentos com dados pessoais (CPF, RG, certidões civis e históricos escolares).
- **Pergunta norteadora:** Como construir uma aplicação desktop **rápida, seletiva, tolerante a fotos ruins, resiliente a falhas e 100% local-first** no hardware disponível (RX 7600 / Ryzen 5 8600 / 16 GB RAM)?

---

### Slide 3 — Evolução do Projeto (Estágio I → Estágio II → Estágio III)
| Marco | Foco Técnico | Limitações Superadas |
|---|---|---|
| **Estágio I** (2025/2 — 77h) | Protótipo inicial (13 módulos, ~2.071 linhas), CLI + GUI básica | Abas recriadas na troca; sem perspectiva/CLAHE; precisão não medida formalmente |
| **Estágio II** (2026/1) | Modularização, SQLite inicial, regex genérico, PyInstaller | Falhava em fotos inclinadas/sombreadas (CER `0,6588`); sem PDF nativo; escrita mista CSV |
| **Estágio III** (2026/2 — Revisão Final) | Engenharia completa (`35+` módulos em `codigo/`), OpenCV com homografia validada, Multi-Motor anti-loop, seletividade civil/escolar, KIE auditado, aprendizado incremental LGPD e RAG Local-First | **CER caiu de `0,6588` para `0,0077`** (`99,23%` acurácia, mediana `~2,16 s`; **`0,0189` / `98,11%`**, mediana `2,12 s`, `9/9` na revalidação final pós-correções de homografia); **`95/95` testes `pytest`** (`test_preprocessamento`, `test_selectivity_fallback`, `test_aprendizado`, `test_acceptance_e2e`, `test_gate2_regressions` com 10 testes) |

---

### Slide 4 — Objetivos do Estágio Supervisionado III
- **Objetivo Geral:**
  - Consolidar o **Sistema OCR** como plataforma desktop autônoma, rápida e distribuível para leitura, pré-processamento, classificação seletiva, extração auditada e evolução incremental no computador do usuário.
- **Objetivos Específicos (6 pilares entregues):**
  1. **Visão Computacional (OpenCV):** detecção de bordas, homografia geometricamente validada (sem esticamento), CLAHE, EXIF/OSD, deskew e binarização Otsu com *lazy evaluation*.
  2. **Arquitetura Multi-Motor Segura (Strategy):** abstração `MotorOCR` integrando `Tesseract`, `Ollama Vision`, `EasyOCR` e `PaddleOCR`, com fallback blindado contra loops (`motores_visitados`, teto de tentativas e orçamento de tempo).
  3. **Suporte Nativo a PDF:** leitura multipágina (`PyMuPDF` + `pypdf`) sem conversão manual para imagem.
  4. **Seletividade Civil/Escolar, KIE e Aprendizado Incremental:** priorização de CPF, RG, certidões (nascimento, casamento, óbito) e documentos escolares; sinalização de `"documento não reconhecido"`; validadores Módulo-11 + ancoragem + aprendizado incremental anonimizado (LGPD).
  5. **Interface Gráfica Desktop Consolidada:** 5 abas operacionais persistentes em `CustomTkinter` (sem servidor web/HTML) com escala até `150%`.
  6. **Consulta Contextual Local-First:** RAG vetorial (`FAISS 768d`) + bloqueio rígido de rede externa via **Modo Privado**.

---

### Slide 5 — Fluxograma Geral da Arquitetura e Caminhos do Sistema
- **Objetivo do Slide:** Mostrar de ponta a ponta quais caminhos o documento segue dentro do software.
- **Imagem para colar no slide:**
  - [`fluxograma_sistema_ocr.png`](fluxograma_sistema_ocr.png)
- **4 Pontos-chave para destacar:**
  - **Caminho A (PDF):** extração direta página a página (`[p.1], [p.2]`) via `PyMuPDF`/`pypdf` com fallback OCR em páginas escaneadas.
  - **Caminho B (Imagem):** pipeline OpenCV (homografia validada + CLAHE + OSD/Otsu) → OCR com avaliação preguiçosa, Multi-PSM e fallback visual seguro para entradas não reconhecidas.
  - **Auditoria + Seletividade + Aprendizado:** verificador (`0–1`) + Classificador Seletivo + KIE civil/escolar com ancoragem + aprendizado incremental anonimizado.
  - **Roteamento Local-First:** `local_openai` (`:8080`) → `Ollama` (`:11434`) → nuvem *somente* se Modo Privado estiver desligado.

---

### Slide 6 — Pipeline de Visão Computacional (`preprocessamento.py` + `ocr_funcoes.py`)
- **Por que o OCR antigo falhava (65,88% de erro)?** Fotos de celular trazem mesa ao fundo, inclinação projetiva, sombras e rotação 90°/180°/270°.
- **Solução em 6 etapas (com correção do esticamento na homografia):**
  1. **Pré-análise óptica:** mede nitidez (`< 95` ativa realce suave), saturação HSV (`> 28` prioriza `max_rgb`) e resolução.
  2. **Detecção de folha & Homografia Validada:** ordenação angular pelo centroide (`np.arctan2`) — eliminando colisão de vértices perto de `45°` — e `_validar_quadrilatero` (ângulos `40°–140°`, convexidade estrita, lados opostos `<= 2,2`, aspecto `[0,28; 3,5]`) em dupla camada (libera Estratégia B Otsu ou mantém original sem esticar).
  3. **Padronização de escala & Iluminação:** normaliza para ~300 DPI (`LADO_LONGO_MAXIMO = 2600 px`) e equaliza sombras com **CLAHE** + estimativa morfológica de fundo.
  4. **Orientação & Deskew:** corrige rotação via EXIF + OSD do Tesseract + projeção de ângulo fino (`±10°`).
  5. **Binarização Otsu & Canais Candidatos:** gera `binaria`, `cinza_normalizada`, `max_rgb`, `adaptativa` e `bilateral_clahe`.
  6. **Eficiência e Resgate:**
     - **Passada única TSV** (`image_to_data`) — eliminou chamadas duplicadas ao Tesseract.
     - **Lazy evaluation:** aceita candidato direto quando atinge o limiar de confiança.
     - **Auto-rotação linguística (`0/90/180/270°`)** + **Resgate Multi-PSM (`--psm 11` / `--psm 6`)** se confiança `< 65%` ou `< 60` chars.

---

### Slide 7 — Exemplo Prático 1 (Fora do CEP): Pré-processamento Antes × Depois
- **Imagem pronta para colar ocupando quase o slide inteiro:**
  - [`exemplos_fora_cep/prancha_exemplo1_declaracao.png`](exemplos_fora_cep/prancha_exemplo1_declaracao.png)
- **Destaques numéricos reais (`resultados/benchmark.csv` — `doc_01_declaracao_var_02.jpg`):**
  - Documento fictício: *Declaração de Matrícula Acadêmica* (`UNTC`, matrícula `2026-987654`).
  - **Estágio II (antigo):** CER = `0,6098` (`39,0%` acurácia) | Folha não detectada | `2,41 s`.
  - **Estágio III (novo):** CER = **`0,0051` (`99,5%` acurácia)** | Folha detectada | **`1,82 s`** | Confiança `91,2%`.

---

### Slide 8 — Arquitetura Multi-Motor Segura (Strategy) & Tratamento de PDFs
- **Padrão Strategy (`codigo/ocr_engines.py`) + Guardas Anti-Loop (`codigo/ocr_funcoes.py`):**
  - **`MotorTesseract` (ativo):** `--oem 3 --psm 3 -l por+eng`, passada única TSV, baixo custo em CPU.
  - **`MotorOllamaVision` (ativo):** leitura multimodal local via Ollama (`qwen3.5:4b`, cache de `/api/tags` por `30 s`, timeout configurável `35 s`, `keep_alive: 10m`).
  - **`MotorEasyOCR` & `MotorPaddleOCR` (opcionais):** implementados na classe `MotorOCR` com dependências isoladas em `requirements-ocr-extra.txt`.
  - **Fallback Seguro Blindado contra Loops:** quando a leitura é curta (`< 25` chars úteis), de baixa confiança (`< 55%` ou verificação `< 0,45`) ou classificada como **`"documento não reconhecido"`**, aciona `ORDEM_FALLBACK_VISUAL` com:
    - Conjunto `motores_visitados` (impede ciclos `A → B → A`);
    - Teto rígido `MAX_TENTATIVAS_MOTOR = 3`;
    - Orçamento de tempo global `tempo_max_multi_motor_s = 30 s` e escolha pelo melhor score composto.
- **Ingestão Nativa de PDFs (`codigo/pdf_tools.py`):**
  - Leitura sequencial multipágina via `PyMuPDF (fitz)` + `pypdf`, preservação de marcadores (`[p.1], [p.2]`) e fallback OCR automático em páginas escaneadas.

---

### Slide 9 — Seletividade Documental, Auditoria KIE (Civil + Escolar) e Aprendizado Incremental
- **Classificador Seletivo (`codigo/document_classifier.py`):**
  - Prioriza explicitamente **`TIPOS_PRIORITARIOS`** (CPF, RG, Certidão de Nascimento, Casamento, Óbito, Cartorial e 10 tipos Acadêmicos/Escolares) sobre `TIPOS_SECUNDARIOS_CADASTRADOS`.
  - Entradas sem evidência textual mínima (`< 10` alfanuméricos ou `< 0,45` de confiança) retornam **`"documento não reconhecido"`** (`precisa_inspecao_alternativa=True`) em vez de forçar rótulo por nome de arquivo.
- **Verificador Pós-OCR (`codigo/verificacao.py`):**
  - Calcula score `0–1` (`0,35` confiança + `0,25` palavras `>=60` + `0,25` tokens PT + `0,15` linhas limpas) e isola **somente as linhas suspeitas** protegidas pelo **Guardião de Dígitos**.
- **KIE Civil + Escolar & Validação Matemática (`codigo/kie.py`):**
  - Adapta o prompt e os campos críticos para família **escolar** (`disciplinas`) e família **civil** (`extras_civis`: RG, órgão emissor, filiação, naturalidade, matrícula cartorial, livro/folha/termo, óbito, casamento).
  - **Dupla auditoria:** ancoragem literal normalizada no texto OCR + validadores determinísticos (**Módulo-11** de CPF/CNPJ, datas e notas `0–10`).
- **Aprendizado Incremental LGPD (`codigo/aprendizado_incremental.py`):**
  - Registra confirmações/correções de classe e campos **somente após anonimização multi-linha** (`[NOME]`, `[CPF]`, `[DATA]`, `[MATRICULA]`), reforçando futuras classificações (`<= 0,35`) e injetando até 2 *few-shots* compactos no KIE (`num_ctx=3072`), com exportação/importação JSON anonimizada.

---

### Slide 10 — Exemplo Prático 2 (Fora do CEP): KIE + Classificação em Dados Fictícios
- **Documento fictício usado (`tests/fixtures/historico_escolar.txt`):**
  - Aluno fictício: *João Carlos da Silva Neto* | CPF algorítmico de teste: `529.982.247-25` | UNEMAT — Campus Barra do Bugres.
- **Saída real medida pelo sistema (`usar_llm=False`, determinístico):**
  - **Classificador:** `histórico escolar` | Macro: `Acadêmico / Escolar` | Escopo: `prioritario` | Confiança: **`96%`**
  - **Verificador de Integridade:** score **`0,894`** | Tokens plausíveis: `90,5%`
  - **KIE + Auditoria:** Score de Confiabilidade **`1,000`** | `precisa_revisao = False`
  - **Campos validados:** `cpf -> {'valor': '529.982.247-25', 'ancorado': True, 'valido': True}`, `data_nascimento` e `data_emissao -> {'ancorado': True, 'valido': True}`.
- **Plus (Fixtures Civis Sintéticas Adicionadas):** validação automatizada também sobre `cpf_comprovante.txt`, `rg_identidade.txt`, `certidao_nascimento.txt`, `certidao_casamento.txt`, `certidao_obito.txt` e `fora_escopo.txt` (`"documento não reconhecido"`).

---

### Slide 11 — Persistência Unificada, RAG Local-First e Modo Privado
- **Banco SQLite Unificado (`.ocr_documentos.db`):**
  - Tabelas integradas (`documentos`, `textos_extraidos`, `chunks`, `extracoes_kie`, `execucoes`, `avaliacoes`, `sessoes`, `mensagens`, além das tabelas auxiliares de aprendizado incremental `aprendizado_exemplos` e `aprendizado_termos`), garantindo rastreabilidade por execução (provedor, modelo, latência, tokens e motivo de fallback).
- **Busca Semântica / Chat IA (`rag.py` + `vectorstore.py`):**
  - Chunking (`400` chars, `15%` overlap, preserva `[p.N]`) + embeddings de `768d` (`nomic-embed-text`) indexados via **FAISS (`IndexFlatIP` + `IndexIDMap`, fallback NumPy)** com busca híbrida (semântica + IDF + *fuzzy* OCR) e filtragem de saudações casuais.
- **Roteador Local-First & Privacidade (`llm_router.py`):**
  - Ordem prioritária: **`local_openai` (llama.cpp Vulkan `:8080`) → `Ollama` (`:11434`, `qwen2.5:3b` / `qwen3.5:4b`)** → nuvem apenas se permitida, com `visitados` anti-loop e `threading.Lock()`.
  - **Modo Privado ativo (ou `sensivel=True`):** zero requisições externas HTTP saem da máquina (validado por teste automatizado com bloqueio de `httpx` e `urllib`).

---

### Slide 12 — Interface Gráfica Desktop Consolidada (5 Abas) e Qualidade
- **Esclarecimento Arquitetural (100% Desktop):**
  - Executado exclusivamente via `CustomTkinter` (`run_gui.py` → `OCRguiModerna`), **sem servidor web, sem rotas `/` e sem UI HTML**.
- **5 Abas Persistentes (tema escuro unificado, escala `90%–150%`):**
  1. **Processar:** seleção visual, motor OCR, toggles de pré-análise/IA, destaque de `[DOCUMENTO NÃO RECONHECIDO]`, log `Consolas` e importação PDF/pastas.
  2. **Resultados:** texto extraído × Ficha KIE lado a lado, `Refinar com IA` assíncrono, **Corrigir / Ensinar IA** (aprendizado incremental LGPD) e **Exportar / Importar Base Anonimizada**.
  3. **Histórico:** busca no acervo SQLite, exclusão sincronizada e exportação com modal prévio (`CSV` e `Planilha KIE`).
  4. **Chat IA:** seletor de modelo Ollama, botão `Ligar Ollama`, histórico contextual RAG e indicador de provedor ativo.
  5. **Estatísticas:** Dashboard em `Canvas` com macro-categorias, saúde dos provedores, métricas de benchmark e indicadores do aprendizado incremental.
- **Garantia de Qualidade:**
  - **Suíte `pytest tests/` (`.venv`):** **`95/95` testes automatizados aprovados (`100%`)**, incluindo `test_preprocessamento.py`, `test_selectivity_fallback.py`, `test_aprendizado.py`, `test_acceptance_e2e.py` e `test_gate2_regressions.py` (10 testes de fronteira/concorrência/LGPD/seletividade).
  - **Avaliador Geral (`scripts/avaliar_sistema.py`):** **`88/100` pontos** na `.venv` (sem `faiss` e com acervo local vazio: `Chunks 768d: 0 | Fichas KIE: 0`) e **`92/100` (Conceito A)** com `FAISS` no Python do sistema, chegando a **`98–100/100`** quando o acervo possui chunks RAG e fichas KIE indexados.

---

### Slide 13 — Resultados Consolidados: Benchmark OCR (Estágio II × Estágio III)
- **Dataset Sintético Controlado (`9` fotos simulando perspectiva, mesa ao fundo, rotação `90°`, sombras e ruído JPEG):**

| Métrica Medida (`resultados/benchmark.csv`) | Estágio II (Antigo) | Estágio III (Novo) | Ganho / Impacto |
|---|:---:|:---:|---|
| **CER Médio (Taxa de Erro de Caractere)** | `0,6588` | **`0,0077`** *(0,0094 no rel.; **`0,0189`** na revalidação pós-homografia)* | **Queda de ~98,8% no erro** *(98,11% / mediana 2,12 s na revalidação)* |
| **Acurácia de Caracteres** | `34,12%` | **`99,23%`** | **+65,1 pontos percentuais** |
| **Confiança Média Tesseract** | `55,7%` | **`91,5%`** | **+35,8 pontos percentuais** |
| **Detecção de Folha (OpenCV)** | `0 / 9 (0%)` | **`9 / 9 (100%)`** | Retificação total com trava anti-esticamento |
| **Tempo por Imagem (Mediana / Média)** | `2,47 s` (média) | **Mediana `~2,16 s` \| Média `2,48 s`** | Praticamente neutro (< 8 s e < 15 s) |
| **Critério de Aceite (`< 15s` e `≥ 85%`)** | `1 / 9 (11,1%)` | **`9 / 9 (100%)`** | **100% aprovado no benchmark** |

*(Observação adicional de desempenho: no exemplo mais severo com rotação `90°`, `doc_03_termo_var_03.jpg`, o CER caiu de `0,9493` para `0,0000` — acurácia de `100%` em `2,83 s`.)*

---

### Slide 14 — Discussão Metodológica, Questão Ética (CEP/LGPD) e Trabalhos Futuros
- **1. Transparência sobre Dados Pessoais, CEP e Documentos de Cemitério:**
  - **Declaração formal:** nenhum documento pessoal real do cemitério ou de terceiros faz parte dos exemplos, testes, fixtures, base demonstrativa ou resultados apresentados nesta defesa, respeitando integralmente as normas do **Comitê de Ética em Pesquisa (CEP)** e a **LGPD**.
  - **Por que não foram usadas certidões de óbito históricas reais da base desejada?**
    - Não houve tempo hábil dentro do semestre letivo para submissão ética, autorização institucional e acesso formal à *database* oficial contendo certidões de óbito antigas.
  - **O que o contato técnico com fotos reais ensinou ao projeto (Discussão Técnica):**
    - Fotos desafiadoras de arquivos físicos apresentam **papel amarelado/envelhecido, sombras desiguais, carimbos sobrepostos, baixa nitidez e texto esparso** — problemas idênticos aos simulados no **Exemplo Sintético 4**.
    - Esse diagnóstico físico motivou diretamente: (a) seleção automática de canal (`binaria` / `cinza_normalizada` / `max_rgb`), (b) resgate **Multi-PSM (`--psm 11 / 6`)**, (c) verificador de integridade (`verificacao.py`) e (d) **Modo Privado Local-First** (viabilizando uso futuro em acervos autorizados sem vazar dados).
- **2. Limitações Atuais e Trabalhos Futuros:**
  - Formalizar tramitação no **CEP** para validação quantitativa com amostra oficial de certidões históricas antigas.
  - Habilitar `EasyOCR` e `PaddleOCR` em ambiente com aceleração dedicada e expandir avaliação experimental do aprendizado incremental.
  - Evoluir para o escopo do **TCC**: avaliação comparativa formal entre motores OCR e estudos mais amplos do RAG híbrido.
- **Imagem do Exemplo 4:** [`exemplos_fora_cep/prancha_exemplo4_registro_simulado.png`](exemplos_fora_cep/prancha_exemplo4_registro_simulado.png)

---

### Slide 15 — Apoio à Defesa: Esclarecimento Desktop, Perguntas da Banca e Guia de Estudo
- **Resumo de Conformidade Técnica (R1–R5):**
  - **R1:** Seletividade civil/escolar + `"documento não reconhecido"` + fallback anti-loop + homografia validada sem esticamento.
  - **R2:** Aprendizado incremental local-first 100% anonimizado (LGPD).
  - **R3:** Aplicação 100% desktop (`CustomTkinter`), zero servidor web ou interface HTML.
  - **R4 / R5:** Banco de 20 Q&As + explicações concretas de todas as siglas e plano de estudo em [`GUIA_ESTUDO_DEFESA_ESTAGIO_III.md`](GUIA_ESTUDO_DEFESA_ESTAGIO_III.md), com zero PII real.

---

## Parte 2 — Roteiro Específico de Apresentação Online (12 a 15 Minutos)

### A. Checklist Obrigatório **15 Minutos Antes** da Chamada Online (Anti-Acidentes!)
1. **Regra de Privacidade ao Vivo (MUITO IMPORTANTE):**
   - Nunca compartilhe pastas pessoais ou capturas antigas com documentos reais.
   - Se for fazer demonstração ao vivo no programa, selecione na aba **Processar → Escolher Outra Pasta** a pasta limpa criada para a banca:
     `docs/apresentacao_estagio3/pasta_demo_limpa/`
     Ela contém **apenas 4 imagens 100% sintéticas e fora do CEP**!
   - *(Faça backup e limpe `.ocr_documentos.db` local antes da apresentação ao vivo para não exibir registros antigos de teste na aba Histórico/Resultados.)*
2. **Garantir IA Local Online (`Ollama`):**
   - Abra o Ollama antes da call (ou clique em `IA Local: Offline` no topo da GUI / `Ligar Ollama` no `Chat IA`).
   - Deixe selecionado o modelo **`qwen2.5:3b`** no `Chat IA` (muito mais rápido — ~1,5 s — na RX 7600 / CPU do que o `qwen3.5:4b`, evitando espera durante a transmissão).
3. **Executar via `.venv`:**
   - Rode `.\.venv\Scripts\python.exe run_gui.py` e teste a **Escala UI (`115%` ou `130%`)** para boa legibilidade na tela compartilhada.

---

### B. Roteiro Slide a Slide (Com Tempo e Fala-Guia)

| Tempo | Slides | Objetivo na Banca |
|---|---|---|
| **0:00 – 1:30** | **1 e 2** | Abertura firme, contexto do problema e motivação de processamento local |
| **1:30 – 3:00** | **3 e 4** | Mostrar evolução Estágio I→II→III e os 6 objetivos específicos (incluindo seletividade e aprendizado) |
| **3:00 – 5:30** | **5, 6 e 7** | Explicar o **Fluxograma**, pipeline OpenCV (incluindo correção do esticamento na homografia) e **Exemplo 1** (`0,6098 → 0,0051`) |
| **5:30 – 8:30** | **8, 9, 10 e 11** | Multi-Motor anti-loop, PDF, Classificador Seletivo (`"documento não reconhecido"`), KIE civil/escolar, Aprendizado Incremental LGPD e RAG Local-First |
| **8:30 – 10:30** | **12 e 13** | GUI Desktop (sem web/HTML), mini demo rápida (`pasta_demo_limpa/`), benchmark (`0,6588 → 0,0077`) e suíte `pytest` |
| **10:30 – 14:00** | **14 e 15** | Discussão madura sobre **CEP/LGPD**, **Exemplo 4**, limitações/TCC e abertura para perguntas |

---

### C. Resumo das Principais Perguntas e Respostas da Defesa (16 Q&As — Versão Completa com 20 Q&As no Guia)

> **Consulte as respostas expandidas (20 Q&As) e as perguntas para levar ao orientador em [`GUIA_ESTUDO_DEFESA_ESTAGIO_III.md`](GUIA_ESTUDO_DEFESA_ESTAGIO_III.md).**

1. **Existe alguma função, rota (`/`) ou interface web/HTML no código?**  
   *Não.* Tudo é desktop (`CustomTkinter` em `run_gui.py` e `gui_ocr.py`). `httpx`/`urllib` atuam só como clientes HTTP de saída para Ollama/`llama-server` ou GitHub Releases (`auto_updater.py`). FastAPI aparece apenas como nota histórica não implementada em `scripts/legado/gerar_relatorio.py`.
2. **Por que você não trouxe resultados com documentos reais de cemitério ou certidões de óbito antigas?**  
   *Porque envolvem dados pessoais/sensíveis sujeitos ao CEP e LGPD, e não houve prazo hábil no estágio para autorização formal à base oficial. Simulamos o mesmo comportamento físico (papel amarelado, sombra, carimbo) no Exemplo Sintético 4 (`90,1%` de confiança em `3,07 s`).*
3. **Por que a homografia às vezes esticava a imagem e como isso foi corrigido?**  
   *`_ordenar_pontos` com `argmin(x+y)`/`argmin(y-x)` colidia vértices perto de 45° e faltava validação geométrica. Trocamos para ordenação angular via `np.arctan2` ao redor do centroide e adicionamos `_validar_quadrilatero` (ângulos `40°–140°`, convexidade, razão de lados opostos `<= 2,2`, aspecto `[0,28; 3,5]`) dentro de `_quadrilatero` (liberando Otsu) e em `corrigir_perspectiva`.*
4. **Como o sistema trata um documento que não é CPF, RG, certidão nem escolar?**  
   *O classificador seletivo (`document_classifier.py`) exige evidência textual acima do limiar (`0,45`) e `>= 10` alfanuméricos; caso contrário retorna `"documento não reconhecido"` (`precisa_inspecao_alternativa=True`) e aciona fallback visual alternativo.*
5. **Como vocês evitam loop infinito ou travamento no fallback entre motores OCR?**  
   *Em `ocr_funcoes.py:processar_imagem_completo`, usamos conjunto `motores_visitados`, teto `MAX_TENTATIVAS_MOTOR = 3`, orçamento global `tempo_max_multi_motor_s = 30s`, timeout configurável no `MotorOllamaVision` (`35s`) e triagem sem LLM.*
6. **Os motores EasyOCR e PaddleOCR rodam hoje nessa apresentação?**  
   *A arquitetura Strategy (`MotorOCR`) está pronta e testada para os 4 motores; na máquina Windows/RX 7600 rodam `Tesseract` e `Ollama Vision`, enquanto `EasyOCR` e `PaddleOCR` ficam em `requirements-ocr-extra.txt` com fallback seguro para `Tesseract` se ausentes.*
7. **Como funciona o aprendizado incremental sem violar a LGPD?**  
   *`aprendizado_incremental.py` anonimiza textos multi-linha e identificadores (`[NOME]`, `[CPF]`, `[DATA]`, `[MATRICULA]`) antes de salvar no SQLite, aplicando reforço calibrado no classificador (`<= 0,35`), rótulos no regex e até 2 few-shots compactos no KIE (`num_ctx=3072`).*
8. **Como você garante que a IA não "inventa" um CPF ou nota no KIE?**  
   *Pela dupla barreira em `kie.py`: `verificar_ancoragem` confere presença literal normalizada no texto OCR bruto e validadores determinísticos checam Módulo-11 (CPF/CNPJ), datas e notas (`0–10`).*
9. **E na revisão de linhas por IA (`verificacao.py`), o modelo pode alterar dígitos de CPF/nota?**  
   *Não. O Guardião de Dígitos (`_linha_fiel_ao_original`) exige que `re.findall(r'\d+', orig) == re.findall(r'\d+', corr)`, além de similaridade `>= 72%` e variação de tamanho `<= 28%`.*
10. **Como provar que o Modo Privado bloqueia 100% a nuvem?**  
    *Quando `modo_privado()` ou `sensivel=True` está ativo, `llm_router.py` pula provedores `externo=True` antes de qualquer requisição/DNS. O teste em `tests/test_router.py` faz monkeypatch de `httpx` e `urllib` para lançar exceção e valida zero chamadas externas.*
11. **O que significa FAISS 768d e por que o sistema funciona mesmo sem `faiss` na `.venv`?**  
    *Vetores densos de 768 dimensões (`nomic-embed-text`) normalizados L2 em `IndexFlatIP` (produto interno = similaridade de cosseno). Na ausência de `faiss`, `VectorStore` ativa fallback NumPy matematicamente equivalente (`np.dot`) + busca híbrida IDF e RapidFuzz.*
12. **O que é passada única TSV e *lazy evaluation* no Tesseract?**  
    *`image_to_data` retorna texto, confiança e bounding boxes numa única execução (em vez de chamar `image_to_string` + `image_to_data`). Na *lazy evaluation*, se o primeiro candidato atinge o limiar de confiança, os demais são pulados.*
13. **Para que servem CLAHE, Otsu e `max_rgb`?**  
    *Otsu calcula o limiar ótimo de binarização pelo histograma; CLAHE equaliza contraste localmente em blocos `8×8` sem estourar ruído; `max_rgb` extrai o máximo RGB para apagar fundos coloridos/amarelados (RG, certidão antiga) preservando a tinta.*
14. **Qual a diferença entre OSD, auto-rotação linguística e deskew?**  
    *OSD detecta rotações de `90°/180°/270°` pela geometria das linhas; se o OSD falhar em texto curto, a auto-rotação testa ângulos por palavras-âncora em português (`_VOCAB_ANCORA_PT`); e o deskew corrige inclinação fina (`±10°`) maximizando a variância de projeção horizontal.*
15. **Por que o `.docx` citava 15 testes e `CER 0,0094`, e a apresentação atual mostra 95 testes e `CER 0,0077` (ou `0,0189` pós-reparos)?**  
    *O `.docx` registrou um marco intermediário; na etapa final expandimos a suíte de regressão e aceitação para `95` testes `pytest` aprovados (incluindo `test_preprocessamento.py`, `test_selectivity_fallback.py`, `test_aprendizado.py`, `test_acceptance_e2e.py` e os 10 testes de `test_gate2_regressions.py`), fechamos o benchmark do gráfico em `CER 0,0077` (`99,23%` de acurácia, mediana `~2,16 s`) e obtivemos `CER 0,0189` (`98,11%` de acurácia, mediana `2,12 s`, `9/9` aprovados) na revalidação final pós-correções de homografia.*
16. **Quais são as principais limitações atuais e próximos passos para o TCC?**  
    *Submissão futura ao CEP para acervo histórico real, avaliação experimental do aprendizado incremental ao longo de correções sucessivas e benchmark comparativo completo entre motores OCR e RAG no TCC.*

### D. Perguntas Pertinentes para Levar ao Prof. Luciano Zamperetti Wolski
1. Vale submeter um protocolo simplificado ao CEP já no início do TCC para validar o sistema localmente em documentos reais autorizados?
2. Para o TCC, devemos manter o recorte duplo (civil + escolar) ou concentrar o estudo experimental em documentos escolares da UNEMAT?
3. Como métrica experimental do TCC para o aprendizado incremental, faz sentido medir a queda da taxa `precisa_revisao` após N correções?
4. No benchmark comparativo do TCC em hardware AMD (RX 7600 / Windows), devemos incluir EasyOCR/PaddleOCR em CPU apenas como referência de latência ou focar nos motores viáveis localmente (Tesseract, Ollama Vision, `llama-server` Vulkan)?
5. O limiar de seletividade (`0,45`) para `"documento não reconhecido"` está adequado ou o senhor sugere calibrar para mais precisão vs revocação?

---

## Parte 3 — Fluxograma Geral (Mermaid Editável)

*(Código-fonte em Mermaid sincronizado com [`fluxograma_sistema_ocr.png`](fluxograma_sistema_ocr.png).)*

```mermaid
flowchart TD
    IN(["Entrada: Foto Celular / Imagem / PDF Multipágina\n(Regra CEP: apenas amostras sintéticas na demonstração)"]) --> DEC{Tipo de Arquivo?}

    DEC -->|PDF| PDF["2A. pdf_tools.py (PyMuPDF + pypdf)\nExtrai folha a folha [p.1], [p.2] + Fallback OCR"]
    DEC -->|Imagem| CV["2B. Pré-processamento OpenCV (preprocessamento.py)\nPré-análise óptica -> Homografia validada (sem esticamento)\n-> 300 DPI -> CLAHE -> EXIF/OSD + Deskew -> Otsu/max_rgb"]

    CV --> MOT{"3. MotorOCR (Strategy) + Fallback Anti-Loop\nocr_engines.py / ocr_funcoes.py"}
    MOT -->|Padrão CPU| TESS["Tesseract Passada Única (TSV)\n• Lazy eval + Auto-rotação + Multi-PSM (11/6)"]
    MOT -->|Fallback / Multimodal| VIS["Ollama Vision (qwen3.5:4b) / EasyOCR / PaddleOCR\n• motores_visitados + MAX=3 + orçamento 30s"]

    TESS --> VER["4. Verificação (verificacao.py)\nScore 0-1 + Linhas suspeitas + Guardião de Dígitos"]
    VIS --> VER

    PDF --> CLS["5. Classificador Seletivo + KIE + Aprendizado\n• Prioritários (Civis/Escolares) vs 'documento não reconhecido'\n• Ancoragem + Módulo-11 + Aprendizado LGPD anonimizado"]
    VER --> CLS

    CLS --> DB[("6. Persistência SQLite + Vetores\n.ocr_documentos.db + FAISS 768d (fallback NumPy)")]
    DB --> GUI["7. GUI Desktop CustomTkinter (5 Abas — Sem Web/HTML)\nProcessar | Resultados (+ Ensinar IA) | Histórico | Chat IA | Estatísticas"]

    LLM["8. Roteador Local-First (llm_router.py)\nlocal_openai (:8080 Vulkan) -> Ollama (:11434) -> Nuvem*\n• Modo Privado / sensivel=True: ZERO chamadas externas\n• Log de latência/tokens em execucoes"]
    VER <-->|Revisão fiel| LLM
    CLS <-->|Classif./KIE| LLM
    GUI <-->|Chat RAG| LLM
```

---

## Parte 4 — Dossiê de Exemplos 100% Sintéticos (Fora do CEP)

### Exemplo 1 — Foto Distorcida com Sombra (`doc_01_declaracao_var_02.jpg`)
- **Fonte:** `dataset/imagens/doc_01_declaracao_var_02.jpg` (fictício, gerado por `scripts/gerar_dataset_sintetico.py`)
- **Prancha visual:** [`exemplos_fora_cep/prancha_exemplo1_declaracao.png`](exemplos_fora_cep/prancha_exemplo1_declaracao.png)
- **Texto real de gabarito (`dataset/limpas/doc_01_declaracao.txt`):**
  > *"DECLARAÇÃO DE MATRÍCULA ACADÊMICA — UNIVERSIDADE NACIONAL DE TECNOLOGIA E CIÊNCIAS — matrícula número 2026-987654 — Curso Superior de Ciência da Computação — Código de Autenticação Digital: UNTC-2026-F98A-331B."*
- **Resultado medido (`resultados/benchmark.csv`):**
  - Antigo: CER **`0,6098`** (acurácia `39,0%`) | `2.411,6 ms` | Folha detectada: `Não`
  - Novo: CER **`0,0051`** (acurácia **`99,5%`**) | `1.822,5 ms` (`1,82 s`) | Folha detectada: `Sim` | Confiança: `91,2%`

### Exemplo 2 — Rotação 90° + Variação Severa (`doc_03_termo_var_03.jpg`)
- **Fonte:** `dataset/imagens/doc_03_termo_var_03.jpg` (Termo fictício de homologação de projeto técnico)
- **O que demonstra:** O documento entra rotacionado a `90°`; o módulo OSD identifica e desfaz a rotação antes da leitura.
- **Resultado medido (`resultados/benchmark.csv`):**
  - Antigo: CER **`0,9493`** (praticamente ilegível — apenas `5,1%` de acerto) | Confiança `30,0%` | `2,14 s`
  - Novo: CER **`0,0000` (`100,0%` de acurácia)** | Rotação OSD detectada: `90°` | Confiança `91,9%` | `2,83 s`

### Exemplo 3 — Classificação Escolar + Auditoria KIE com CPF de Teste (`historico_escolar.txt` e `boletim_notas.txt`)
- **Fonte:** `tests/fixtures/historico_escolar.txt` e `tests/fixtures/boletim_notas.txt` (alunos fictícios *João Carlos da Silva Neto* e *Lucas Gabriel Pereira*, CPFs gerados algoritmicamente apenas para validação matemática)
- **Saída real executada:**
  - `historico_escolar.txt`: Classificado como `histórico escolar` (`Acadêmico / Escolar`, `96%`), KIE Score **`1,0`**, `precisa_revisao = False`, `cpf = 529.982.247-25` (`ancorado = True`, `valido = True`), `data_nascimento = 15/03/2000` (`valido = True`).
  - `boletim_notas.txt`: Classificado como `boletim` (`Acadêmico / Escolar`, `96%`), KIE Score **`1,0`**, `cpf = 384.917.206-69` (`ancorado = True`, `valido = True`).

### Exemplo 4 — Substituto Ético de Documento Antigo/Envelhecido (`exemplo4_registro_simulado_envelhecido.jpg`)
- **Por que foi criado:** Para ilustrar exatamente os desafios físicos de certidões/registros antigos (papel amarelado, sombra lateral, captura inclinada, carimbo e tipografia antiga) **sem utilizar nenhuma foto ou dado pessoal real do cemitério**.
- **Arquivos prontos:**
  - Imagem degradada simulada: [`exemplos_fora_cep/exemplo4_registro_simulado_envelhecido.jpg`](exemplos_fora_cep/exemplo4_registro_simulado_envelhecido.jpg)
  - Prancha Antes × Depois + Texto extraído: [`exemplos_fora_cep/prancha_exemplo4_registro_simulado.png`](exemplos_fora_cep/prancha_exemplo4_registro_simulado.png)
  - Texto bruto salvo do pipeline real: [`exemplos_fora_cep/exemplo4_texto_extraido.txt`](exemplos_fora_cep/exemplo4_texto_extraido.txt)
- **Métricas reais medidas nessa execução:**
  - Canal vencedor selecionado automaticamente: **`max_rgb`** (superou binarização simples no papel amarelado com sombra)
  - Confiança média OCR: **`90,1%`** (`90,08%`) | Tempo total: **`3,07 s`** (`1,30 s` pré-proc. + `1,78 s` OCR)
  - Score de Integridade (`verificacao.py`): **`0,947`**
  - Classificador Multiclasse: **`certidão / registro cartorial`** (`Identificação / Civil`, confiança **`96%`**)
  - **Ponto didático para destacar na apresentação:** mesmo atingindo 90,1% de confiança, pequenas trocas pontuais em papel amarelado mostram na prática por que o sistema combina pré-processamento, verificador de linhas suspeitas, aprendizado incremental anonimizado e conferência humana na aba `Resultados`.
