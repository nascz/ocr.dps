# Pacote de Apresentação — Relatório Final de Estágio Supervisionado III

**Título:** Sistema OCR: Processamento Inteligente de Documentos  
**Aluno:** Marcus Vinicius do Nascimento  
**Orientador / Supervisor:** Prof. Luciano Zamperetti Wolski  
**Instituição:** Universidade do Estado de Mato Grosso (UNEMAT) — Câmpus Universitário de Barra do Bugres  
**Curso:** Bacharelado em Ciência da Computação | **Disciplina:** Estágio Supervisionado III (**2026/2**)  

> **Regra de Ouro (CEP / LGPD):** Todo este material de apresentação — slides, exemplos visuais, textos extraídos e pasta de demonstração ao vivo — utiliza **exclusivamente documentos sintéticos/fictícios (fora do CEP)**. Nenhum documento pessoal real de cemitério ou de terceiros deve ser exibido na banca.

---

## Parte 1 — Compilado Pronto para PowerPoint (14 Slides)

> **Dica visual para montar os slides:** use fundo claro (`#F8FAFC` ou branco) com títulos em azul-marinho (`#0F172A`) e destaques em azul-ciano (`#0284C7`), verde (`#15803D`) para ganhos medidos e âmbar (`#B45309`) para alertas éticos/privacidade. Fonte recomendada: **Segoe UI** (títulos 28–32 pt, corpo 16–20 pt) e **Consolas** para códigos/terminais.

### Slide 1 — Capa
- **Título Principal:** Sistema OCR: Processamento Inteligente de Documentos
- **Subtítulo:** Consolidação Arquitetural, Visão Computacional com OpenCV e Roteamento Local-First
- **Metadados no rodapé:**
  - Relatório Final de Estágio Supervisionado III (2026/2)
  - Aluno: Marcus Vinicius do Nascimento
  - Orientador: Prof. Luciano Zamperetti Wolski
  - UNEMAT — Câmpus Universitário de Barra do Bugres / Ciência da Computação
- **Elemento visual:** Logo do sistema (`assets/logo_ocr.png`) + selo discreto *"Processamento 100% Local & Privado"*.

---

### Slide 2 — Contextualização e Problema
- **O problema no ambiente acadêmico e administrativo:**
  - Grande volume de documentos recebidos como **fotos de celular** (inclinadas, com sombras, baixa nitidez) ou **PDFs multipágina**.
  - Fluxos manuais de digitalização, classificação e conferência são lentos e sujeitos a erros humanos.
  - Soluções em nuvem oferecem **risco de privacidade/LGPD** quando manipulam documentos com dados pessoais (CPF, notas, registros civis).
- **Pergunta norteadora:** Como construir uma aplicação desktop **rápida, gratuita, tolerante a fotos ruins e 100% local** no hardware disponível?
- **Visual sugerido:** Montagem rápida comparando "Foto torta com sombra + risco de nuvem" vs "Documento retificado + Banco SQLite local".

---

### Slide 3 — Evolução do Projeto (Estágio I → Estágio II → Estágio III)
| Marco | Foco Técnico | Limitações Superadas |
|---|---|---|
| **Estágio I** (2025/2) | Protótipo inicial (77h, 13 módulos, ~2.071 linhas), CLI + GUI básica | Abas recriadas na troca; sem perspectiva/CLAHE; precisão não medida formalmente |
| **Estágio II** (2026/1) | Modularização, SQLite inicial, regex genérico, PyInstaller | Falhava em fotos inclinadas/sombreadas (CER 0,6588); sem PDF nativo; escrita mista CSV |
| **Estágio III** (2026/2) | Engenharia completa (`35` módulos em `codigo/`), OpenCV, Multi-Motor, PDF nativo, KIE, RAG Local-First e 5 abas | **CER caiu de `0,6588` para `0,0077`** (~99,2% acurácia no benchmark sintético) mantendo `~2,48 s/pág.` |

---

### Slide 4 — Objetivos do Estágio Supervisionado III
- **Objetivo Geral:**
  - Consolidar o **Sistema OCR** como plataforma desktop autônoma, rápida e distribuível para leitura, pré-processamento, classificação e extração estruturada de documentos no computador do usuário.
