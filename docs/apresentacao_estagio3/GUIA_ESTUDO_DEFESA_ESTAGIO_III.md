# Guia Completo de Estudo, Defesa e Apoio Técnico — Estágio Supervisionado III

**Projeto:** Sistema OCR: Processamento Inteligente de Documentos  
**Acadêmico:** Marcus Vinicius do Nascimento  
**Orientador / Supervisor:** Prof. Luciano Zamperetti Wolski  
**Instituição:** Universidade do Estado de Mato Grosso (UNEMAT) — Câmpus Universitário de Barra do Bugres  
**Curso:** Bacharelado em Ciência da Computação | **Modalidade da Apresentação:** Defesa Online (Tela Compartilhada)

> **Nota de Consolidação Final:** Todos os números abaixo estão sincronizados com a validação final na branch `main`: **`95` testes automatizados aprovados (`95 passed` em `pytest tests/`, incluindo `test_preprocessamento.py`, `test_selectivity_fallback.py`, `test_aprendizado.py`, `test_acceptance_e2e.py` e os 10 testes de fronteira/concorrência/LGPD/seletividade em `test_gate2_regressions.py`)**, avaliador `scripts/avaliar_sistema.py` em **`88/100`** na `.venv` / **`92/100` (Conceito A)** com `FAISS` no Python do sistema (chegando a **`98–100/100`** com acervo RAG+KIE indexado), e benchmark sintético consolidado em **`CER 0,6588 → 0,0077`** (**`99,23%`** de acurácia, mediana **`~2,16 s`**, média `~2,48 s/pág.`, **`9/9`** folhas detectadas e **`9/9`** no critério `< 15 s` e `>= 85%`) — além de **`CER 0,0189`** (**`98,11%`** de acurácia, mediana **`2,12 s`**, **`9/9`** aprovados) na revalidação final pós-correções de homografia.

---

## Sumário