- **Objetivos Específicos (6 pilares entregues):**
  1. **Visão Computacional (OpenCV):** detecção de bordas, homografia, CLAHE, OSD/deskew e binarização Otsu com *lazy evaluation*.
  2. **Arquitetura Multi-Motor (Strategy):** abstração `MotorOCR` integrando `Tesseract`, `Ollama Vision`, `EasyOCR` e `PaddleOCR`.
  3. **Suporte Nativo a PDF:** leitura multipágina (`PyMuPDF` + `pypdf`) sem conversão manual para imagem.
  4. **Base Unificada e Classificação Escolar:** SQLite único (`.ocr_documentos.db`), taxonomia acadêmica e validadores de CPF/notas/datas (`kie.py`).
  5. **Interface Gráfica Consolidada:** 5 abas operacionais persistentes em `CustomTkinter` com escala até `150%`.
  6. **Consulta Contextual Local-First:** RAG vetorial (`FAISS`) + bloqueio rígido de rede externa via **Modo Privado**.

---

### Slide 5 — Fluxograma Geral da Arquitetura e Caminhos do Sistema
- **Objetivo do Slide:** Mostrar de ponta a ponta quais caminhos o documento segue dentro do software.
- **Imagem para colar no slide:**
  - Inserir a imagem pronta em alta resolução: [`fluxograma_sistema_ocr.png`](file:///c:/Users/Marcus/Desktop/projetos/OCR/ocrdocumentos/docs/apresentacao_estagio3/fluxograma_sistema_ocr.png)
- **4 Pontos-chave para destacar em caixa ao lado (se desejar resumir):**
  - **Caminho A (PDF):** extração direta página a página (`[p.1], [p.2]`) via `PyMuPDF`/`pypdf`.
  - **Caminho B (Imagem):** pipeline OpenCV → geração de candidatas → OCR com avaliação preguiçosa e resgate Multi-PSM.
  - **Auditoria + Classificação:** verificação de integridade (`0–1`) + Classificador Multiclasse + KIE com ancoragem no texto bruto.
  - **Roteamento Local-First:** `local_openai` (`:8080`) → `Ollama` (`:11434`) → nuvem *somente* se Modo Privado estiver desligado.

---

### Slide 6 — Pipeline de Visão Computacional (`preprocessamento.py` + `ocr_funcoes.py`)
- **Por que o OCR antigo falhava (65,88% de erro)?** Fotos de celular trazem mesa ao fundo, inclinação projetiva, sombras e rotação 90°/180°/270°.
- **Solução em 6 etapas:**
  1. **Pré-análise óptica:** mede nitidez (`< 95` ativa realce suave), saturação e resolução.
  2. **Detecção de folha & Homografia:** localiza o quadrilátero da página e planifica a perspectiva.
  3. **Padronização de escala & Iluminação:** normaliza para ~300 DPI e equaliza sombras com **CLAHE**.
  4. **Orientação & Deskew:** corrige rotação via EXIF + OSD do Tesseract + projeção de ângulo fino.
  5. **Binarização Otsu & Canais Candidatos:** gera `binaria`, `cinza_normalizada` e `max_rgb`.
  6. **Eficiência e Resgate:**
     - **Passada única TSV** (`image_to_data`) — eliminou chamadas duplicadas ao Tesseract.
     - **Lazy evaluation:** aceita `binaria` direto se confiança ≥ `80%`.
     - **Auto-rotação linguística (`0/90/180/270°`)** + **Resgate Multi-PSM (`--psm 11` / `--psm 6`)** se confiança `< 65%` ou `< 60` chars.

---

### Slide 7 — Exemplo Prático 1 (Fora do CEP): Pré-processamento Antes × Depois
- **Imagem pronta para colar ocupando quase o slide inteiro:**
  - [`prancha_exemplo1_declaracao.png`](file:///c:/Users/Marcus/Desktop/projetos/OCR/ocrdocumentos/docs/apresentacao_estagio3/exemplos_fora_cep/prancha_exemplo1_declaracao.png)
- **Destaques numéricos reais (`resultados/benchmark.csv` — `doc_01_declaracao_var_02.jpg`):**
  - Documento fictício: *Declaração de Matrícula Acadêmica* (`UNTC`, matrícula `2026-987654`).
  - **Estágio II (antigo):** CER = `0,6098` (`39,0%` acurácia) | Folha não detectada | `2,41 s`.
  - **Estágio III (novo):** CER = **`0,0051` (`99,5%` acurácia)** | Folha detectada | **`1,82 s`** | Confiança `91,2%`.

---

### Slide 8 — Arquitetura Multi-Motor & Tratamento de PDFs
- **Padrão Strategy (`codigo/ocr_engines.py`):** interface abstrata `MotorOCR` desacoplada da GUI:
  - **`MotorTesseract` (ativo):** `--oem 3 --psm 3 -l por+eng`, passada única TSV, baixo custo em CPU.
  - **`MotorOllamaVision` (ativo):** leitura multimodal local via Ollama (`qwen3.5:4b`, `keep_alive: 10m`) para layouts complexos.
  - **`MotorEasyOCR` & `MotorPaddleOCR` (opcionais):** implementados na classe `MotorOCR` e no seletor da GUI, com dependências isoladas em `requirements-ocr-extra.txt` e *fallback* seguro com aviso no terminal quando não instalados.
- **Ingestão Nativa de PDFs (`codigo/pdf_tools.py`):**
  - Leitura sequencial multipágina via `PyMuPDF (fitz)` + `pypdf`, preservação de marcadores (`[p.1], [p.2]`) e suporte à tradução de conteúdo sem conversão manual prévia para imagem.

---

### Slide 9 — Classificação Multiclasse, Auditoria KIE e Verificação Pós-OCR
- **Classificador Multiclasse (`codigo/document_classifier.py`):**
  - Camada determinística (regex ponderado com normalização de acentos + *fuzzy matching* via `rapidfuzz` + regras frente/verso + resgate `180°`) + fallback opcional via LLM local.
  - Foco na taxonomia acadêmica (**Histórico Escolar, Declaração de Matrícula, Boletim, Diploma, Certificado, Ata, Requerimento**) além de documentos civis/administrativos.
- **Verificador Pós-OCR (`codigo/verificacao.py`):**
  - Calcula score `0–1` (confiança TSV + tokens plausíveis + ruído de borda) e lista **somente as linhas suspeitas** para eventual revisão por IA (protegida pelo **Guardião de Dígitos**).
- **KIE & Validação Matemática (`codigo/kie.py`):**
  - Extrai campos estruturados (JSON via LLM local ou fallback regex) e realiza **dupla auditoria**:
    1. **Ancoragem:** confere se cada campo extraído realmente consta no texto bruto do OCR (evita alucinações).
    2. **Validadores determinísticos:** dígito verificador de CPF/CNPJ, datas válidas e faixa de notas (`0–10`).

---

### Slide 10 — Exemplo Prático 2 (Fora do CEP): KIE + Classificação em Dados Fictícios
- **Documento fictício usado (`tests/fixtures/historico_escolar.txt`):**
  - Aluno fictício: *João Carlos da Silva Neto* | CPF algorítmico de teste: `529.982.247-25` | UNEMAT — Campus Barra do Bugres.
- **Saída real medida pelo sistema (`uso_llm=False`, determinístico):**
  - **Classificador:** `histórico escolar` | Macro: `Acadêmico / Escolar` | Confiança: **`96%`**
  - **Verificador de Integridade:** score **`0,894`** | Tokens plausíveis: `90,5%`
  - **KIE + Auditoria:** Score de Confiabilidade **`1,000`** | `precisa_revisao = False`
  - **Campos validados:** `cpf -> {'valor': '529.982.247-25', 'ancorado': True, 'valido': True}`, `data_nascimento` e `data_emissao -> {'ancorado': True, 'valido': True}`.
- **Plus (Gestão de Acervo):** Detector de duplicidade (`duplicidade.py`), exportação pré-visualizável em modal (`Exportar CSV` / `Planilha KIE`) e organizador de pastas por classe.

---

### Slide 11 — Persistência Unificada, RAG Local-First e Modo Privado
- **Banco SQLite Unificado (`.ocr_documentos.db`):**
  - 9 tabelas integradas (`documentos`, `textos_extraidos`, `chunks`, `extracoes_kie`, `execucoes`, `avaliacoes`, `sessoes`, `mensagens`, `sqlite_sequence`), garantindo rastreabilidade por execução (provedor, modelo, latência, tokens e motivo de fallback).
- **Busca Semântica / Chat IA (`rag.py` + `vectorstore.py`):**
  - Chunking + embeddings de `768d` (`nomic-embed-text`) indexados via **FAISS** com busca híbrida (semântica + IDF + *fuzzy* OCR) e filtragem de saudações casuais.
- **Roteador Local-First & Privacidade (`llm_router.py`):**
  - Ordem prioritária: **`local_openai` (llama.cpp Vulkan `:8080`) → `Ollama` (`:11434`, `qwen2.5:3b` / `qwen3.5:4b`)** → nuvem apenas se permitida.
  - **Modo Privado ativo (ou `sensivel=True`):** zero requisições externas HTTP saem da máquina (validado por teste automatizado com bloqueio de rede).

---

### Slide 12 — Interface Gráfica Consolidada (5 Abas) e Qualidade de Software
- **Interface Desktop (`CustomTkinter`, tema escuro unificado, escala `90%–150%`):**
  1. **Processar:** seleção visual, motor OCR, toggles de pré-análise/IA, log em console `Consolas`, barra de progresso e importação de PDF/pastas.
  2. **Resultados:** visualização lado a lado (*Texto Extraído* × *Ficha Estruturada & Auditoria KIE*), botão `Atualizar`, `Refinar com IA` assíncrono (sem travar GUI) e `Exportar JSON`.
  3. **Histórico:** busca textual no acervo SQLite, exclusão sincronizada e exportação com modal prévio (`CSV` e `Planilha KIE`).
  4. **Chat IA:** seletor de modelo Ollama, botão `Ligar Ollama`, histórico contextual RAG e indicador de provedor ativo.
  5. **Estatísticas:** Dashboard desenhado em `Canvas` com distribuição por macro-categorias, saúde dos provedores, métricas de benchmark e botão de diagnóstico.
- **Garantia de Qualidade Executada Hoje (`02/12/2026`):**
  - **Suíte `pytest tests/` (`.venv`):** **`45/45` testes aprovados (`100%`) em `13,45 s`** (superando os `15` inicialmente previstos no relatório escrito).
  - **Avaliador Geral (`scripts/avaliar_sistema.py`):** **`98/100` pontos (Conceito A — Excelente)** na `.venv` (`100/100` com `FAISS` no Python do sistema).

---

### Slide 13 — Resultados Consolidados: Benchmark OCR (Estágio II × Estágio III)
- **Dataset Sintético Controlado (`9` fotos simulando perspectiva, mesa ao fundo, rotação `90°`, sombras e ruído JPEG):**

| Métrica Medida (`resultados/benchmark.csv`) | Estágio II (Antigo) | Estágio III (Novo) | Ganho / Impacto |
|---|:---:|:---:|---|
| **CER Médio (Taxa de Erro de Caractere)** | `0,6588` | **`0,0077`** *(0,0094 no rel.)* | **Queda de ~98,8% no erro** |
| **Acurácia de Caracteres** | `34,12%` | **`99,23%`** | **+65,1 pontos percentuais** |
| **Confiança Média Tesseract** | `55,7%` | **`91,5%`** | **+35,8 pontos percentuais** |
| **Detecção de Folha (OpenCV)** | `0 / 9 (0%)` | **`9 / 9 (100%)`** | Retificação total do quadro |
| **Tempo Médio por Imagem** | `2.470,2 ms` (`2,47 s`) | **`2.481,8 ms` (`2,48 s`)** | Praticamente neutro (< 8 s e < 15 s) |
| **Critério de Aceite (`< 15s` e `≥ 85%`)** | `1 / 9 (11,1%)` | **`9 / 9 (100%)`** | **100% aprovado no benchmark** |

*(Observação adicional de desempenho: no exemplo mais severo com rotação `90°`, `doc_03_termo_var_03.jpg`, o CER caiu de `0,9493` para `0,0000` — acurácia de `100%` em `2,83 s`.)*

---

### Slide 14 — Discussão Metodológica, Questão Ética (CEP/LGPD) e Trabalhos Futuros
- **1. Transparência sobre Dados Pessoais, CEP e Documentos de Cemitério:**
  - **Declaração formal:** nenhum documento pessoal real do cemitério ou de terceiros faz parte dos exemplos, da base demonstrativa nem dos resultados apresentados nesta defesa, respeitando integralmente as normas do **Comitê de Ética em Pesquisa (CEP)** e a **LGPD**.
  - **Por que não foram usadas certidões de óbito históricas reais da base desejada?**
    - Não houve tempo hábil dentro do semestre letivo para submissão ética, autorização institucional e acesso formal à *database* oficial contendo certidões de óbito antigas.
  - **O que o contato técnico com fotos reais ensinou ao projeto (Discussão Técnica):**
    - Fotos desafiadoras de arquivos físicos apresentam **papel amarelado/envelhecido, sombras desiguais, carimbos sobrepostos, baixa nitidez e texto esparso** — problemas idênticos aos simulados no **Exemplo Sintético 4**.
    - Esse diagnóstico físico motivou diretamente: (a) seleção automática de canal (`binaria` / `cinza_normalizada` / `max_rgb`), (b) resgate **Multi-PSM (`--psm 11 / 6`)**, (c) verificador de integridade (`verificacao.py`) e (d) **Modo Privado Local-First** (para viabilizar futuro uso seguro dentro de acervos autorizados sem vazar dados).
- **2. Limitações Atuais e Trabalhos Futuros:**
  - Formalizar tramitação no **CEP** para validação quantitativa com amostra oficial de certidões históricas antigas.
  - Habilitar `EasyOCR` e `PaddleOCR` em ambiente com aceleração dedicada e expandir avaliação com mais fotos reais impressas fictícias.
  - Evoluir para o escopo do **TCC**: avaliação comparativa formal entre motores OCR e estudos mais amplos do RAG híbrido.
- **Inserir imagem do Exemplo 4 lado a lado:** [`prancha_exemplo4_registro_simulado.png`](file:///c:/Users/Marcus/Desktop/projetos/OCR/ocrdocumentos/docs/apresentacao_estagio3/exemplos_fora_cep/prancha_exemplo4_registro_simulado.png)

---

## Parte 2 — Roteiro Específico de Apresentação (12 a 15 Minutos)

### A. Checklist Obrigatório **10 Minutos Antes** da Apresentação (Anti-Acidentes!)
1. **Regra de Privacidade ao Vivo (MUITO IMPORTANTE):**
   - Nunca abra na frente do projetor pastas pessoais ou capturas antigas com documentos reais.
   - Se for fazer demonstração ao vivo no programa, selecione na aba **Processar → Escolher Outra Pasta** a pasta limpa criada para você:
     `c:\Users\Marcus\Desktop\projetos\OCR\ocrdocumentos\docs\apresentacao_estagio3\pasta_demo_limpa\`
     Ela contém **apenas 4 imagens 100% sintéticas e fora do CEP**!
   - *(Dica extra: se quiser limpar o histórico antigo da tela antes da banca para não aparecer nenhum nome antigo na aba Histórico/Resultados, faça backup de `.ocr_documentos.db` em `backups/` ou use o botão de limpeza/nova base só com os 4 exemplos sintéticos antes de projetar a tela.)*
2. **Garantir IA Local Online (`Ollama`):**
   - Abra o Ollama antes da banca (ou clique em `IA Local: Offline` no topo da GUI / `Ligar Ollama` no `Chat IA`).
   - Deixe selecionado o modelo **`qwen2.5:3b`** no `Chat IA` (ele é muito mais rápido — ~1,5 s — na RX 7600 / CPU do que o `qwen3.5:4b`, evitando espera na frente do avaliador!).
3. **Executar via `.venv`:**
   - Rode `.\.venv\Scripts\python.exe run_gui.py` (na `.venv`, `45/45` testes passam e `customtkinter` abre sem erro de Tk).
   - Teste a **Escala UI (`115%` ou `130%`)** no topo direito caso o projetor da sala tenha resolução menor.

---

### B. Roteiro Slide a Slide (Com Tempo e Fala-Guia)

| Tempo | Slides | Objetivo na Banca |
|---|---|---|
| **0:00 – 1:30** | **1 e 2** | Abertura firme, contexto do problema e motivação de processamento local |
| **1:30 – 3:30** | **3 e 4** | Mostrar evolução Estágio I→II→III e os 6 objetivos específicos |
| **3:30 – 5:30** | **5 e 6** | Explicar o **Fluxograma** e o pipeline OpenCV passo a passo |
| **5:30 – 7:00** | **7** | Impacto visual com o **Exemplo Sintético 1** (`0,6098 → 0,0051`) |
| **7:00 – 9:30** | **8, 9, 10, 11 e 12** | Arquitetura Multi-Motor, PDF, Classificador, KIE, RAG Local-First e as 5 abas (ou mini demo rápida) |
| **9:30 – 11:30** | **13** | Consolidado numérico do benchmark e dos `45/45` testes |
| **11:30 – 14:00** | **14** | Discussão madura sobre **CEP/LGPD, fotos de estudo vs falta de acesso à base de certidões antigas**, **Exemplo 4** e encerramento |

#### O que falar em cada etapa:
- **Slides 1–2 (Abertura):**
  > *"Boa noite, professor. Meu nome é Marcus Vinicius e apresento o encerramento do Estágio Supervisionado III na UNEMAT, com o projeto Sistema OCR: Processamento Inteligente de Documentos. O sistema nasceu para resolver um gargalo real: converter fotos de celular muitas vezes tortas, com sombras e PDFs multipágina em texto pesquisável e estruturado, sem depender de nuvem paga e preservando a privacidade dos dados."*
- **Slides 3–4 (Evolução e Objetivos):**
  > *"No Estágio II tínhamos a estrutura inicial, mas o OCR falhava muito em fotos reais com perspectiva ou baixa iluminação — chegando a 65,88% de erro de caractere — e não líamos PDFs direto. No Estágio III, refizemos a engenharia: são hoje 35 módulos em Python, pipeline OpenCV completo, arquitetura Multi-Motor, suporte a PDF multipágina, classificação acadêmica, auditoria KIE e busca local via RAG."*
- **Slides 5–6 (Fluxograma + OpenCV — olho no diagrama!):**
  > *"Aqui no fluxograma temos todos os caminhos que um arquivo segue. Se entra um PDF, vai pelo caminho 2A com PyMuPDF folha a folha. Se entra foto de celular, vai pelo caminho 2B no OpenCV: detecta os quatro cantos da folha, aplica homografia para planificar, corrige iluminação com CLAHE, detecta orientação via OSD/deskew e gera versões candidatas. Para não perder tempo de CPU, aplicamos avaliação preguiçosa: testamos a imagem binária em passada única no Tesseract; só se a confiança cair abaixo de 80% avaliamos outras candidatas, e abaixo de 65% acionamos auto-rotação linguística e resgate Multi-PSM."*
- **Slide 7 (Exemplo 1 Antes × Depois):**
  > *"Esse resultado visual resume o ganho prático em um documento sintético fora do CEP. A foto inclinada com sombra tinha erro de 60,98% no sistema antigo. Após detecção da folha, perspectiva e CLAHE, o erro caiu para 0,51% — 99,5% de acurácia em apenas 1,82 segundo."*
- **Slides 8–11 (Multi-Motor, KIE, RAG e Modo Privado):**
  > *"Além do Tesseract, estruturamos o padrão Strategy em `ocr_engines.py` com suporte ao Ollama Vision e interface pronta para EasyOCR e PaddleOCR. Extraído o texto, ele passa por verificação de integridade (que aponta apenas linhas ruidosas), pelo Classificador Multiclasse e pelo módulo KIE. Um diferencial importante contra alucinação de IA é a checagem de ancoragem e os validadores matemáticos: o sistema verifica se o CPF e as datas são válidos e se realmente existem no texto bruto extraído. Tudo vai para um único SQLite e alimenta o Chat RAG via FAISS com roteamento Local-First e trava rígida no Modo Privado."*
- **Slides 12–13 (GUI + Resultados + Demo Rápida de 60 segundos):**
  > *"A interface conta com 5 abas e `45/45` testes automatizados aprovados em `pytest` (`98/100` na avaliação geral do sistema). No benchmark controlado de 9 imagens sintéticas, reduzimos o CER médio de `0,6588` para `0,0077` mantendo `~2,48 segundos` por página e atingindo `100%` dos critérios de tempo e acurácia."*  
  *(Se o professor quiser ver o programa rodando, abra a aba **Processar**, escolha `pasta_demo_limpa/` e clique em **Processar Seleção** em `doc_01_declaracao_var_02.jpg`, depois mostre rapidamente a aba **Resultados** com a Ficha KIE e o **Dashboard** em Estatísticas.)*
- **Slide 14 (O Ponto Alto da Discussão — CEP, Cemitério e Certidões Antigas):**
  > *"Por fim, trago uma discussão metodológica e ética fundamental para este relatório. Originalmente, havia interesse em avaliar o sistema sobre certidões de óbito mais antigas; porém, não houve tempo hábil dentro do estágio para tramitação ética no CEP e acesso formal à database oficial desse acervo. Além disso, pelas regras do CEP e da LGPD, nenhum documento pessoal real de cemitério pode ser utilizado como exemplo público nesta apresentação ou na base demonstrativa — por isso declaramos explicitamente que todos os exemplos expostos são 100% sintéticos e fictícios.*  
  > *Mesmo assim, as características físicas desafiadoras de fotografias antigas — papel amarelado, sombra lateral, carimbos e baixa nitidez, como simulei neste Exemplo 4 fora do CEP — guiaram tecnicamente o projeto: foi exatamente para esses cenários que implementamos a escolha do canal `max_rgb`, o resgate Multi-PSM e principalmente o Modo Privado Local-First, deixando a ferramenta tecnicamente pronta caso venha a ser autorizada no futuro via CEP."*

---

### C. Respostas Prontas se a Banca Perguntar (Perguntas Difíceis)
1. **"Por que você não trouxe resultados com documentos reais de cemitério ou certidões de óbito antigas?"**
   - *Resposta:* *"Porque envolvem dados pessoais/sensíveis sujeitos às normas do CEP e da LGPD, e não houve prazo hábil no calendário do estágio para obter autorização formal de acesso à base histórica oficial. Pela regra ética, todos os dados pessoais reais ficaram fora dos exemplos e dos resultados publicados; porém, simulamos o mesmo comportamento físico — papel amarelado, sombra diagonal, perspectiva e carimbo — no Exemplo Sintético 4, alcançando 90,1% de confiança em 3,07 segundos."*
2. **"Os motores EasyOCR e PaddleOCR rodam hoje nessa apresentação?"**
   - *Resposta transparente:* *"A arquitetura Strategy (`MotorOCR`) e os seletores da interface já estão implementados e testados para os quatro motores. Neste notebook Windows com GPU AMD (RX 7600), deixamos instalados e ativos por padrão o `Tesseract` e o `Ollama Vision`, mantendo `EasyOCR` e `PaddleOCR` isolados em `requirements-ocr-extra.txt` pelo alto volume de dependências PyTorch/Paddle. Quando selecionados sem estarem instalados, a interface avisa o usuário no log e executa fallback seguro para o Tesseract sem quebrar o processo."*
3. **"Por que o documento escrito cita `15` testes e `CER 0,0094`, e você mostrou `45` testes e `CER 0,0077`?"**
   - *Resposta:* *"Porque após a entrega do texto-base do relatório, fechamos os últimos refinamentos da suíte de validação: expandimos os testes unitários e de integração até 45 casos (`test_kie.py`, `test_router.py`, `test_motores.py`, `test_rag.py`, `test_gui_smoke.py`, `test_classifier_history.py`, `test_metricas.py`) e reexecutamos o benchmark em `resultados/benchmark.csv`, obtendo `0,0077` — todas as medições confirmam menos de 1% de erro médio no conjunto sintético."*
4. **"Como você garante que a IA não 'inventa' um CPF ou uma nota no KIE?"**
   - *Resposta:* *"Por duas travas determinísticas em `codigo/kie.py`: primeiro, a função de ancoragem verifica se o valor retornado pela IA ou regex realmente aparece no texto bruto do OCR; segundo, validadores matemáticos conferem os dígitos verificadores do CPF/CNPJ, validade de datas e faixa numérica de notas (`0–10`). Se falhar em qualquer regra, `precisa_revisao` vai para `True` e o sistema alerta o operador."*

---

## Parte 3 — Fluxograma Geral (Mermaid Editável)

*(Você pode usar este diagrama como código-fonte em Markdown ou colar a imagem pronta [`fluxograma_sistema_ocr.png`](file:///c:/Users/Marcus/Desktop/projetos/OCR/ocrdocumentos/docs/apresentacao_estagio3/fluxograma_sistema_ocr.png) diretamente no PowerPoint.)*

```mermaid
flowchart TD
    IN(["Entrada: Foto Celular / Imagem / PDF Multipágina\n(Regra CEP: apenas amostras sintéticas na demonstração)"]) --> DEC{Tipo de Arquivo?}

    DEC -->|PDF| PDF["2A. pdf_tools.py (PyMuPDF + pypdf)\nExtrai folha a folha [p.1], [p.2] + Tradução opcional"]
    DEC -->|Imagem| CV["2B. Pré-processamento OpenCV (preprocessamento.py)\nPré-análise óptica -> Contorno/Homografia -> 300 DPI\n-> CLAHE -> EXIF/OSD + Deskew -> Otsu (binária, cinza, max_rgb)"]

    CV --> MOT{"3. MotorOCR (Strategy)\nocr_engines.py"}
    MOT -->|Padrão CPU| TESS["Tesseract Passada Única (TSV)\n• Lazy eval >= 80%\n• Auto-rotação 0/90/180/270°\n• Resgate Multi-PSM (11/6) se < 65%"]
    MOT -->|Multimodal| VIS["Ollama Vision (qwen3.5:4b)"]
    MOT -->|Opcionais*| OPT["EasyOCR / PaddleOCR\n(fallback seguro -> Tesseract)"]

    TESS --> VER["4. Verificação (verificacao.py)\nScore 0-1 + Linhas suspeitas\n+ Revisão IA opcional c/ Guardião de Dígitos"]
    VIS --> VER
    OPT --> VER

    PDF --> CLS["5. Classificador Multiclasse + Duplicidade + KIE\n• Regex + Fuzzy + LLM local\n• Extração JSON/Regex + Ancoragem + CPF/Notas/Datas"]
    VER --> CLS

    CLS --> DB[("6. Persistência SQLite + Vetores\n.ocr_documentos.db (9 tabelas)\nChunks + Embeddings 768d + FAISS")]
    DB --> GUI["7. GUI CustomTkinter (5 Abas)\nProcessar | Resultados | Histórico | Chat IA | Estatísticas\n+ Exportação CSV / Planilha KIE / Organizador"]

    LLM["8. Roteador Local-First (llm_router.py)\nlocal_openai (:8080) -> Ollama (:11434) -> Nuvem*\n• Modo Privado / sensivel=True: ZERO chamadas externas\n• Sem local? bloqueado_privacidade ou Fallback Regex\n• Log de latência/tokens em execucoes"]
    VER <-->|Revisão fiel| LLM
    CLS <-->|Classif./KIE| LLM
    GUI <-->|Chat RAG| LLM
```

---

## Parte 4 — Dossiê de Exemplos 100% Sintéticos (Fora do CEP)

### Exemplo 1 — Foto Distorcida com Sombra (`doc_01_declaracao_var_02.jpg`)
- **Fonte:** `dataset/imagens/doc_01_declaracao_var_02.jpg` (fictício, gerado por `scripts/gerar_dataset_sintetico.py`)
- **Prancha visual:** [`prancha_exemplo1_declaracao.png`](file:///c:/Users/Marcus/Desktop/projetos/OCR/ocrdocumentos/docs/apresentacao_estagio3/exemplos_fora_cep/prancha_exemplo1_declaracao.png)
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
  - Imagem degradada simulada: [`exemplo4_registro_simulado_envelhecido.jpg`](file:///c:/Users/Marcus/Desktop/projetos/OCR/ocrdocumentos/docs/apresentacao_estagio3/exemplos_fora_cep/exemplo4_registro_simulado_envelhecido.jpg)
  - Prancha Antes × Depois + Texto extraído: [`prancha_exemplo4_registro_simulado.png`](file:///c:/Users/Marcus/Desktop/projetos/OCR/ocrdocumentos/docs/apresentacao_estagio3/exemplos_fora_cep/prancha_exemplo4_registro_simulado.png)
  - Texto bruto salvo do pipeline real: [`exemplo4_texto_extraido.txt`](file:///c:/Users/Marcus/Desktop/projetos/OCR/ocrdocumentos/docs/apresentacao_estagio3/exemplos_fora_cep/exemplo4_texto_extraido.txt)
- **Métricas reais medidas nessa execução:**
  - Canal vencedor selecionado automaticamente: **`max_rgb`** (superou binarização simples no papel amarelado com sombra)
  - Confiança média OCR: **`90,1%`** (`90,08%`) | Tempo total: **`3,07 s`** (`1,30 s` pré-proc. + `1,78 s` OCR)
  - Score de Integridade (`verificacao.py`): **`0,947`**
  - Classificador Multiclasse: **`certidão / registro cartorial`** (`Identificação / Civil`, confiança **`96%`**)
  - **Ponto didático para destacar na apresentação:** mesmo atingindo 90,1% de confiança, pequenas trocas pontuais em papel amarelado (`0042` → `0842`/`9042`, `Condição` → `Condi¢ao`) mostram na prática por que o sistema combina pré-processamento, verificador de linhas suspeitas e conferência humana na aba `Resultados`.