1. [Contexto da Apresentação Online & Mensagem Central](#1-contexto-da-apresentação-online--mensagem-central)
2. [Esclarecimento Objetivo — Existe Função Web / HTML no Código?](#2-esclarecimento-objetivo--existe-função-web--html-no-código)
3. [Explicação Técnica Concreta e Sem Ambiguidades (O Quê, Como no Código e Por Quê)](#3-explicação-técnica-concreta-e-sem-ambiguidades)
4. [Banco de Perguntas e Respostas para a Defesa (20 Q&As)](#4-banco-de-perguntas-e-respostas-para-a-defesa-20-qas)
5. [Perguntas Pertinentes para Levar ao Prof. Luciano Zamperetti Wolski](#5-perguntas-pertinentes-para-levar-ao-prof-luciano-zamperetti-wolski)
6. [Método Estruturado e Prático de Estudo para a Apresentação Online](#6-método-estruturado-e-prático-de-estudo-para-a-apresentação-online)

---

## 1. Contexto da Apresentação Online & Mensagem Central

### 1.1 A Tese Central em Uma Frase
> *"Construímos uma plataforma desktop 100% local-first que recupera fotos irregulares de celular com OpenCV, prioriza tipos documentais civis e escolares com fallback multi-motor blindado contra loops, audita extrações de IA por ancoragem e matemática (Módulo-11), aprende incrementalmente de forma anonimizada (LGPD) e indexa o acervo em RAG vetorial sem vazar dados sensíveis para a nuvem."*

### 1.2 Hardware Alvo e Realidade de Execução
- **Estação de referência:** Windows, **Ryzen 5 8600**, **16 GB RAM**, **AMD Radeon RX 7600 (8 GB VRAM)**.
- **Implicação prática:** Como GPUs AMD no Windows têm suporte CUDA ausente e frameworks pesados como PyTorch/Paddle podem cair para CPU ou exigir instalações volumosas, a arquitetura foi desenhada para:
  1. Ser **leve e imediata no padrão** (`Tesseract` em CPU + `OpenCV` + `PyMuPDF`/`pypdf` + `CustomTkinter` desktop);
  2. Suportar **modelos locais eficientes** via `Ollama` (`qwen2.5:3b` para resposta rápida em ~1,5 s e `qwen3.5:4b` para visão multimodal) ou servidor `llama-server` com aceleração **Vulkan** na RX 7600 (`:8080`);
  3. Isolar dependências neurais pesadas (`EasyOCR` e `PaddleOCR`) em `requirements-ocr-extra.txt`, mantendo o padrão *Strategy* pronto sem travar a máquina do usuário.

### 1.3 Seletividade Documental (Escopo Prioritário)
O sistema deixou de operar apenas de forma genérica e passou a priorizar explicitamente duas grandes famílias em `codigo/document_classifier.py` (`TIPOS_PRIORITARIOS`) e `codigo/kie.py`:
1. **Documentos Civis / Identificação:** CPF / Comprovante Cadastral, RG / Identidade, Certidão de Nascimento, Certidão de Casamento, Certidão de Óbito e Certidão / Registro Cartorial.
2. **Documentos Acadêmicos / Escolares:** Histórico Escolar, Declaração de Matrícula, Boletim, Certificado de Conclusão, Diploma, Declaração de Frequência, Ata de Resultados, Requerimento Acadêmico, Atividade / Avaliação e Trabalho Acadêmico / TCC.

Entradas que não atingem evidência mínima no catálogo (`LIMIAR_RECONHECIMENTO_PADRAO = 0.45` ou texto `< 10` alfanuméricos) são explicitamente classificadas como **`"documento não reconhecido"`** (`escopo="nao_reconhecido"`) e encaminhadas para inspeção com motor visual alternativo (ex.: `ollama_vision`) sob orçamento rígido de tempo e tentativas.

---

## 2. Esclarecimento Objetivo — Existe Função Web / HTML no Código?

**Resposta curta e direta para a banca:** **Não.** O sistema é **exclusivamente uma aplicação desktop local** em Python (`CustomTkinter` + `Tkinter`). Não existe servidor web, porta de escuta HTTP, rota `/` ("dar barra em uma função") nem geração de interface HTML/CSS/JS em nenhum módulo ativo.

### Evidências Verificáveis no Código-Fonte
1. **Interface Gráfica 100% Desktop:**
   - `run_gui.py` (linhas 26–72) inicializa `customtkinter.CTk()`, exibe a `SplashScreen` (`codigo/splash.py`) e constrói a janela `OCRguiModerna` (`codigo/gui_ocr.py`).
   - As 5 abas (**Processar**, **Resultados**, **Histórico**, **Chat IA**, **Estatísticas**) são widgets nativos desktop (`CTkFrame`, `CTkTabview`, `DarkScrolledText`, `tk.Canvas`).
2. **Bibliotecas HTTP usadas apenas como CLIENTE (nunca servidor):**
   - `codigo/llm_router.py`: utiliza `httpx` e `openai` apenas para **enviar requisições de saída** para APIs locais (`http://127.0.0.1:8080/v1`, `http://127.0.0.1:11434/api/chat`) ou provedores externos quando autorizados.
   - `codigo/ocr_engines.py`: `MotorOllamaVision` consome `GET /api/tags` e `POST /api/chat` no Ollama local via `httpx`.
   - `codigo/embeddings.py`: consome `POST /api/embed` e `GET /api/tags` no Ollama local via `httpx`.
   - `codigo/auto_updater.py`: usa `urllib.request` para consultar atualizações no GitHub Releases. O método `open_releases_page()` (linha 256–258) chama `webbrowser.open(GITHUB_RELEASES_URL)` apenas para abrir a página externa de releases no navegador do sistema — e sequer é um servidor local.
3. **Menção Histórica Descartada:**
   - Apenas o script antigo `scripts/legado/gerar_relatorio.py` (abril/2026, linhas 198–199 e 265) citava *"FastAPI ❌ / Endpoints ❌"* como ideia antiga de roadmap que **nunca foi implementada**.
4. **Exportações:**
   - O sistema exporta apenas arquivos locais **`.txt`, `.csv` e `.json`** (`codigo/exportacao.py`, `codigo/history.py`, `codigo/metricas.py`, `codigo/results_viewer.py`).

> **Como responder se o orientador perguntar:** *"Professor, auditamos todo o código-fonte: não há Flask, FastAPI, Django nem rotas HTTP/HTML. O sistema é 100% desktop em CustomTkinter; `httpx` e `urllib` atuam apenas como clientes HTTP para conversar com o servidor local do Ollama/`llama-server` ou checar releases no GitHub."*

---

## 3. Explicação Técnica Concreta e Sem Ambiguidades

Esta seção traduz cada sigla, algoritmo e decisão arquitetural em três respostas objetivas: **O quê é**, **Como está implementado no código** e **Por quê foi adotado**.

---

### 3.1 `PSM` e `OEM` do Tesseract (`--oem 3 --psm 3 / 6 / 11`)
- **O quê é:** Parâmetros de linha de comando do motor Tesseract OCR.
  - **`OEM` (*OCR Engine Mode*):** `--oem 3` seleciona o modo padrão automático combinando o motor neural LSTM (*Long Short-Term Memory*, padrão moderno do Tesseract 4/5) com compatibilidade legada quando necessário.
  - **`PSM` (*Page Segmentation Mode*):** define **como o Tesseract segmenta a página em blocos, linhas e palavras** antes de reconhecer os caracteres:
    - **`--psm 3`**: segmentação automática completa da página (padrão para folhas A4/declarações com múltiplos parágrafos).
    - **`--psm 6`**: assume um **bloco único uniforme de texto** (ideal quando o recorte tem texto denso contínuo e o `--psm 3` fragmenta demais).
    - **`--psm 11`**: **texto esparso** (*sparse text* — procura o máximo de texto possível em qualquer ordem espacial, ignorando estrutura rígida de parágrafos).
- **Como funciona no código:**
  - Em `codigo/ocr_funcoes.py` (`_executar_tesseract`, linha 537) e `codigo/ocr_engines.py` (`MotorTesseract`, linha 57), o padrão é `--oem 3 --psm 3 -l por+eng`.
  - Se o resultado inicial ficar abaixo do limiar de resgate (`melhor_conf < 65.0` ou `len(texto_limpo) < 60`, linhas 713–749 de `ocr_funcoes.py`), o sistema dispara o **Resgate Multi-PSM** testando `--psm 11` e `--psm 6` sobre as versões `binaria`, `cinza_normalizada` e `max_rgb`, aceitando a leitura que elevar o score composto ou recuperar ganho real de texto. Se ainda ficar `< 40` caracteres, tenta `original_psm6` na imagem original (linha 751).
- **Por quê:** Documentos como **RG, CNH, certidões com carimbos e tabelas** possuem caixas espalhadas e linhas fora de alinhamento. O `--psm 3` frequentemente descarta caixas laterais ou campos isolados; o `--psm 11` resgata rótulos esparsos e o `--psm 6` recupera blocos densos sem depender de layout rígido.

---

### 3.2 `CLAHE` (*Contrast Limited Adaptive Histogram Equalization*)
- **O quê é:** Equalização de histograma adaptativa com limite de contraste. Diferente da equalização global (que estoura o brilho da folha inteira quando há um canto escuro), o CLAHE divide a imagem em pequenos blocos (*tiles*, ex.: `8×8`) e equaliza o contraste **localmente**, limitando o ganho máximo (`clipLimit`) para não amplificar ruído de papel ou granulação JPEG.
- **Como funciona no código:** `codigo/preprocessamento.py` usa CLAHE em duas funções especializadas para documentos difíceis:
  - `binarizar_adaptativo_suave` (linhas 200–207): `cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))` seguido de `cv2.bilateralFilter(eq, 5, 35, 35)` e limiarização adaptativa Gaussiana (`blockSize=31, C=12`).
  - `suavizar_bilateral_clahe` (linhas 217–221): `bilateralFilter(cinza, 7, 45, 45)` + `cv2.createCLAHE(clipLimit=1.5, tileGridSize=(8, 8))`, gerando o candidato `bilateral_clahe` para fotos com sombras ou fundo texturizado (`documento_texturizado` / `foto_sombra`).
  - Complementarmente, `normalizar_iluminacao` (linhas 331–351) estima o mapa de fundo com fechamento morfológico (`MORPH_CLOSE` com elipse proporcional) + `medianBlur` e executa `cv2.divide(cinza, fundo, scale=255)` para remover gradientes de sombra.
- **Por quê:** Fotos de celular têm iluminação desigual (sombra da mão ou do celular sobre metade da folha). Sem normalização + CLAHE, metade da página fica cinza-escuro e a binarização apaga letras ou cria manchas pretas gigantes.

---

### 3.3 `Otsu` (Limiarização Automática de Otsu)
- **O quê é:** Método clássico de binarização global (Nobuyuki Otsu, 1979) que analisa o histograma de intensidades (`0–255`) e escolhe automaticamente o limiar $T$ que **minimiza a variância intra-classe** (ou maximiza a variância inter-classe $\sigma_B^2(T) = \omega_0(T)\omega_1(T)[\mu_0(T)-\mu_1(T)]^2$) entre pixels de fundo (papel) e frente (tinta).
- **Como funciona no código (`codigo/preprocessamento.py`):**
  1. **Na detecção de contorno da folha (`detectar_documento`, linhas 275–285 — Estratégia B):** quando a Estratégia A (bordas `Canny`) falha em encontrar um quadrilátero válido, o código aplica `cv2.threshold(cinza, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)` seguido de fechamento morfológico `MORPH_CLOSE` (`15×15`) para isolar uma folha clara sobre mesa escura.
  2. **Na geração da imagem binária (`binarizar`, linhas 461–466):** após suavização `GaussianBlur(3×3)`, aplica `THRESH_BINARY + THRESH_OTSU` sobre a imagem já normalizada em iluminação (`norm`).
- **Por quê:** O limiar fixo (ex.: `127`) falha assim que muda a exposição da câmera. Como `normalizar_iluminacao` já deixou o fundo uniforme, o histograma se torna bimodal (fundo claro vs texto escuro), tornando o Otsu rápido e preciso.

---

### 3.4 `OSD` (*Orientation and Script Detection*), EXIF, Auto-Rotação e *Deskew*
- **O quê são:** Quatro camadas complementares para garantir que o texto fique na horizontal e de cabeça para cima:
  1. **EXIF (`ImageOps.exif_transpose`):** lê a tag de orientação gravada pelo acelerômetro do celular no arquivo JPEG/PNG (`carregar_bgr`, linha 40).
  2. **OSD (`pytesseract.image_to_osd`):** módulo do Tesseract que analisa a geometria das linhas/ascendentes/descendentes para detectar rotações múltiplas de **90°, 180° ou 270°** e o alfabeto predominante.
  3. **Auto-Rotação por Plausibilidade Linguística (`avaliar_plausibilidade_orientacao` + `_descobrir_melhor_rotacao_plausivel`):** fallback inteligente quando o OSD erra ou não tem confiança suficiente.
  4. **Deskew fino (`estimar_inclinacao`):** corrige pequenas inclinações residuais de até `±10°`.
- **Como funciona no código:**
  - `corrigir_rotacao_osd` (`preprocessamento.py`, linhas 433–457): reduz a imagem para no máximo `1800 px`, roda `image_to_osd(..., timeout=8)` e só rotaciona se `orientation_conf >= MIN_CONFIANCA_OSD (3.0)`, evitando girar documentos por falso positivo.
  - `estimar_inclinacao` (`preprocessamento.py`, linhas 469–497): testa ângulos de `-10°` a `+10°` em passos de `0.5°` e calcula a **variância da soma horizontal de pixels pretos por linha** (`np.var(rot.sum(axis=1))`). Quando as linhas de texto estão perfeitamente horizontais, há alternância nítida entre linhas cheias de texto e espaços em branco entre linhas → variância máxima.
  - `_descobrir_melhor_rotacao_plausivel` (`ocr_funcoes.py`, linhas 217–284): se a leitura a `0°` tiver baixa plausibilidade em português (poucas palavras do `_VOCAB_ANCORA_PT` como `nome`, `cpf`, `certidao`, `universidade`), testa miniaturas (`<= 1100 px`) a `180°` (primeiro, pois é o erro mais comum em RG/CPF), `90°` e `270°`, aceitando a rotação se o score linguístico subir `>= 12.0` ou ganhar `>= 2` palavras-âncora.
- **Por quê:** O OSD falha com frequência em documentos curtos (como cartão CPF ou RG frente/verso) ou com pouco texto; a dupla OSD + plausibilidade linguística + deskew por projeção resolve desde rotação de 90°/180° até inclinação leve de 1,5°.

---

### 3.5 `Homografia` / Correção de Perspectiva — Por Que Esticava e Como Foi Corrigido
Esta é uma das perguntas técnicas mais importantes da revisão (**R1**).

- **O quê é:** Uma **homografia planar** é uma matriz $3 \times 3$ ($H$) com 8 graus de liberdade que mapeia pontos de um plano (a folha fotografada em ângulo oblíquo na mesa) para outro plano (um retângulo frontal visto de cima, como um scanner):
  $$\begin{bmatrix} x' \\ y' \\ w' \end{bmatrix} = H \begin{bmatrix} x \\ y \\ 1 \end{bmatrix}, \quad u = \frac{x'}{w'}, \; v = \frac{y'}{w'}$$
  No OpenCV, `cv2.getPerspectiveTransform(quad_f, destino)` resolve $H$ a partir dos 4 pares de vértices `[tl, tr, br, bl]` e `cv2.warpPerspective` reamostra os pixels via interpolação bicúbica (`INTER_CUBIC`).

- **Por que ocorria esticamento de imagem antes da revisão?**
  Três causas raiz foram diagnosticadas em `codigo/preprocessamento.py`:
  1. **Causa 1 — Colisão de vértices em `_ordenar_pontos`:** A heurística clássica `argmin(x+y)` / `argmax(x+y)` e `argmin(y-x)` / `argmax(y-x)` **colide** quando o quadrilátero está rotacionado próximo a `45°` ou é um trapézio assimétrico. Dois índices acabam apontando para o mesmo canto ou trocando a ordem cíclica, criando um polígono auto-intersectante (*bowtie*) e fazendo `warpPerspective` distorcer e esticar violentamente a imagem.
  2. **Causa 2 — Ausência de validação geométrica do contorno:** `detectar_documento` aceitava qualquer contorno com `len(approx) == 4` e `area >= 20%`, inclusive sombras diagonais na mesa ou molduras muito estreitas com ângulos agudos (`< 20°`), gerando um retângulo de destino extremamente alongado.
  3. **Causa 3 — *Foreshortening* projetivo sem trava de razão de aspecto:** `corrigir_perspectiva` usa `max(larg_sup, larg_inf)` e `max(alt_esq, alt_dir)`. Quando um contorno espúrio tem lados opostos desproporcionais (ex.: base 3× maior que o topo), a largura e altura finais extrapolam a proporção real da folha e esticam o documento.

- **Como foi corrigido no código (`codigo/preprocessamento.py`, linhas 51–148, 225–311 e 563–594):**
  1. **Ordenação angular pelo centroide (`_ordenar_pontos`, linhas 51–71):** Calcula o centroide `(cx, cy)`, ordena os 4 vértices pelo ângulo polar `np.arctan2(y - cy, x - cx)` em sentido horário e rotaciona ciclicamente para começar no vértice topo-esquerdo (`tl`: menor `x+y`, com desempate `y`, `x`). Garante 4 pontos distintos e ordem cíclica válida mesmo a `45°`.
  2. **Validador geométrico rigoroso (`_validar_quadrilatero`, linhas 74–148):** Só aceita o quadrilátero se atender simultaneamente a 5 critérios:
     - 4 vértices finitos e distintos com aresta mínima (`>= 20 px` na detecção / `>= 40 px` na imagem real);
     - Convexidade estrita (produtos vetoriais das arestas com mesmo sinal, sem auto-interseção) e área *Shoelace* positiva;
     - Todos os **4 ângulos internos entre `40°` e `140°`**;
     - **Razão entre arestas opostas `<= 2.2`** em largura e altura;
     - **Razão de aspecto resultante `largura / altura` em `[0.28, 3.5]`** e dimensão máxima `<= 2.5×` o maior lado da imagem original.
  3. **Posicionamento em dupla camada:**
     - **Dentro de `_quadrilatero(...)` (linha 239):** se a Estratégia A (Canny) capturar um artefato distorcido, `_quadrilatero` rejeita e retorna `None`, permitindo que a **Estratégia B (Otsu)** encontre a folha limpa!
     - **Dentro de `corrigir_perspectiva` (linha 292) e `preprocessar_para_ocr` (linha 569):** se nenhum quadrilátero válido existir, mantém a imagem original (`documento_detectado = False`) e registra `perspectiva_rejeitada_motivo`, em vez de esticar a folha.

---

### 3.6 Padrão `Strategy` (`MotorOCR`) e Fallback Seguro Blindado contra Loops
- **O quê é:** O padrão de projeto comportamental **Strategy** define uma interface comum (`MotorOCR`) e encapsula cada algoritmo de OCR em uma classe intercambiável (`MotorTesseract`, `MotorOllamaVision`, `MotorEasyOCR`, `MotorPaddleOCR`), permitindo trocar ou encadear motores em tempo de execução sem acoplar a GUI (`processing_panel.py`) ou o orquestrador (`ocr_funcoes.py`) aos detalhes internos de cada biblioteca.
- **Como funciona no código (`codigo/ocr_engines.py` e `codigo/ocr_funcoes.py`):**
  - `MotorOCR` (ABC) exige `nome: str`, `disponivel() -> bool` e `reconhecer(img: PIL.Image) -> ResultadoMotor(texto, confianca, tempo_ms, tempo_carga_ms, palavras)`.
  - O registro `MOTORES` mapeia `"tesseract"`, `"ollama_vision"`, `"easyocr"` e `"paddleocr"`, e `listar_disponiveis()` checa disponibilidade com segurança (retornando `False` sem quebrar se PyTorch/Paddle não estiverem instalados).
  - **Blindagem contra loops infinitos e travamentos (`processar_imagem_completo`, linhas 827–1055 de `ocr_funcoes.py`):**
    1. **Conjunto `motores_visitados: set[str]`:** garante que nenhum motor seja tentado mais de uma vez por documento (impede ciclos `A → B → A`).
    2. **Teto explícito `MAX_TENTATIVAS_MOTOR = 3`** (limitado também a `len(MOTORES)`).
    3. **Orçamento global de latência (`tempo_max_multi_motor_s = 30.0`, configurável):** antes de acionar qualquer motor alternativo na cadeia `ORDEM_FALLBACK_VISUAL = ("ollama_vision", "easyocr", "paddleocr", "tesseract")`, verifica `(time.perf_counter() - t_pipeline_0) < tempo_max_multi_motor_s`.
    4. **Timeout configurável e cache de tags em `MotorOllamaVision`:** `ollama_vision_timeout_s = 35.0` (antes era `90.0` fixo) e cache de 30 s em `_detectar_modelo_visao` para não consultar `/api/tags` duas vezes seguidas.
    5. **Triagem sem LLM:** a checagem de seletividade dentro do OCR chama `classificar_documento_detalhado(..., usar_ia_local=False)` — nunca entra em ciclo chamando o roteador de LLM durante o OCR.
    6. **Convergência:** mantém uma lista de candidatos válidos e escolhe o **melhor por score composto** (confiança + verificação + chars úteis + bônus de documento reconhecido), nunca degradando para texto vazio se um fallback falhar.
    7. **Thread safety na GUI (`processing_panel.py`):** `listar_disponiveis()` roda dentro da thread worker (sem travar a UI) e callbacks `after(0, ...)` validam `winfo_exists()`.
- **Por quê:** Sem essas travas, um lote com imagens fora de escopo ou ruidosas poderia alternar infinitamente entre motores ou travar minutos esperando timeouts encadeados do Ollama.

---

### 3.7 `TSV em Passada Única`, `Lazy Evaluation` e `Pré-análise Óptica`
- **TSV em Passada Única (`_ocr_com_dados`, `ocr_funcoes.py:154-206`):**
  - *Antes:* chamava `image_to_string` e `image_to_data` separadamente (2 execuções do Tesseract por candidato = 4 por imagem).
  - *Agora:* chama **apenas** `pytesseract.image_to_data(..., output_type=Output.DICT)` uma única vez por candidato e reconstrói parágrafos e linhas agrupando pela chave `(block_num, par_num, line_num)` enquanto coleta confiança e bounding box `[left, top, width, height]` de cada palavra. Reduziu pela metade o custo de CPU do Tesseract sem perder texto nem métricas.
- **Lazy Evaluation (Avaliação Preguiçosa, `ocr_funcoes.py:570, 633`):**
  - Roda o primeiro candidato (`binaria` para documentos limpos; `max_rgb` para texturizados). Se a confiança já atingir o limiar (`conf_limiar_segunda_tentativa`, ex.: `>= 80%` no A0 / `91%` ou `>= 78%` com orientação confiável e `>= 180` chars), **interrompe a competição imediatamente** sem gastar tempo rodando candidatos extras.
- **Pré-análise Óptica (`pre_analisar_imagem`, `preprocessamento.py:151-191`):**
  - Mede em uma miniatura (`<= 900 px`):
    - **Nitidez:** variância do Laplaciano (`cv2.Laplacian(cinza, CV_64F).var()`). Se `< 95.0`, classifica como `baixa_nitidez` e aplica *unsharp mask* suave (`realcar_nitidez_suave`).
    - **Saturação média (canal S em HSV):** se `> 28.0` (ou contraste `< 42` com brilho médio `95..215`), classifica como `documento_texturizado` (RG, CNH, certidão com fundo colorido/guilhoche) e prioriza `max_rgb` (máximo entre canais R, G, B, que apaga fundo colorido preservando tinta escura) e `bilateral_clahe`, evitando que `cv2.divide` lave o texto.
    - **Brilho/Contraste:** se `brilho < 115.0` ou `contraste < 35.0`, classifica como `foto_sombra` e gera `adaptativa` + `bilateral_clahe`.

---

### 3.8 `CER` (*Character Error Rate*) e `WER` (*Word Error Rate*)
- **O quê são:** Métricas padrão de avaliação de OCR calculadas via biblioteca `jiwer` (`scripts/benchmark_ocr.py:61-76`) com base na distância de edição de **Levenshtein**:
  $$\text{CER} = \frac{S_c + D_c + I_c}{N_c}, \qquad \text{WER} = \frac{S_w + D_w + I_w}{N_w}$$
  onde $S$ = substituições, $D$ = deleções, $I$ = inserções e $N$ = total de caracteres ($N_c$) ou palavras ($N_w$) no gabarito limpo (`dataset/limpas/*.txt`).
- **Por quê:** A confiança interna do Tesseract (`0–100`) só mede o quanto o motor "acha" que acertou (pode errar com alta confiança em texto invertido!). Já **CER** e **WER** medem o erro real comparando caractere por caractere contra um gabarito conhecido.
- **Resultados medidos (`resultados/benchmark.csv` em 9 fotos sintéticas):**
  - **CER médio:** caiu de **`0,6588`** (34,12% de acurácia) no pipeline antigo para **`0,0077`** (**99,23%** de acurácia) — redução de **~98,8%** no erro (e **`CER 0,0189` / `98,11%`**, mediana **`2,12 s`**, **`9/9`** aprovados na revalidação final pós-correções de homografia).
  - **Tempo por imagem:** mediana **`~2,16 s`** e média **`2,48 s`** (ante `2,47 s` no antigo — custo praticamente neutro, bem abaixo da meta de `< 8 s` e do limite de `< 15 s` do TCC).
  - **Detecção de folha e critério do TCC (`< 15 s` e `>= 85%` acurácia):** passou de `0/9` para **`9/9` (100%)** na detecção de folha e de **`1/9` (11,1%)** para **`9/9` (100%)** no critério de aceite.

---

### 3.9 `Seletividade Documental` e `"documento não reconhecido"`
- **O quê é:** Capacidade do sistema de distinguir documentos pertencentes ao domínio alvo (civis/identificação e escolares/acadêmicos) de textos fora de escopo ou ruído óptico, em vez de forçar uma classificação artificial.
- **Como funciona no código (`codigo/document_classifier.py`, linhas 661–912):**
  - Divide `CATALOGO_TIPOS` em `TIPOS_PRIORITARIOS` (16 tipos: CPF, RG, Certidões de Nascimento/Casamento/Óbito/Cartorial + 10 tipos escolares) e `TIPOS_SECUNDARIOS_CADASTRADOS` (18 tipos de suporte).
  - `classificar_documento_detalhado(...)` retorna metadados completos (`tipo`, `confianca`, `macro_categoria`, `reconhecido`, `escopo`, `prioritario`, `motivo_nao_reconhecido`, `precisa_inspecao_alternativa`, `candidatos`).
  - **Travas determinísticas:**
    1. Texto vazio ou `< 10` caracteres alfanuméricos nunca é promovido pelo nome do arquivo → retorna `"documento não reconhecido"`, `reconhecido=False`, `precisa_inspecao_alternativa=True`.
    2. Pista por nome de arquivo só atua como apoio secundário (`<= 0.40`), abaixo do limiar de reconhecimento (`LIMIAR_RECONHECIMENTO_PADRAO = 0.45`).
    3. `TIPOS_PRIORITARIOS` recebem bônus calibrado (`+0.06`, limitado a `0.97`) em `modo_seletivo=True` para desempate a favor do escopo do projeto.
    4. Quando `reconhecido=False`, `ocr_funcoes.py` aciona o fallback visual alternativo (como `ollama_vision`) e a GUI destaca `[DOCUMENTO NÃO RECONHECIDO]` para revisão.

---

### 3.10 `IDF + Fuzzy` (Busca Híbrida e Classificação Tolerante a Ruído OCR)
- **O quê são:**
  - **`IDF` (*Inverse Document Frequency*):** peso estatístico que valoriza termos raros e discriminativos da consulta em vez de palavras comuns que aparecem em todos os arquivos:
    $$\text{IDF}(t) = \ln\left(\frac{N + 1}{\text{df}(t) + 1}\right) + 1$$
    onde $N$ é o número total de chunks/registros no banco e $\text{df}(t)$ é em quantos deles o termo $t$ aparece (`codigo/rag.py:430-433`).
  - **`Fuzzy` (`RapidFuzz` `partial_ratio`):** comparação aproximada de strings baseada em distância de Levenshtein normalizada (`0–100`).
- **Como funciona no código:**
  - **No classificador (`document_classifier.py:933-936`):** se os regex primários falharem (ex.: cabeçalho com erro de OCR como `C3RTIDAO DE OBITO` ou `R3GISTRO GERAL`), testa listas `"fuzzy"` com `fuzz.partial_ratio >= 83.5`.
  - **No RAG (`rag.py:454-458`):** para termos alfabéticos com `>= 5` letras que não tiveram match exato nem por plural, aplica `fuzz.partial_ratio(t, c_norm) >= 76.0` (ex.: encontra `'registro'` mesmo que o OCR tenha lido `'r3gistro'`).
- **Por quê:** Documentos digitalizados sempre podem conter 1 ou 2 caracteres trocados (`0` por `O`, `3` por `E`, `1` por `I`). Sem *fuzzy* + IDF, uma busca exata falharia em encontrar a certidão ou o histórico correto.

---

### 3.11 `FAISS 768d` (Busca Vetorial Semântica)
- **O quê é:** *Facebook AI Similarity Search* operando com vetores densos de **768 dimensões** gerados localmente pelo modelo `nomic-embed-text` no Ollama (`codigo/embeddings.py`).
- **Como funciona no código (`codigo/vectorstore.py`, `codigo/chunker.py`, `codigo/rag.py`):**
  1. **Chunking (`chunker.py`):** divide textos longos em trechos de `400` caracteres com `15%` de sobreposição (*overlap*), respeitando fronteiras naturais (`\n\n`, `\n`, `. `) e preservando a página dominante `[p.N]`.
  2. **Embeddings (`embeddings.py:41-68`):** envia lotes de até 64 chunks para `POST /api/embed` do Ollama (`nomic-embed-text`), retornando vetores `float32` de 768 dimensões. Se o Ollama estiver offline, não grava vetores falsos — mantém o registro como `pendente_ollama` e a busca continua funcionando via camada lexical (`IDF + Fuzzy`).
  3. **Índice `IndexFlatIP` + `IndexIDMap` (`vectorstore.py:104-105, 138-140`):** todos os vetores são normalizados pela norma L2 ($\hat{v} = v / \|v\|_2$). Com vetores unitários, o **produto interno (`FlatIP`) é matematicamente idêntico à similaridade de cosseno**:
     $$\cos(\theta) = \frac{A \cdot B}{\|A\|\|B\|} = \hat{A} \cdot \hat{B}$$
     O `IndexIDMap` mapeia cada vetor ao `chunk_id` real do SQLite, permitindo remover e atualizar documentos sem reconstruir tudo do zero. E caso `faiss` não esteja instalado no ambiente (como dentro da `.venv` no Windows), `VectorStore` ativa automaticamente um **fallback NumPy** (`np.dot`) mantendo exatamente o mesmo resultado matemático!
- **Por quê:** Busca semântica entende sinônimos e intenção (ex.: perguntar *"matérias em que o aluno teve média baixa"* encontra trechos de *disciplinas e notas* mesmo sem usar a palavra exata).

---

### 3.12 `Ancoragem KIE` (*Key Information Extraction* Auditada)
- **O quê é:** Verificação determinística pós-extração que garante que **todo dado extraído por um LLM (ou regex) realmente existe no texto OCR original**, evitando que o modelo "invente" (alucine) nomes, CPFs, datas ou notas plausíveis porém falsos.
- **Como funciona no código (`codigo/kie.py`, linhas 118–172 e 650–743):**
  1. `extrair_campos(...)` monta prompt específico para família **escolar** ou **civil** (`_identificar_familia_kie`), pede JSON em temperatura `0.0` (`sensivel=True`), usa `_extrair_primeiro_json` (busca `{...}` balanceado) e faz no máximo **1 tentativa de reparo** se o JSON vier malformado. Se o LLM falhar ou estiver bloqueado, cai no extrator determinístico `_extrair_por_regex`.
  2. `verificar_ancoragem(valor, texto_ocr)` normaliza ambos (remove acentos NFKD, pontuação e espaços extras) e checa presença literal; para números/CPFs/datas compara apenas dígitos (`_apenas_digitos`); para notas aceita variantes `8.0`, `8,0`, `8`.
  3. Em documentos civis, todos os campos de `extras_civis` vindos do LLM também passam por `verificar_ancoragem`; valores não ancorados são descartados e geram alerta em `alertas_auditoria`, forçando `precisa_revisao = True`.
  4. Calcula `score_confiabilidade` (`0.0–1.0`): campo não ancorado perde `0.7` ponto; campo inválido perde `0.5` ponto. Se `score < 0.8` ou qualquer campo crítico (`CAMPOS_CRITICOS` adaptativo por família) falhar, `precisa_revisao = True`.
- **Por quê:** LLMs pequenos locais (`3B–4B`) podem ocasionalmente completar um CPF ou data com base em exemplos do prompt. A ancoragem torna alucinações detectáveis automaticamente antes de gravar no banco ou exportar planilhas.

---

### 3.13 `Módulo-11` e `Guardião de Dígitos`
- **`Módulo-11` (Validadores Matemáticos, `codigo/kie.py:178-248`):**
  - **CPF (`validar_cpf`):** exige 11 dígitos não todos iguais. Calcula os 2 dígitos verificadores ($d_{10}$ e $d_{11}$) usando pesos decrescentes:
    - Para $d_{10}$: multiplica os 9 primeiros dígitos pelos pesos `10, 9, 8, 7, 6, 5, 4, 3, 2`, faz `resto = (soma * 10) % 11` (se `10`, vira `0`).
    - Para $d_{11}$: multiplica os 10 primeiros dígitos pelos pesos `11, 10, ..., 2`, mesma regra.
  - **CNPJ (`validar_cnpj`):** 14 dígitos com pesos `[5,4,3,2,9,8,7,6,5,4,3,2]` e `[6]+pesos_1`, `dv = 0 if soma % 11 < 2 else 11 - (soma % 11)`.
  - **Datas (`validar_data`) e Notas (`validar_nota`):** validam calendário real (`1900–2100`) e faixa `[0, 10]` (configurável via `kie_nota_max`).
- **`Guardião de Dígitos` (`_linha_fiel_ao_original`, `codigo/verificacao.py:284-312`):**
  - Quando o usuário aciona a revisão fiel por IA apenas para linhas suspeitas (`revisar_linhas_com_ia`, máx. 6 linhas por vez, enviando 1 linha antes e 1 depois como contexto), a função `_linha_fiel_ao_original(original, corrigida)` impõe **3 travas rígidas**:
    1. `re.findall(r"\d+", orig) == re.findall(r"\d+", corr)` — **nenhum dígito pode ser alterado, inserido ou removido** (protege CPF, RG, notas, datas, matrículas);
    2. Variação de comprimento máxima de `28%` (bloqueia resumos ou invenções);
    3. Similaridade de caracteres `>= 72%` (RapidFuzz `ratio`).
  - Se a IA alterar qualquer número, a sugestão é **rejeitada** e a linha original é mantida intacta.

---

### 3.14 `Roteador LLM Local-First`, `Modo Privado` e Auditoria (`execucoes`)
- **O quê é:** Camada centralizada (`codigo/llm_router.py`) que substituiu a antiga cadeia invertida (`Groq → DeepSeek → OpenAI → Ollama`) por uma política estritamente **Local-First**.
- **Como funciona no código:**
  - **Cadeia padrão (`cadeia_llm`):** `["local_openai", "ollama", "groq", "gemini"]` (provedores pagos `deepseek`/`openai` só entram se configurados explicitamente).
  - `local_openai` (`http://127.0.0.1:8080/v1`) suporta `llama-server` com backend **Vulkan** na RX 7600 ou LM Studio (`externo=False`).
  - `ollama` (`http://127.0.0.1:11434/api/chat`) captura `prompt_eval_count` (`tokens_in`) e `eval_count` (`tokens_out`) reais (`externo=False`).
  - **Proteção contra loops e bloqueios:** conjunto `visitados: set[str]`, `MAX_TENTATIVAS_LLM = 10`, cache de status de 30 s protegido por `threading.Lock()` (`_STATE_LOCK`), bloqueio temporário de 5 min em erro `401`, e `with httpx.Client(...)` para evitar vazamento de sockets.
  - **Modo Privado & `sensivel=True`:** quando `modo_privado() == True` ou `sensivel=True` (padrão em KIE, revisão de OCR, contexto de documentos e RAG) com `permitir_nuvem_para_sensiveis == False`, **nenhum provedor `externo=True` é chamado nem consultado via rede/DNS**. Se nenhum motor local responder, retorna `status="bloqueado_privacidade"` e os fluxos caem com segurança para regex/busca lexical.
  - **Rastreabilidade (`metricas.py` + `db_metricas.py`):** toda tentativa (sucesso, falha ou bloqueio) grava na tabela `execucoes` do `.ocr_documentos.db` sem nunca lançar exceção (`registrar` captura erros em `DEBUG`).

---

### 3.15 `Aprendizado Incremental Local-First` (Anonimizado / LGPD)
- **O quê é:** Mecanismo facilitador (**R2**) que permite ao sistema evoluir continuamente com o uso, validações positivas e correções feitas pelo usuário na interface desktop, **sem treinar pesos pesados na GPU e sem armazenar dados pessoais reais**.
- **Como funciona na arquitetura (`codigo/aprendizado_incremental.py`):**
  1. **Persistência local no SQLite unificado (`.ocr_documentos.db`):** duas tabelas (`aprendizado_exemplos` e `aprendizado_termos`), thread-safe (`timeout=10.0`).
  2. **Anonimização LGPD obrigatória antes de gravar (`anonimizar_texto_para_aprendizado`):** mascara valores sensíveis (inclusive multi-linha após rótulos como `Nome:`, `Aluno:`, `Filiação:`, `Contraentes:`) e identificadores numéricos (`CPF`, `CNPJ`, `CNS`, `RG`, `datas`, `e-mails`, `telefones`, `CEPs`, `matrícula cartorial`) substituindo por tokens neutros (`[NOME]`, `[CPF]`, `[DATA]`, `[MATRICULA]`). Em `campos_json`, grava apenas o esquema estrutural anonimizado — **zero PII bruto**.
  3. **Reforço no Classificador (`pontuar_aprendizado`):** quando o usuário confirma ou corrige uma classe na aba `Resultados` (`Corrigir / Ensinar IA`), o módulo extrai termos estruturais limpos (filtrando stopwords, números e tokens ruidosos) e aplica um bônus calibrado (limitado a `<= 0.35`) nas classificações futuras.
  4. **Reforço no KIE (`obter_exemplos_kie` e `obter_rotulos_aprendidos`):** injeta no máximo **2 exemplos *few-shot* compactos** (`<= 400` chars cada) no prompt do LLM respeitando a janela `num_ctx=3072` do Ollama, além de ensinar novos rótulos textuais (ex.: `"Discente:"`, `"Registrado(a):"`) ao extrator regex determinístico.
  5. **Compartilhamento seguro:** botões de **Exportar / Importar Base de Aprendizado (JSON Anonimizado)** validam schema, limites de peso e reaplicam anonimização na importação, permitindo evolução colaborativa sem expor dados de alunos ou cidadãos.

---

### 3.16 Exigências Éticas `CEP / LGPD` e Dados 100% Sintéticos
- **Contexto do Estágio:** Originalmente, havia o interesse de testar o sistema sobre um acervo de certidões de óbito antigas / registros de cemitério. Porém, esses documentos contêm dados pessoais e familiares sensíveis protegidos pela **LGPD (Lei nº 13.709/2018)** e exigem protocolo prévio no **Comitê de Ética em Pesquisa (CEP)** e autorização formal do órgão custodiante.
- **Por que não foram incluídos:** Não houve tempo hábil dentro do calendário do Estágio Supervisionado III para tramitação no CEP e acesso formal à base histórica oficial.
- **Como o projeto respondeu com rigor ético e técnico:**
  1. **Regra zero-PII:** nenhum dado pessoal real de cemitério, cartório ou aluno consta no código-fonte, testes, fixtures (`tests/fixtures/*.txt`), dataset (`dataset/`), pasta de demonstração (`docs/apresentacao_estagio3/pasta_demo_limpa/`) ou slides.
  2. **Simulação física fiel (`Exemplo Sintético 4`):** recriamos artificialmente as degradações reais de arquivo antigo (papel amarelado, sombra lateral, perspectiva, carimbo e tipografia clássica) com dados 100% fictícios, obtendo **`90,1%`** de confiança via canal `max_rgb` em **`3,07 s`**.
  3. **Arquitetura pronta para o CEP futuro:** graças ao **Modo Privado** e à execução **100% Local-First**, quando houver aprovação formal no CEP no TCC/futuro, o sistema poderá processar o acervo localmente sem enviar um único byte para servidores externos.

---

## 4. Banco de Perguntas e Respostas para a Defesa (20 Q&As)

Use as respostas diretas em itálico na fala oral e consulte os pontos técnicos abaixo caso o professor aprofunde.

### Bloco A — Arquitetura, Desktop vs Web e Hardware

**P1. Existe alguma função, rota (`/`), API ou interface HTML/web escondida no projeto?**
> *Resposta:* "Não, professor. Todo o sistema é 100% desktop em CustomTkinter/Tkinter (`run_gui.py` e `codigo/gui_ocr.py`). Auditamos o código inteiro: não há Flask, FastAPI, Django nem servidor HTTP. As bibliotecas `httpx` e `urllib` são usadas apenas como clientes HTTP de saída para conversar com o Ollama/`llama-server` locais ou verificar releases no GitHub (`auto_updater.py`). Só existe uma menção histórica a FastAPI em um script de planejamento legado (`scripts/legado/gerar_relatorio.py`) que nunca foi implementado."

**P2. Por que manter aplicação Desktop em vez de transformar em sistema Web?**
> *Resposta:* "Por três razões alinhadas ao problema: privacidade (os arquivos ficam no disco do operador sem upload para servidor), zero custo de hospedagem e acesso direto ao hardware local (Tesseract, GPU/CPU via Ollama ou `llama-server` Vulkan e sistema de arquivos) sem complexidade de autenticação, CORS ou deploy."

**P3. Como o sistema se comporta no hardware alvo (RX 7600 8 GB, Ryzen 5 8600, 16 GB RAM, Windows)?**
> *Resposta:* "No Windows com GPU AMD, bibliotecas baseadas em CUDA (como PyTorch padrão do EasyOCR) costumam rodar em CPU e ficar lentas. Por isso adotamos Tesseract em CPU (~2,48 s/página) para o fluxo principal e Ollama (`qwen2.5:3b` rápido em ~1,5 s e `qwen3.5:4b` para visão) ou `llama-server` com backend **Vulkan** (`docs/LLM_LOCAL_VULKAN.md`) para aproveitar a RX 7600 sem depender de CUDA."

**P4. Por que os motores EasyOCR e PaddleOCR estão na arquitetura mas não ativos por padrão nesta demonstração?**
> *Resposta:* "Eles estão implementados no padrão Strategy (`MotorEasyOCR` e `MotorPaddleOCR` em `codigo/ocr_engines.py`) e selecionáveis na interface, mas suas dependências pesadas (PyTorch e PaddlePaddle) foram isoladas em `requirements-ocr-extra.txt` para não inflar o ambiente nem travar máquinas modestas. Se o usuário selecioná-los sem estarem instalados, `disponivel()` retorna `False` e o sistema executa fallback seguro com aviso no log."

---

### Bloco B — Ética (CEP / LGPD) e Dados Sintéticos

**P5. Por que você não apresentou resultados quantitativos sobre documentos reais de cemitério ou certidões de óbito antigas?**
> *Resposta:* "Porque certidões e registros de cemitério contêm dados pessoais e sensíveis regidos pela LGPD e por normas éticas do Comitê de Ética em Pesquisa (CEP), e não houve prazo hábil dentro do semestre para submissão ética e autorização formal à base oficial. Mantivemos 100% dos exemplos, fixtures e slides fora do CEP com dados sintéticos, mas simulamos exatamente as mesmas degradações físicas no Exemplo Sintético 4."

**P6. Mesmo usando apenas dados sintéticos, como você valida a matemática de CPF e CNPJ sem usar documentos reais?**
> *Resposta:* "Geramos CPFs fictícios matematicamente válidos pelo algoritmo Módulo-11 (como `529.982.247-25` e `111.444.777-35`) com cabeçalho explícito `'DOCUMENTO FICTÍCIO PARA TESTE'` em `tests/fixtures/`, além de testar casos com dígito verificador adulterado (`529.982.247-99`) para comprovar que `validar_cpf` e o KIE rejeitam e marcam `precisa_revisao=True`."

**P7. Como você garante na demonstração ao vivo (tela compartilhada) que nenhum dado antigo apareça acidentalmente?**
> *Resposta:* "Criamos a pasta `docs/apresentacao_estagio3/pasta_demo_limpa/` contendo apenas 4 imagens 100% sintéticas, e antes da chamada fazemos backup/limpeza do `.ocr_documentos.db` local e das pastas de saída antigas para que o Histórico, Resultados e Chat IA exibam somente registros sintéticos."

---

### Bloco C — Visão Computacional, Homografia e Desempenho OCR

**P8. Por que a correção de perspectiva (homografia) às vezes esticava a imagem, e como isso foi corrigido?**
> *Resposta:* "Diagnosticamos três causas em `codigo/preprocessamento.py`: (1) o método antigo `_ordenar_pontos` com `argmin(x+y)`/`argmin(y-x)` colidia vértices em retângulos perto de 45° ou trapézios assimétricos; (2) não havia validação geométrica de ângulos internos ou razão entre lados opostos; e (3) contornos espúrios com *foreshortening* esticavam o `warpPerspective`. Substituímos por ordenação angular pelo centroide (`np.arctan2`) e criamos `_validar_quadrilatero` (ângulos entre 40° e 140°, convexidade estrita, razão de lados opostos <= 2,2 e aspecto em [0,28; 3,5]) aplicado dentro de `_quadrilatero` (liberando a Estratégia B Otsu se Canny falhar) e em `corrigir_perspectiva` com fallback seguro para a imagem original."

**P9. Como o Estágio III saiu de CER 0,6588 para 0,0077 mantendo mediana de ~2,16 s (média ~2,48 s)?**
> *Resposta:* "O ganho de acurácia veio do pipeline OpenCV em camadas (detecção de folha + homografia + normalização de iluminação/CLAHE + OSD/auto-rotação + Otsu + Multi-PSM). Já o ganho de velocidade veio de três otimizações em `ocr_funcoes.py`: (1) passada única em TSV via `image_to_data` (cortou pela metade as chamadas ao Tesseract), (2) *lazy evaluation* (aceita o primeiro candidato se atingir o limiar de confiança) e (3) limite máximo de resolução (`LADO_LONGO_MAXIMO = 2600 px`)."

**P10. O que acontece em documentos coloridos/texturizados (como RG ou papel amarelado) onde a binarização simples apaga letras?**
> *Resposta:* "A função `pre_analisar_imagem` mede a saturação no espaço HSV e a variância do Laplaciano. Quando detecta `documento_texturizado` (saturação > 28) ou `foto_sombra`, o sistema prioriza o canal `max_rgb` (máximo entre R, G, B, que suprime o fundo colorido preservando a tinta escura), além de `bilateral_clahe` e binarização adaptativa Gaussiana, evitando a lavagem pelo `cv2.divide`."

**P11. Se o OSD do Tesseract falhar em um documento pequeno de cabeça para baixo, o sistema ainda lê invertido?**
> *Resposta:* "Não. Se a leitura inicial a 0° apresentar baixa plausibilidade linguística em português (medida por `avaliar_plausibilidade_orientacao` contra `_VOCAB_ANCORA_PT`), `_descobrir_melhor_rotacao_plausivel` testa miniaturas rápidas em `180°`, `90°` e `270°` e só gira se houver ganho concreto de âncoras léxicas."

---

### Bloco D — Seletividade, Fallback Seguro, KIE e RAG

**P12. Como o sistema trata hoje documentos fora de escopo (ex.: uma anotação aleatória ou foto sem texto válido)?**
> *Resposta:* "Em `document_classifier.py`, implementamos seletividade explícita separando `TIPOS_PRIORITARIOS` (CPF, RG, certidões civis e documentos escolares) e `TIPOS_SECUNDARIOS_CADASTRADOS`. Se o texto tiver menos de 10 caracteres alfanuméricos, não atingir o limiar (`0.45`) ou não bater com o catálogo, o sistema retorna **`'documento não reconhecido'`** (`reconhecido=False`, `precisa_inspecao_alternativa=True`) — mesmo que o nome do arquivo tente sugerir um tipo — e encaminha para inspeção com outro motor visual."

**P13. Como você evita loop infinito ou travamento quando um motor OCR falha e aciona fallback?**
> *Resposta:* "Em `ocr_funcoes.py:processar_imagem_completo`, blindamos o loop com três travas simultâneas: (1) conjunto `motores_visitados` impedindo qualquer ciclo `A → B → A`; (2) teto rígido `MAX_TENTATIVAS_MOTOR = 3`; e (3) orçamento global de tempo de parede (`tempo_max_multi_motor_s = 30s`), além de `ollama_vision_timeout_s = 35s` e cache de `/api/tags` por 30 s. A triagem de seletividade durante o OCR também roda estritamente sem LLM (`usar_ia_local=False`)."

**P14. Como você garante que o LLM não "inventa" um CPF, nome ou nota no módulo KIE?**
> *Resposta:* "Por duas barreiras determinísticas em `codigo/kie.py`: primeiro, `verificar_ancoragem` confere de forma normalizada se cada valor retornado (inclusive em `extras_civis`) realmente consta no texto bruto do OCR; segundo, validadores matemáticos conferem Módulo-11 de CPF/CNPJ, datas reais e notas no intervalo `[0, 10]`. Se qualquer trava falhar, `precisa_revisao` vai para `True`."

**P15. E na revisão de texto OCR por IA (`verificacao.py`), o LLM pode acabar corrompendo um CPF ou data ao tentar "consertar" a linha?**
> *Resposta:* "Não, por causa do **Guardião de Dígitos** (`_linha_fiel_ao_original`). Ele compara `re.findall(r'\\d+', original) == re.findall(r'\\d+', corrigida)`, exige variação de tamanho <= 28% e similaridade >= 72%. Se o modelo alterar um único algarismo, a correção daquela linha é descartada automaticamente."

**P16. Como o Chat IA (RAG) lida com erros de OCR na busca (ex.: `'R3GISTRO'` no texto quando o usuário busca `'registro'`)?**
> *Resposta:* "A busca combina três sinais: (1) similaridade vetorial de cosseno em `768d` via FAISS (`IndexFlatIP` com vetores normalizados L2) ou fallback NumPy; (2) ponderação estatística **IDF** por raridade do termo; e (3) **RapidFuzz** (`partial_ratio >= 76.0`) para tolerar caracteres trocados pelo OCR. Além disso, saudações casuais são filtradas para não disparar buscas inúteis."

---

### Bloco E — Privacidade, Roteador, Aprendizado Incremental e Metodologia

**P17. Como você prova que o Modo Privado realmente não vaza dados para a nuvem?**
> *Resposta:* "Em `llm_router.py`, quando `modo_privado()` é `True` ou `sensivel=True` (padrão no KIE, revisão e RAG), o laço pula qualquer provedor com `externo=True` antes mesmo de checar disponibilidade ou resolver DNS. Isso é validado por teste automatizado (`tests/test_router.py`) que faz *monkeypatch* de `httpx` e `urllib` para lançar exceção se qualquer requisição externa tentar sair — e o teste passa com zero chamadas externas."

**P18. Como funciona o aprendizado incremental sem violar a LGPD e sem precisar de retreinamento pesado (fine-tuning)?**
> *Resposta:* "Em `codigo/aprendizado_incremental.py`, quando o usuário confirma ou corrige uma classe/campo na aba `Resultados`, o texto passa primeiro por `anonimizar_texto_para_aprendizado` (mascarando nomes multi-linha, CPFs, RGs, datas e matrículas para `[NOME]`, `[CPF]`, etc.) e grava apenas estrutura e termos limpos no SQLite local. Nas execuções seguintes, esses exemplos alimentam um reforço calibrado no classificador (`<= 0.35`), rótulos extras no regex e até 2 *few-shots* compactos no KIE (cabendo em `num_ctx=3072`), podendo inclusive ser exportados/importados via JSON anonimizado."

**P19. Por que o relatório escrito antigo citava `15 testes` e `CER 0,0094`, enquanto a apresentação atual mostra `95 testes` e `CER 0,0077` (e `0,0189` pós-reparos)?**
> *Resposta:* "O texto-base do relatório registrou uma fotografia intermediária do projeto. Na reta final do Estágio III, ampliamos a suíte de testes unitários, integração e aceitação E2E para **95 testes aprovados (`95 passed` em `pytest tests/`)** — cobrindo pré-processamento (`test_preprocessamento.py`), seletividade e fallback anti-loop (`test_selectivity_fallback.py`), aprendizado incremental (`test_aprendizado.py`), aceitação E2E (`test_acceptance_e2e.py`), 10 testes de fronteira/concorrência/LGPD/seletividade (`test_gate2_regressions.py`), KIE civil/escolar, roteador privado, RAG e smoke test da GUI — e consolidamos o benchmark do gráfico em `CER 0,0077` (99,23% de acurácia, mediana `~2,16 s`, 9/9 aprovados), registrando `CER 0,0189` (98,11% de acurácia, mediana `2,12 s`, 9/9 aprovados) na revalidação final pós-correções de homografia."

**P20. Quais são as limitações honestas atuais do sistema e os próximos passos para o TCC?**
> *Resposta:* "Três limitações honestas: (1) validação quantitativa ainda concentrada em dataset sintético controlado aguardando futuro protocolo CEP para acervo histórico real; (2) manuscritos cursivos antigos e carimbos sobrepostos ainda exigem revisão humana ou modelo multimodal (`qwen3.5:4b`), mais lento em CPU; e (3) `EasyOCR` e `PaddleOCR` dependem de ambiente dedicado com aceleração. No TCC, o foco será justamente a comparação empírica ampla entre motores OCR e a avaliação formal do RAG híbrido."

---

## 5. Perguntas Pertinentes para Levar ao Prof. Luciano Zamperetti Wolski

Levar perguntas maduras mostra domínio do projeto e visão de continuidade entre o Estágio III e o TCC:

1. **Transição Estágio III → TCC (Protocolo CEP):**  
   *"Professor, considerando que o Modo Privado Local-First já garante processamento 100% offline na máquina da instituição, vale a pena submeter já no início do próximo semestre um protocolo simplificado ao CEP para validar quantitativamente o sistema em uma amostra autorizada de documentos reais (escolares ou cartoriais)?"*
2. **Recorte de Escopo para o TCC (Escolar vs Civil):**  
   *"Nesta revisão final refinamos o sistema para documentos civis (CPF, RG, certidões) e escolares. Para a monografia do TCC, o senhor recomenda manter os dois domínios ou concentrar a avaliação experimental do TCC apenas no domínio acadêmico/escolar da UNEMAT?"*
3. **Métrica de Avaliação do Aprendizado Incremental:**  
   *"Implementamos o aprendizado incremental via reforço lexical calibrado + few-shot anonimizado (sem fine-tuning de pesos). Para o TCC, faria sentido desenhar um experimento medindo a redução da taxa de revisão humana (`precisa_revisao`) ao longo de N correções simuladas?"*
4. **Comparação de Motores em Hardware Modesto:**  
   *"Como nosso hardware de referência usa GPU AMD (RX 7600) no Windows, o `llama-server` com Vulkan e o Tesseract são muito rápidos, enquanto EasyOCR/PaddleOCR ficam em CPU. No TCC, o senhor considera importante incluir um benchmark comparando latência vs CER desses motores neurais mesmo em CPU, ou priorizar apenas motores viáveis localmente na máquina alvo?"*
5. **Critério de Aceite para `"documento não reconhecido"`:**  
   *"Definimos o limiar padrão de seletividade em `0.45` antes de acionar inspeção visual alternativa. O senhor sugere ajustar esse limiar priorizando maior revocação (menos falsos não-reconhecidos) ou maior precisão (evitar classificar errado documentos fora de escopo)?"*
6. **Padronização de Exportação Institucional:**  
   *"Hoje exportamos planilhas KIE consolidadas em CSV e JSON por documento. Para uso prático em secretaria acadêmica ou pesquisa documental, existe algum formato ou campo adicional (ex.: código de matrícula institucional ou hash SHA-256 do documento) que o senhor recomendaria priorizar?"*
7. **Profundidade da Discussão no Relatório Final vs Slides:**  
   *"Há algum ponto da arquitetura — como a correção matemática da homografia, a auditoria KIE por ancoragem ou o roteador Local-First — que o senhor recomenda detalhar mais na entrega escrita final ou no TCC?"*

---

## 6. Método Estruturado e Prático de Estudo para a Apresentação Online

Como a apresentação é **online com compartilhamento de tela**, você tem uma vantagem estratégica: pode manter uma cola discreta em segundo monitor/janela auxiliar, mas precisa falar com fluidez olhando para a câmera, sem ler slides palavra por palavra.

### 6.1 Técnica das 3 Camadas (Para Nunca Travar em Siglas)
Para **qualquer** termo técnico que aparecer no slide, treine responder mentalmente em 20 segundos seguindo 3 passos fixos:
1. **O quê é (1 frase simples):** *"CLAHE é uma equalização de contraste local em blocos da imagem."*
2. **Como funciona no meu código (1 frase concreta):** *"Em `preprocessamento.py`, aplicamos `createCLAHE` com `clipLimit` 1.5–2.0 e `tileGridSize=(8,8)` só nos perfis com sombra ou textura."*
3. **Por quê usamos (1 frase de impacto):** *"Porque foto de celular tem sombra desigual e a equalização global estouraria o brilho da folha inteira."*

### 6.2 Plano de Estudo em 4 Blocos Práticos (Total: ~3 horas bem distribuídas)

| Bloco | Duração | Foco Prático | Critério de Domínio |
|---|---|---|---|
| **Bloco 1 — Domínio Conceitual** | 50 min | Estudar a **Seção 3** deste guia aplicando a Técnica das 3 Camadas em todas as 16 siglas/módulos (especialmente Homografia, Strategy/Fallback, Seletividade, Ancoragem, Módulo-11, FAISS 768d e Aprendizado Incremental). | Explicar em voz alta sem olhar o texto por que o warpPerspective esticava antes e o que mudou. |
| **Bloco 2 — Navegação no Código** | 40 min | Abrir no VS Code os 6 arquivos-chave (`preprocessamento.py`, `ocr_funcoes.py`, `document_classifier.py`, `kie.py`, `llm_router.py`, `aprendizado_incremental.py`) e localizar visualmente cada função citada. | Se o professor pedir *"mostre onde fica a trava de privacidade ou o Módulo-11"*, abrir o arquivo exato em `< 10 s`. |
| **Bloco 3 — Simulação Cronometrada (15 min)** | 50 min | Gravar ou cronometrar 2 passadas completas pelos slides + demo curta em `pasta_demo_limpa/` compartilhando a tela no Meet/Teams/Zoom local. | Fechar os 14–15 slides entre **12 e 14 minutos**, sobrando tempo para perguntas. |
| **Bloco 4 — Bate-Bola de Perguntas Difíceis** | 40 min | Ler apenas as **perguntas** da Seção 4 (escondendo as respostas) e responder em voz alta em até 30 segundos cada, especialmente P1 (Web/HTML), P5 (CEP/Cemitério), P8 (Homografia), P12 (Seletividade) e P13 (Anti-Loop). | Responder todas sem hesitação e sem inventar métricas. |

### 6.3 Roteiro Cronometrado para Apresentação Online (13–14 Minutos)
- **0:00 – 1:30 (Slides 1–2):** Abertura, tema, problema real (fotos tortas + PDFs + risco LGPD na nuvem) e mensagem central *local-first*.
- **1:30 – 3:00 (Slides 3–4):** Evolução Estágio I → II → III e os 6 pilares entregues (incluindo seletividade civil/escolar e aprendizado incremental).
- **3:00 – 5:30 (Slides 5–7):** Fluxograma geral + Pipeline OpenCV (pré-análise, correção da homografia contra esticamento, CLAHE, OSD/deskew, Otsu, passada única TSV e *lazy eval*) + Exemplo Sintético 1 (`0,6098 → 0,0051`).
- **5:30 – 8:30 (Slides 8–11):** Strategy Multi-Motor com fallback anti-loop + PDF nativo + Verificador/Guardião de Dígitos + Classificador Seletivo (`"documento não reconhecido"`) + KIE (Ancoragem + Módulo-11) + Exemplo 2 + RAG FAISS 768d + Modo Privado + Aprendizado Incremental LGPD.
- **8:30 – 10:30 (Slides 12–13 + Mini Demo 60s):** GUI Desktop 5 abas (reforçando que é 100% desktop sem web/HTML), resultados do benchmark (`0,6588 → 0,0077`, `9/9` aprovados) e testes automatizados.
- **10:30 – 13:30 (Slides 14–15):** Discussão ética **CEP / LGPD** (por que não houve certidões reais de cemitério + Exemplo Sintético 4), limitações honestas, trabalhos futuros no TCC e abertura para perguntas do Prof. Luciano.

### 6.4 Checklist Pré-Banca (15 Minutos Antes da Chamada Online)
1. **Privacidade na Tela Compartilhada (Crítico):**
   - Faça backup e limpe `.ocr_documentos.db` local antigo (se tiver documentos antigos de testes locais) ou rode sobre uma base limpa antes da call, para a aba **Histórico/Resultados** não exibir nada inesperado.
   - Aponte a aba **Processar** exclusivamente para `docs/apresentacao_estagio3/pasta_demo_limpa/` (4 imagens sintéticas fora do CEP).
   - Feche abas pessoais do navegador, WhatsApp Web e notificações do Windows (*Modo Foco / Não Perturbe*).
2. **Ambiente Python & IA Local:**
   - Confirme que o Ollama está rodando (`ollama list` com `qwen2.5:3b`, `qwen3.5:4b` e `nomic-embed-text`).
   - Deixe selecionado `qwen2.5:3b` no `Chat IA` para respostas rápidas durante a demo.
   - Inicie a aplicação via `.\.venv\Scripts\python.exe run_gui.py` e deixe em escala `115%` ou `130%` para boa leitura na transmissão de vídeo.
3. **Plano B Anti-Imprevistos:**
   - Tenha as pranchas PNG (`exemplos_fora_cep/`) e o arquivo `APRESENTACAO_ESTAGIO_III.md` abertos em segundo plano caso o compartilhamento do PowerPoint trave ou caso o Ollama demore durante a demo ao vivo.
