# Documentação Técnica Completa - Sistema OCR Documentos

**Data**: Maio 2026  
**Versão**: 1.0.0  
**Autor**: Marcus - Estágio  
**Status**: Produção com Limpeza GUI Concluída

---

## 📑 Índice

1. [Visão Geral da Arquitetura](#visão-geral-da-arquitetura)
2. [Banco de Dados - Schema Completo](#banco-de-dados--schema-completo)
3. [Módulos do Sistema](#módulos-do-sistema)
4. [Componentes GUI](#componentes-gui)
5. [Pipeline de Processamento](#pipeline-de-processamento)
6. [Formas de Empacotamento](#formas-de-empacotamento)
7. [Alterações Importantes e Debts Técnicos](#alterações-importantes-e-debts-técnicos)
8. [Problemas Conhecidos](#problemas-conhecidos)
9. [Stack de Dependências](#stack-de-dependências)
10. [Guia de Extensibilidade](#guia-de-extensibilidade)

---

## Visão Geral da Arquitetura

### Diagrama de Fluxo

```
[Entrada]
   ├─ Imagem (PNG/JPG/TIFF)
   ├─ PDF
   └─ Pasta com múltiplos arquivos

        ↓ [GUI / CLI]
        
[Pré-processamento]
   ├─ OpenCV: conversão para cinza
   ├─ Autocontraste (PIL)
   └─ Sharpen filter

        ↓

[OCR - Tesseract]
   └─ Extração de texto com PSM 3
   
        ↓

[Classificação - Documento]
   ├─ Análise de padrões (regex - 40-50% confiança)
   └─ IA Local (Ollama - 70-95% confiança)

        ↓

[Armazenamento]
   ├─ Texto TXT (resultados/textos_extraidos/)
   ├─ Metadados (SQLite documentos)
   ├─ Embeddings (Ollama nomic-embed-text)
   └─ Chunks (para busca semântica)

        ↓

[Busca Semântica (Opcional)]
   └─ Similaridade cosseno entre embeddings
```

### Arquitetura em Camadas

```
┌─────────────────────────────────────────────────────┐
│         CAMADA DE APRESENTAÇÃO (GUI)                │
│  ┌────────────────────────────────────────────────┐ │
│  │ gui_ocr.py (CustomTkinter)                     │ │
│  │  ├─ processing_panel.py                        │ │
│  │  ├─ image_selector.py                          │ │
│  │  ├─ results_viewer.py                          │ │
│  │  ├─ chat_panel.py                              │ │
│  │  └─ dashboard.py                               │ │
│  └────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────┘
         ↓
┌─────────────────────────────────────────────────────┐
│         CAMADA DE LÓGICA DE NEGÓCIO                 │
│  ┌────────────────────────────────────────────────┐ │
│  │ Processamento                                   │ │
│  │  ├─ ocr_funcoes.py (OCR + Pré-proc)            │ │
│  │  ├─ document_classifier.py (Classificação)     │ │
│  │  └─ pdf_tools.py (Extração PDF)                │ │
│  │                                                 │ │
│  │ Busca & Embeddings                             │ │
│  │  ├─ embeddings.py (Ollama nomic-embed)         │ │
│  │  └─ semantic_search.py (Busca vetorial)        │ │
│  │                                                 │ │
│  │ Gerenciamento                                   │ │
│  │  ├─ history.py (GerenciadorDocumentos)         │ │
│  │  ├─ memory.py (ConversaAI)                     │ │
│  │  └─ config.py (Configurações)                  │ │
│  │                                                 │ │
│  │ IA                                              │ │
│  │  └─ ai_deepseek.py (Groq/Ollama/DeepSeek)      │ │
│  └────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────┘
         ↓
┌─────────────────────────────────────────────────────┐
│         CAMADA DE PERSISTÊNCIA                      │
│  ┌────────────────────────────────────────────────┐ │
│  │ database.py (SQLite)                           │ │
│  │  ├─ Tabela: documentos                         │ │
│  │  ├─ Tabela: textos_extraidos                   │ │
│  │  ├─ Tabela: chunks                             │ │
│  │  └─ Índices otimizados                         │ │
│  └────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────┘
         ↓
┌─────────────────────────────────────────────────────┐
│         CAMADA DE INFRAESTRUTURA                    │
│  ├─ SQLite (.ocr_documentos.db)                     │
│  ├─ Sistema de Arquivos (textos_extraidos/)        │
│  ├─ Tesseract OCR (executável externo)             │
│  ├─ Ollama (localhost:11434)                       │
│  └─ APIs Externas (Groq/DeepSeek - opcional)      │
└─────────────────────────────────────────────────────┘
```

---

## Banco de Dados - Schema Completo

### Localização e Configuração

- **Arquivo**: `.ocr_documentos.db`
- **Localização**: Raiz do projeto (fora do diretório `codigo/`)
- **Engine**: SQLite 3
- **Encoding**: UTF-8
- **Tipo de Conexão**: `sqlite3` (built-in Python)

### Tabela: `documentos`

**Propósito**: Armazenar metadados de documentos processados

```sql
CREATE TABLE documentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,                    -- ID único auto-incrementado
    nome_arquivo TEXT UNIQUE NOT NULL,                       -- Nome do arquivo (ex: "fatura_001.png")
    tipo TEXT NOT NULL,                                      -- Tipo detectado (ex: "fatura", "contrato")
    data_processamento DATETIME DEFAULT CURRENT_TIMESTAMP,   -- Quando foi processado
    caminho_arquivo TEXT,                                    -- Caminho completo do arquivo
    tamanho_bytes INTEGER DEFAULT 0,                         -- Tamanho em bytes do arquivo original
    precisao REAL DEFAULT 0.0,                               -- Precisão da classificação (0.0-1.0)
    criada_em DATETIME DEFAULT CURRENT_TIMESTAMP,            -- Timestamp de criação
    atualizada_em DATETIME DEFAULT CURRENT_TIMESTAMP         -- Timestamp de última atualização
)
```

**Índices**:
```sql
CREATE INDEX idx_doc_data ON documentos(data_processamento)  -- Para queries por data
CREATE INDEX idx_doc_tipo ON documentos(tipo)                -- Para queries por tipo
```

**Operações Principais**:
- Inserir novo documento após OCR
- Buscar por tipo (filtrar faturas, contratos, etc)
- Listar documentos com limite/offset (paginação)
- Atualizar precisão de classificação

### Tabela: `textos_extraidos`

**Propósito**: Armazenar o texto completo extraído de cada documento

```sql
CREATE TABLE textos_extraidos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,                     -- ID único
    documento_id INTEGER NOT NULL REFERENCES documentos(id) ON DELETE CASCADE,  -- FK para documento
    texto TEXT NOT NULL,                                      -- Texto completo extraído
    precisao REAL DEFAULT 0.0,                                -- Precisão OCR (não classificação)
    idioma TEXT DEFAULT 'pt',                                 -- Código de idioma (pt, en, es, etc)
    palavras INTEGER DEFAULT 0,                               -- Contagem de palavras
    criada_em DATETIME DEFAULT CURRENT_TIMESTAMP              -- Quando foi criado o registro
    UNIQUE(documento_id)                                      -- Um texto por documento
)
```

**Índices**:
```sql
CREATE INDEX idx_texto_idioma ON textos_extraidos(idioma)    -- Para queries por idioma
```

**Operações Principais**:
- Inserir texto após OCR bem-sucedido
- Recuperar texto completo para busca semântica
- Filtrar por idioma (para tradução posterior)

### Tabela: `chunks`

**Propósito**: Armazenar trechos de texto (chunks) para busca semântica com embeddings

```sql
CREATE TABLE chunks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,                     -- ID único
    texto_id INTEGER NOT NULL REFERENCES textos_extraidos(id) ON DELETE CASCADE,  -- FK para texto
    conteudo TEXT NOT NULL,                                   -- Conteúdo do chunk (250-500 chars)
    ordem INTEGER NOT NULL,                                   -- Ordem dentro do texto (1, 2, 3...)
    inicio_char INTEGER,                                      -- Posição inicial no texto original
    fim_char INTEGER,                                         -- Posição final no texto original
    embedding BLOB,                                           -- Array de floats serializado (384 dims)
    criada_em DATETIME DEFAULT CURRENT_TIMESTAMP              -- Quando foi criado
)
```

**Índices**:
```sql
CREATE INDEX idx_chunk_texto ON chunks(texto_id)             -- Para queries de chunks por texto
```

**Operações Principais**:
- Dividir texto em chunks automáticamente
- Gerar embeddings para cada chunk via Ollama
- Buscar chunks similares a uma query (busca semântica)

### Tabela: `sessoes` (Conversa IA)

**Arquivo**: `.ocr_conversa.db`

```sql
CREATE TABLE sessoes (
    sessao_id TEXT PRIMARY KEY,                               -- ID único da sessão
    criada_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,            -- Quando foi criada
    ultima_atualizacao TIMESTAMP DEFAULT CURRENT_TIMESTAMP,   -- Última atividade
    titulo TEXT,                                              -- Título da conversa
    contexto TEXT                                             -- Contexto customizado
)
```

### Tabela: `mensagens` (Conversa IA)

```sql
CREATE TABLE mensagens (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sessao_id TEXT NOT NULL REFERENCES sessoes(sessao_id),   -- FK para sessão
    role TEXT NOT NULL,                                       -- "user", "assistant", "system"
    conteudo TEXT NOT NULL,                                   -- Conteúdo da mensagem
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,            -- Quando foi enviada
    tokens_usados INTEGER DEFAULT 0,                          -- Tokens consumidos
    modelo TEXT DEFAULT "deepseek-chat"                       -- Modelo utilizado
)
```

**Índices**:
```sql
CREATE INDEX idx_sessao_timestamp ON mensagens(sessao_id, timestamp)  -- Para queries rápidas
```

### Relacionamentos

```
documentos (1) ──────→ (∞) textos_extraidos
                               │
                               ├──────→ (∞) chunks (com embeddings)
                               
sessoes (1) ──────→ (∞) mensagens
```

### Migrações Suportadas

O sistema suporta **migração automática** de CSV legado para SQLite:

```python
# Em history.py
self._migrar_csv_se_existir()  # Detecta e importa historico_documentos.csv
```

**Formato CSV antigo**:
```
ID,Arquivo,Tipo,Data Processamento,Precisão
1,fatura_001.png,fatura,2026-05-01 10:00:00,0.95
2,contrato_xyz.pdf,contrato,2026-05-01 10:15:00,0.87
```

---

## Módulos do Sistema

### 1. `__init__.py`

**Tipo**: Package initializer  
**Linhas**: 38  
**Função**: Exportar símbolos públicos da package

**Conteúdo**:
```python
__version__ = "1.0.0"
__author__ = "Marcus - Estágio"

# Exports públicos
__all__ = [
    'processar_imagem',
    'listar_imagens',
    'GerenciadorDocumentos',
    'load_config',
    'run_completion',
    'translate_with_deepseek',
    'process_pdf',
]
```

**Problemas Conhecidos**:
- ⚠️ Imports com typo: `cdigo/` em vez de `codigo/` em algumas linhas
- ⚠️ Try/except genéricos (silenciam erros reais)

**Melhorias Futuras**:
- Remover typos de imports
- Adicionar logging detalhado de imports falhados
- Criar fallback mode com funcionalidade reduzida

---

### 2. `config.py`

**Tipo**: Module de configurações  
**Linhas**: 46  
**Função**: Carregar/salvar configurações JSON

**Funções Principais**:

#### `_appdata_config_path() → str`
Retorna o caminho para config no APPDATA do Windows:
- Windows: `%APPDATA%/OCR_Documentos/config.json`
- Unix: `~/.config/OCR_Documentos/config.json`

#### `_project_config_path() → str`
Retorna caminho na raiz do projeto: `.ocr_config.json`

#### `load_config() → Dict[str, Any]`
Carrega primeira config encontrada (APPDATA > projeto)

**Exemplo de config.json**:
```json
{
  "imagens_dir": "/path/to/imagens",
  "resultados_dir": "/path/to/resultados",
  "tesseract_path": "C:\\Program Files\\Tesseract-OCR",
  "ollama_host": "http://localhost:11434",
  "deepseek_api_key": "sk-xxx"
}
```

#### `save_config(cfg: Dict, use_appdata: bool = True) → Optional[str]`
Salva config, com fallback se APPDATA falhar

**Problemas Conhecidos**:
- ❌ Sem validação de schema
- ❌ Sem versionamento de config
- ❌ Caminhos hardcoded em algumas partes

---

### 3. `version.py`

**Tipo**: Metadata  
**Linhas**: 28  
**Função**: Versão centralizada e dados do GitHub

```python
__version__ = "1.0.0"
__app_name__ = "OCR_Documentos"
__author__ = "Marcus"

GITHUB_REPO_OWNER = "seu-usuario"      # ⚠️ ALTERAR PARA SEU REPO
GITHUB_REPO_NAME = "ocr-documentos"    # ⚠️ ALTERAR PARA SEU REPO
GITHUB_API_URL = "https://api.github.com/repos/.../releases/latest"
```

**⚠️ Requisito de Setup**: Alterar owner/name para seu repositório GitHub

---

### 4. `theme.py`

**Tipo**: Constantes de UI  
**Linhas**: 28  
**Função**: Paleta de cores unificada para CustomTkinter

**Paleta Definida**:
```python
PALETA = {
    "fundo_escuro": "#1a1f2e",          # Fundo principal (dark)
    "fundo_claro": "#252d3d",           # Fundo secundário (lighter dark)
    "header": "#0f1419",                # ⚠️ PROBLEMA: Muito escuro (tarja preta)
    "accent": "#9d84e5",                # Purple (destaques)
    "texto_principal": "#e8e4f3",       # Branco suave
    "texto_secundario": "#a8a0c0",      # Cinza
    "botao_primario": "#7c5ce6",        # Purple button
    "botao_secundario": "#5a3fb0",      # Dark purple
    "botao_hover": "#8d7aef",           # Lighter purple on hover
    "sucesso": "#6ecf7f",               # Verde
    "atencao": "#f5b866",               # Amarelo
    "erro": "#e86a6a",                  # Vermelho
}
```

**Status**: ✅ Funcional  
**Nota**: Header color foi corrigido no cleanup recente

---

### 5. `tesseract_config.py`

**Tipo**: Configuração de OCR  
**Linhas**: 72  
**Função**: Detectar e configurar Tesseract OCR automaticamente

**Funções**:

#### `find_tesseract() → Tuple[Optional[str], Optional[str]]`
Procura pelo executável tesseract em:
1. PATH do sistema
2. `C:\Program Files\Tesseract-OCR\`
3. `C:\Program Files (x86)\Tesseract-OCR\`
4. AppData local

Retorna `(caminho_executavel, caminho_tessdata)`

#### `apply_to_environment() → Tuple`
Configura `pytesseract.pytesseract.tesseract_cmd` e `TESSDATA_PREFIX`

**⚠️ Requisitos**:
- Tesseract OCR deve estar instalado
- Idioma Português (`por.traineddata`) deve estar disponível
- Em CI/CD, considerar download automático ou Docker

---

### 6. `ocr_funcoes.py`

**Tipo**: Core OCR  
**Linhas**: 200+  
**Função**: Processamento de imagens e extração OCR

**Funções Principais**:

#### `processar_imagem(nome_arquivo: str, imagens_dir: str) → Optional[str]`
Pipeline completo de OCR:
1. Validar arquivo existe e não é vazio
2. Chamar `preprocessar_imagem()`
3. Executar Tesseract com `--oem 3 --psm 3 -l por`
4. Retornar texto extraído ou None

```python
# Uso
texto = processar_imagem("documento.png", "./imagens")
if texto:
    print(f"✅ Extraído {len(texto)} caracteres")
else:
    print("❌ OCR falhou")
```

**Configuração Tesseract**:
- **OEM 3**: LSTM neural network (melhor qualidade)
- **PSM 3**: Segmentação automática (ideal para documentos)
- **-l por**: Idioma Português

#### `preprocessar_imagem(caminho_imagem: str) → Optional[Image.Image]`
Melhora qualidade da imagem para OCR:
1. Carregar com cv2
2. Converter para cinza (PIL)
3. Aplicar autocontraste
4. Aplicar sharpen filter

**Fallback**: Se cv2 falhar, tenta PIL puro

```python
# Pipeline: RGB → Cinza → Autocontrast → Sharpen
```

#### `criar_imagem_teste() → bool`
Cria imagem PNG de teste com texto simulado (documento fictício)

**Problemas Conhecidos**:
- ❌ Hardcoded fonts do Windows
- ❌ Sem suporte a fontes Unix/Linux

---

### 7. `ai_deepseek.py`

**Tipo**: Integração IA  
**Linhas**: 180+  
**Função**: Suporte para múltiplas IA com fallback automático

**Prioridade de IA** (em ordem):
1. ✅ **Groq API** (grátis, rápido) - `GROQ_API_KEY`
2. ✅ **OLLAMA Local** (privado) - `localhost:11434`
3. ✅ **DeepSeek API** (pago) - `DEEPSEEK_API_KEY`

**Funções Principais**:

#### `_build_client() → Optional[OpenAI]`
Tenta construir client em ordem de preferência

```python
# Resultado: OpenAI-compatible client
client = _build_client()
if client:
    print("✅ IA disponível")
else:
    print("❌ Nenhuma IA configurada")
```

#### `run_completion(prompt: str, system: Optional[str] = None, model: Optional[str] = None) → Optional[str]`
Executa chat completion

```python
resposta = run_completion(
    prompt="Traduz 'Olá' para inglês",
    system="Você é um tradutor",
    model="mixtral-8x7b-32768"  # Groq
)
```

#### `translate_with_deepseek(text: str, target_lang: str = "en") → Optional[str]`
Traduz texto usando IA

**⚠️ Variáveis de Ambiente Necessárias**:
```bash
GROQ_API_KEY=sk-xxx          # Se usar Groq
DEEPSEEK_API_KEY=sk-xxx      # Se usar DeepSeek
OLLAMA_HOST=http://localhost:11434  # Se usar Ollama
```

---

### 8. `database.py`

**Tipo**: ORM/Database  
**Linhas**: 300+  
**Função**: Gerenciador de banco de dados SQLite

**Classe Principal**: `Database`

#### Inicialização
```python
db = Database()  # Usa .ocr_documentos.db padrão
db = Database("caminho/custom.db")  # Custom path
```

#### Métodos CRUD

**Criar**:
```python
db.adicionar_documento(
    nome_arquivo="fatura_001.png",
    tipo="fatura",
    precisao=0.95
)

db.adicionar_texto_extraido(
    documento_id=1,
    texto="Texto extraído...",
    precisao=0.93,
    idioma="pt"
)
```

**Ler**:
```python
docs = db.listar_documentos(limite=100)
doc = db.buscar_por_id(doc_id=1)
docs_tipo = db.buscar_por_tipo("fatura")
stats = db.obter_estatisticas()
```

**Atualizar**:
```python
db.atualizar_documento(doc_id=1, tipo="contrato", precisao=0.98)
```

**Deletar**:
```python
db.deletar_documento(doc_id=1)  # Cascata: delete textos, chunks
```

**Schema**:
```python
def _criar_schema(self) -> None:
    # Cria tabelas: documentos, textos_extraidos, chunks
    # Cria índices para performance
```

---

### 9. `document_classifier.py`

**Tipo**: Classificação de documentos  
**Linhas**: 260+  
**Função**: Detectar tipo de documento automaticamente

**Tipos Detectáveis**:
- 💰 **Fatura** (invoice)
- 📋 **Contrato** (agreement)
- 🧾 **Recibo** (receipt)
- 👤 **Currículo** (CV)
- 📊 **Relatório** (report)
- 📄 **Artigo** (article/research)
- 📚 **Livro** (book)
- ✍️ **Formulário** (form)
- ✅ **Autorização** (authorization/certificate)
- 📁 **Outros** (unknown)

**Função Principal**:

#### `classificar_documento(texto: str, nome_arquivo: str = "", usar_ia_local: bool = True) → Tuple[str, float]`

**Pipeline de classificação**:
1. **Análise por Padrões** (40-50% confiança)
   - Regex com palavras-chave em português/inglês
   - Muito rápido (sem IA)
   - Exemplo: "fatura" → 45% confiança

2. **Se confiança < 0.8, usar IA Local** (70-95% confiança)
   - Ollama + Mistral
   - Análise semântica profunda
   - Exemplo: Contrato complexo → 89% confiança

**Exemplo**:
```python
tipo, confianca = classificar_documento(
    texto="FATURA Nº 001...",
    nome_arquivo="fatura_001.png",
    usar_ia_local=True
)
# Resultado: ("fatura", 0.92)
```

**Integração com Pipeline**:
```python
# Em processing_panel.py
tipo_detectado, confianca = self.gerenciador.adicionar_documento(
    nome_arquivo=imagem,
    texto_conteudo=resultado  # Passa para classificar
)
print(f"✅ Classificado como: {tipo_detectado} ({confianca*100:.0f}%)")
```

---

### 10. `embeddings.py`

**Tipo**: Vetorização de texto  
**Linhas**: 80+  
**Função**: Gerar embeddings para busca semântica

**Modelo**: Ollama nomic-embed-text
- 384 dimensões
- Modelo leve
- Rápido para CPU

**Funções**:

#### `gerar_embedding(texto: str) → Optional[np.ndarray]`
Gera embedding de 384 dimensões

```python
embedding = gerar_embedding("Este é um texto")
if embedding is not None:
    print(f"✅ Embedding gerado: {embedding.shape}")  # (384,)
else:
    print("❌ Ollama não disponível")
```

#### `similaridade_cosseno(v1: np.ndarray, v2: np.ndarray) → float`
Calcula similaridade entre dois vetores (-1 a 1)

```python
sim = similaridade_cosseno(embedding1, embedding2)
if sim > 0.7:
    print("✅ Textos são similares")
```

**⚠️ Requisito**: Ollama deve estar rodando

```bash
ollama serve &
ollama pull nomic-embed-text
```

**Histórico de Mudanças**:
- ❌ **Removido**: `_groq_embedding()` com `eval()` vulnerável
- ❌ **Removido**: Suporte a Groq API (RCE risk)
- ✅ **Mantido**: Ollama local (seguro, privado)

---

### 11. `semantic_search.py`

**Tipo**: Busca semântica  
**Linhas**: 120+  
**Função**: Encontrar chunks similares em documentos

**Função Principal**:

#### `buscar_chunks_relevantes(query: str, db_path: str = ".ocr_documentos.db", top_k: int = 3, limite_similaridade: float = 0.3) → List[Tuple[str, float]]`

Pipeline:
1. Gerar embedding da query
2. Recuperar todos chunks com embeddings do BD
3. Calcular similaridade cosseno
4. Filtrar por score mínimo (default 0.3)
5. Retornar top K resultados ordenados

```python
resultados = buscar_chunks_relevantes(
    query="Valor da fatura",
    top_k=5,
    limite_similaridade=0.5
)

for chunk_text, score in resultados:
    print(f"Score: {score:.2f}")
    print(f"Texto: {chunk_text[:100]}...")
```

#### `indexar_chunks(db_path: str = ".ocr_documentos.db") → int`
Gera embeddings para todos os chunks sem embedding

```python
qtd_indexados = indexar_chunks()
print(f"✅ {qtd_indexados} chunks indexados")
```

**Casos de Uso**:
- Encontrar faturas com valor > R$ 1000
- Buscar contratos com cláusula específica
- Procurar documentos por similaridade

---

### 12. `history.py`

**Tipo**: Gerenciamento de histórico  
**Linhas**: 180+  
**Função**: Persistência de metadados de documentos

**Classe Principal**: `GerenciadorDocumentos`

#### Inicialização
```python
gerenciador = GerenciadorDocumentos("./resultados")
```

#### Métodos

```python
# Adicionar documento com classificação automática
tipo, confianca = gerenciador.adicionar_documento(
    nome_arquivo="fatura.png",
    tipo_documento=None,  # Auto-classificar
    precisao=0.95,
    texto_conteudo="Texto OCR..."
)

# Buscar documentos
todos = gerenciador.buscar_documentos()
faturas = gerenciador.buscar_documentos(tipo="fatura")

# Estatísticas
stats = gerenciador.obter_estatisticas()
# {
#   'total_documentos': 42,
#   'por_tipo': {'fatura': 15, 'contrato': 8},
#   'tamanho_total_mb': 125.5
# }
```

**Funções Utilitárias**:

#### `exportar_para_csv(gerenciador, dest_dir=None) → Optional[str]`
Exporta histórico para CSV

```python
caminho = exportar_para_csv(gerenciador)
# CSV com colunas: ID, Arquivo, Tipo, Data Processamento, Precisão
```

#### `gerar_relatorio_estatisticas(gerenciador) → str`
Gera relatório em texto

---

### 13. `pdf_tools.py`

**Tipo**: Processamento de PDFs  
**Linhas**: 100+  
**Função**: Extrair texto de PDFs e traduzir

**Dependência**: `pypdf` (não `PyPDF2`)

**Funções**:

#### `extract_pdf_text(pdf_path: str) → str`
Extrai texto de todas as páginas

```python
texto = extract_pdf_text("documento.pdf")
# Retorna: "[p.1]\nTexto página 1...\n[p.2]\nTexto página 2..."
```

#### `process_pdf(pdf_path: str, resultados_dir: str, target_lang: Optional[str] = None) → Tuple[str, Optional[str]]`
Pipeline completo:
1. Extrair texto
2. Salvar em `{nome}_texto.txt`
3. Se `target_lang` especificado, traduzir
4. Salvar em `{nome}_traduzido_{lang}.txt`

```python
texto_path, traducao_path = process_pdf(
    pdf_path="relatorio.pdf",
    resultados_dir="./resultados",
    target_lang="en"  # Traduzir para inglês
)
# Resultado:
# texto_path: "./resultados/relatorio_texto.txt"
# traducao_path: "./resultados/relatorio_traduzido_en.txt"
```

**Problemas Conhecidos**:
- ⚠️ PDFs com imagens (scaneados) não funcionam sem OCR adicional
- ⚠️ Textos em colunas podem ser extraídos fora de ordem

---

### 14. `memory.py`

**Tipo**: Gerenciamento de sessões IA  
**Linhas**: 150+  
**Função**: Manter histórico de conversas com IA

**Banco de Dados**: `.ocr_conversa.db` (separado)

**Classe Principal**: `ConversaAI`

```python
# Criar/recuperar sessão
conversa = ConversaAI(sessao_id="usuario_123")

# Adicionar mensagem
conversa.adicionar_mensagem(
    conteudo="Traduz 'hello' para português",
    role="user"
)

# Obter histórico (últimas 20 mensagens)
historico = conversa.obter_historico()
```

**Uso em Chat**:
```python
# Context window com histórico
sistema_prompt = "Você é um assistente OCR"
contexto = conversa.obter_historico_formatado()
# Passar contexto + nova mensagem para IA
```

---

### 15. `auto_updater.py`

**Tipo**: Sistema de atualização  
**Linhas**: 200+  
**Função**: Verificar e baixar atualizações do GitHub

**Classe Principal**: `UpdateChecker`

**Fluxo**:
1. Comparar versão local com latest release do GitHub
2. Se nova versão disponível, fazer download
3. Extrair/instalar arquivos

```python
checker = UpdateChecker()
resultado = checker.check_for_updates(timeout=5)

if resultado['available']:
    print(f"Nova versão: {resultado['latest_version']}")
    checker.download_update(resultado['download_url'])
    checker.apply_update(caminho_arquivo)
```

**⚠️ Requisito**: `version.py` deve ter GITHUB_REPO_OWNER e GITHUB_REPO_NAME corretos

---

## Componentes GUI

### 1. `gui_ocr.py`

**Tipo**: Aplicação principal  
**Linhas**: 700+  
**Framework**: CustomTkinter (Tkinter moderno com tema dark)

**Classe**: `OCRguiModerna`

#### Estrutura da Janela

```
┌─────────────────────────────────────────┐
│ 📄 SISTEMA OCR                    v1.0.0│  ← Header (70px)
│ Processamento Inteligente               │
├─────────────────────────────────────────┤
│ [🖼️ Processar] [✨ Teste] [📂 Result] │  ← Tab buttons
├─────────────────────────────────────────┤
│                                         │
│ LEFT SIDE (40%)     RIGHT SIDE (60%)    │
│ ┌──────────────┐   ┌──────────────────┐ │
│ │ 📸 Imagens   │   │ ✅ Resultado da  │ │
│ │              │   │    Extração      │ │
│ │ [Img1] ☑     │   │                  │ │
│ │ [Img2] ☐     │   │ [Texto extraído] │ │
│ │ [Img3] ☑     │   │                  │ │
│ │              │   │ [▶️ Proc Sel]    │ │
│ │ [🔄 Atualiz] │   │ [⚡ Proc Tudo]   │ │
│ └──────────────┘   │ [📄 PDF → TXT]   │ │
│                    └──────────────────┘ │
└─────────────────────────────────────────┘
```

#### Métodos Principais

**Inicialização**:
```python
def __init__(self, root):
    # Resolve caminhos (imagens_dir, resultados_dir)
    # Cria interface
    # Inicia gerenciador de documentos
```

**Abas Implementadas**:
- ✅ **Processar**: Seleção de imagens + processamento
- ✅ **Criar Teste**: Gera imagem de teste
- ✅ **Resultados**: Visualiza arquivos processados
- ✅ **Histórico**: Lista documentos com filtro

**Abas Removidas** (GUI Cleanup):
- ❌ **Chat IA**: Código pronto em `chat_panel.py`, aguarda integração
- ❌ **Dashboard**: Código pronto em `dashboard.py`, aguarda integração
- ❌ **Relatório**: Funcionalidade removida (exportar CSV já existe)

#### Resolução de Caminhos

```python
def _resolve_paths(self):
    # Prioridade:
    # 1. Argumento CLI: python gui_ocr.py /path/to/imagens
    # 2. Config JSON salvo
    # 3. Pasta padrão: ./imagens e ./resultados
```

---

### 2. `image_selector.py`

**Tipo**: Componente GUI (widget)  
**Linhas**: 150+  
**Função**: Seletor visual de imagens com multi-select

**Classe**: `ImageSelector(ctk.CTkFrame)`

**Componentes**:
- Header com título e contador
- Canvas com scrollbar para lista
- Checkbox visual para cada imagem
- Botões: Atualizar, Procurar, Selecionar Tudo, Limpar

```python
selector = ImageSelector(
    parent=left_frame,
    imagens_dir="./imagens",
    on_select_change=callback_fn  # Chamado quando seleção muda
)
selector.pack(fill="both", expand=True)

# Obter seleção
selecionadas = selector.get_selected()  # Set de nomes
```

**Métodos**:
```python
selector.refresh()              # Recarregar lista de imagens
selector.select_all()           # Marcar todas
selector.clear_selection()      # Desmarcar todas
selector.open_folder()          # Abrir Explorer
```

---

### 3. `processing_panel.py`

**Tipo**: Componente GUI  
**Linhas**: 200+  
**Função**: Executar OCR e exibir resultados

**Classe**: `ProcessingPanel(ctk.CTkFrame)`

**Componentes**:
- Título "✅ Resultado da Extração"
- ScrolledText para output
- Botões: Processar Selecionadas, Processar Tudo, PDF→TXT, Selecionar Pasta

```python
panel = ProcessingPanel(
    parent=right_frame,
    imagens_dir="./imagens",
    resultados_dir="./resultados",
    process_image_fn=processar_imagem,
    listar_images_fn=listar_imagens,
    gerenciador=GerenciadorDocumentos(...),
    get_selected_fn=lambda: selector.get_selected()
)
panel.pack(fill="both", expand=True)
```

**Métodos**:
```python
panel.process_selected()   # Processar imagens selecionadas
panel.process_all()        # Processar todas as imagens
panel.process_pdf_dialog()  # Dialog para selecionar PDF
panel.process_folder_dialog()  # Dialog para selecionar pasta
```

**Saída no ScrolledText**:
```
⏳ Processando 2 imagem(ns)...

🔄 fatura_001.png...
✅ OK (fatura)

🔄 contrato_xyz.png...
✅ OK (contrato)

==================================================
📊 RESUMO: 2 processadas, 0 erros
```

---

### 4. `results_viewer.py`

**Tipo**: Componente GUI  
**Linhas**: 150+  
**Função**: Visualizar e gerenciar arquivos processados

**Classe**: `ResultsViewer(ctk.CTkFrame)`

**Layout**:
```
┌─────────────────────────┐
│ 📂 Resultados Processa  │ [🔄 Atualizar]
├──────────┬──────────────┤
│ Listbox  │  Preview     │
│ (LEFT)   │  (RIGHT)     │
│          │              │
│ [Abrir]  │ [Pré-vis]    │
└──────────┴──────────────┘
```

**Funcionalidades**:
- Listar arquivos TXT em resultados_dir
- Seleção múltipla
- Pré-visualização de conteúdo
- Abrir pasta no Explorer
- Remover arquivos selecionados

```python
viewer = ResultsViewer(
    parent=frame,
    resultados_dir="./resultados/textos_extraidos"
)
```

---

### 5. `chat_panel.py`

**Tipo**: Componente GUI (não integrado atualmente)  
**Linhas**: 150+  
**Função**: Chat com IA (pronto para integração)

**Status**: ✅ Código pronto, ❌ Não integrado na GUI

```python
# Código de exemplo (não está em uso atualmente)
chat = ChatPanel(
    parent=frame,
    sessao_id="usuario_123"
)
chat.pack(fill="both", expand=True)
```

**Problemas Conhecidos**:
- ⚠️ Não está integrado na GUI principal
- ⚠️ Aguarda definição de quando ativar (nova aba)

---

### 6. `dashboard.py`

**Tipo**: Componente GUI (não integrado atualmente)  
**Linhas**: 100+  
**Função**: Exibir estatísticas (pronto para integração)

**Status**: ✅ Código pronto, ❌ Não integrado na GUI

```python
# Código de exemplo
dashboard = StatsPanel(parent=frame, db=db)
dashboard.pack(fill="both", expand=True)
```

---

## Pipeline de Processamento

### Fluxo Completo: Do Arquivo ao Armazenamento

```
1. ENTRADA (Usuário seleciona arquivo)
   ↓
2. VALIDAÇÃO
   ├─ Arquivo existe?
   ├─ Arquivo é válido (formato, tamanho)?
   └─ Espaço em disco suficiente?
   ↓
3. PRÉ-PROCESSAMENTO
   ├─ Carregar com cv2
   ├─ Converter para cinza
   ├─ Autocontraste
   └─ Sharpen
   ↓
4. OCR (Tesseract)
   ├─ PSM 3 (auto segmentation)
   ├─ OEM 3 (LSTM)
   └─ Idioma Português (-l por)
   ↓
5. CLASSIFICAÇÃO
   ├─ Análise por Padrões (regex) → 40-50% confiança
   ├─ Se < 0.8: Chamar Ollama → 70-95% confiança
   └─ Determinar tipo_documento
   ↓
6. CHUNKING (Divisão em trechos)
   ├─ Dividir em chunks de ~250-500 chars
   └─ Manter metadados (início, fim)
   ↓
7. EMBEDDING
   ├─ Para cada chunk: Ollama nomic-embed-text
   └─ Gerar vetor 384-dim
   ↓
8. PERSISTÊNCIA
   ├─ Salvar texto em ./resultados/{nome}_texto.txt
   ├─ Inserir em BD: documentos + metadados
   ├─ Inserir em BD: textos_extraidos
   ├─ Inserir em BD: chunks + embeddings
   └─ Atualizar histórico
   ↓
9. BUSCA SEMÂNTICA
   └─ Índice automático para queries
   ↓
10. SAÍDA
    └─ Retornar ao usuário: (tipo, confiança)
```

### Exemplo Prático de Processamento

```python
# 1. Usuário seleciona imagem na GUI
imagem = "fatura_001.png"

# 2. Processing Panel chama:
resultado_texto = processar_imagem(imagem, "./imagens")
# Resultado: "FATURA Nº 001\nCliente: XYZ\n..."

# 3. Classificar documento
tipo, confianca = classificar_documento(
    texto=resultado_texto,
    nome_arquivo=imagem
)
# (tipo="fatura", confianca=0.92)

# 4. Salvar no BD
gerenciador.adicionar_documento(
    nome_arquivo=imagem,
    tipo_documento=tipo,
    texto_conteudo=resultado_texto
)

# 5. Criar chunks e embeddings
chunks = dividir_em_chunks(resultado_texto, tamanho=500)
for chunk in chunks:
    embedding = gerar_embedding(chunk)
    db.adicionar_chunk(
        texto_id=1,
        conteudo=chunk,
        embedding=embedding
    )

# 6. Exibir resultado ao usuário
print(f"✅ Fatura processada com 92% de confiança")
```

---

## Formas de Empacotamento

### 1. Empacotamento como EXE (PyInstaller)

**Arquivo**: `ocr.spec` ou `build_exe.py`

**Comando**:
```bash
pyinstaller --onefile --windowed --icon=icone.png ocr.spec
```

**Resultado**: `dist/ocr.exe` (executável standalone)

**Requisitos**:
- PyInstaller instalado
- Icone PNG (opcional)
- Tesseract OCR em PATH ou bundled

**Problemas Conhecidos**:
- ❌ Tamanho grande (~200MB com Tesseract)
- ❌ Slow startup (unpacking DLLs)
- ❌ Antivírus pode detectar como suspeito

**Melhorias**:
- Usar UPX para comprimir
- Separar dados (Tesseract) em pasta
- Codesign/notarize para macOS

---

### 2. Empacotamento como Instalador (NSIS ou Inno)

**Arquivo**: `criar_pacote_distribuicao.bat`

**Comando**:
```bash
# Criar instalador NSIS
makensis instalador.nsi
```

**Resultado**: `OCRDocumentos-1.0.0-setup.exe`

**Vantagens**:
- ✅ Instalação padrão Windows
- ✅ Atalhos no menu Iniciar
- ✅ Registro no Windows (desinstalação)
- ✅ Dependências gerenciadas

---

### 3. Empacotamento como ZIP

**Arquivo**: `build_exe.bat` ou `install.py`

**Comando**:
```bash
python build_exe.py --format zip
```

**Resultado**: `ocrdocumentos-1.0.0.zip`

**Conteúdo**:
```
ocr-documentos/
├── ocr.exe
├── tesseract/
├── recursos/
│   ├── icones/
│   └── configs/
└── README.txt
```

---

### 4. Empacotamento Python (pip)

**Arquivo**: `setup.py` ou `pyproject.toml`

```bash
pip install -e .
# ou
pip install /path/to/ocrdocumentos.whl
```

**Vantagens**:
- Instalação padrão Python
- Gerenciamento de dependências
- Integração com ambientes virtuais

---

### 5. Empacotamento como Docker

**Arquivo**: `Dockerfile` (não presente, seria adicionar)

```dockerfile
FROM python:3.10-slim

# Instalar Tesseract
RUN apt-get update && apt-get install -y tesseract-ocr

# Copiar código
COPY . /app
WORKDIR /app

# Instalar dependências
RUN pip install -r requirements.txt

# Iniciar
CMD ["python", "codigo/gui_ocr.py"]
```

**Comando**:
```bash
docker build -t ocr-documentos:1.0.0 .
docker run -e DISPLAY=$DISPLAY ocr-documentos:1.0.0
```

---

## Alterações Importantes e Debts Técnicos

### ✅ Alterações Realizadas Recentemente

#### 1. **GUI Cleanup (Maio 2026)** ✨

**Status**: ✅ CONCLUÍDO

**Mudanças**:
- ✅ Corrigida "tarja preta" do header
- ✅ Removida duplicação de "Imagens Disponíveis"
- ✅ Reduzidas abas de 7 para 4 (apenas funcionais)
- ✅ Removidas 6 funções órfãs
- ✅ Consolidado layout visual

**Referência**: `GUI_CLEANUP_CONCLUIDO.md`

---

#### 2. **Classificação de Documentos Inteligente** 📊

**Status**: ✅ IMPLEMENTADO

**Mudanças**:
- ✅ Criado `document_classifier.py` (260 linhas)
- ✅ Dual-stage: Padrões + IA Local
- ✅ 10 tipos detectáveis
- ✅ Integrado em `history.py` e `processing_panel.py`
- ✅ Passagem automática de conteúdo para classificação

---

#### 3. **Remoção de Vulnerabilidade Groq eval()** 🔒

**Status**: ✅ CORRIGIDO

**Mudanças**:
- ❌ Removido: `_groq_embedding()` com `eval()`
- ❌ Removido: Suporte a Groq para embeddings
- ✅ Mantido: Groq para chat (seguro - usa OpenAI client)
- ✅ Implementado: Ollama local exclusivo para embeddings

**Referência**: `embeddings.py`

---

#### 4. **Integração de Classificação no Pipeline OCR** 🔄

**Status**: ✅ IMPLEMENTADO

**Mudanças**:
- ✅ `history.py` agora auto-classifica documentos
- ✅ `processing_panel.py` passa conteúdo OCR para classificar
- ✅ Exibição de tipo + confiança ao usuário
- ✅ Ícones emoji por tipo de documento

---

### ⚠️ Debts Técnicos (Não Críticos)

#### 1. **Typos em Imports** 📝

**Localização**: `__init__.py`

**Problema**: Alguns imports usam `cdigo/` em vez de `codigo/`

```python
# ❌ ERRADO
from cdigo.history import ...
from cdigo.config import ...

# ✅ CORRETO
from codigo.history import ...
from codigo.config import ...
```

**Impacto**: Baixo (fallback silencioso)  
**Prioridade**: Baixa  
**Esforço**: 5 minutos

---

#### 2. **Chat Panel Não Integrado** 💬

**Status**: ✅ Código pronto, ❌ Não integrado

**Código**: `chat_panel.py` (150 linhas, funcional)

**Problema**: Aba "Chat IA" foi removida na limpeza GUI

**Solução**: Aguardar decisão sobre integração

---

#### 3. **Dashboard Não Integrado** 📈

**Status**: ✅ Código pronto, ❌ Não integrado

**Código**: `dashboard.py` (100 linhas, funcional)

**Problema**: Aba "Estatísticas" foi removida na limpeza GUI

**Solução**: Aguardar decisão sobre integração

---

#### 4. **Sem Validação de Schema de Config** 🔧

**Localização**: `config.py`

**Problema**: Sem validação de campos obrigatórios

```python
# Falta isso:
SCHEMA_CONFIG = {
    "imagens_dir": {"type": str, "required": True},
    "resultados_dir": {"type": str, "required": True},
}
```

**Impacto**: Médio (config inválida causa erro silencioso)  
**Prioridade**: Média  
**Esforço**: 20 minutos

---

#### 5. **Hardcoded Paths em Tesseract Config** 🖥️

**Localização**: `tesseract_config.py`

**Problema**: Paths só funcionam em Windows

```python
# ❌ Só Windows
candidates += [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
]
```

**Solução**: Adicionar paths Linux/macOS

```python
# ✅ Multi-plataforma
if sys.platform == "linux":
    candidates += ["/usr/bin/tesseract", "/snap/bin/tesseract"]
elif sys.platform == "darwin":
    candidates += ["/usr/local/bin/tesseract"]
```

**Impacto**: Médio (não funciona em Linux)  
**Prioridade**: Média  
**Esforço**: 30 minutos

---

#### 6. **OCR sem Fallback para Imagens Ruins** 🖼️

**Localização**: `ocr_funcoes.py`

**Problema**: Se OCR retorna texto vazio, não há retry

```python
# ❌ Sem retry
texto = pytesseract.image_to_string(...)
if not texto:
    return None  # Falha silenciosa
```

**Solução**: Implementar retry com configs alternativas

```python
# ✅ Com retry
for psm in [3, 6, 11]:  # PSM different
    texto = pytesseract.image_to_string(img, config=f"--psm {psm}")
    if texto.strip():
        return texto
```

**Impacto**: Médio (alguns documentos não são processados)  
**Prioridade**: Média  
**Esforço**: 1 hora

---

#### 7. **Sem Tratamento de Timeout em IA** ⏱️

**Localização**: `ai_deepseek.py`

**Problema**: Chamadas à IA podem travar indefinidamente

```python
# ❌ Sem timeout
client.chat.completions.create(...)  # Pode travar
```

**Solução**: Adicionar timeout

```python
# ✅ Com timeout
try:
    resposta = client.chat.completions.create(
        model=mdl,
        messages=[...],
        temperature=0.2,
        timeout=30  # 30 segundos
    )
except TimeoutError:
    return "Timeout na IA"
```

**Impacto**: Alto (GUI fica travada)  
**Prioridade**: Alta  
**Esforço**: 30 minutos

---

### 🚀 Melhorias Planejadas (Não Iniciadas)

#### 1. **Suporte a OCR com Imagens Scaneadas**
- Adicionar SkewCorrection
- Implementar deskewing automático
- Testar com documentos inclinados

#### 2. **Parallelização de Processamento**
- Usar `ThreadPoolExecutor` para múltiplas imagens
- Melhorar throughput em batch
- Adicionar barra de progresso

#### 3. **Suporte a Múltiplos Idiomas**
- Auto-detectar idioma
- Suporte OCR multi-language
- Interface localizável

#### 4. **Busca Avançada**
- Índice full-text no SQLite
- Filtros por data, tipo, confiança
- Exportação de buscas

#### 5. **API REST**
- Endpoint `/ocr/processar`
- Endpoint `/busca/semantica`
- Autenticação básica

---

## Problemas Conhecidos

### 🔴 Críticos (Afetam Funcionalidade Principal)

#### 1. **Ollama Offline Trava Classificação** 🌐

**Sintoma**: Classificação demora muito ou trava

**Causa**: Se Ollama não está rodando, tenta timeout indefinido

**Solução Temporária**:
```bash
ollama serve &
ollama pull nomic-embed-text
```

**Fix Permanente**: Adicionar timeout em `ai_deepseek.py`

---

#### 2. **Tesseract Não Encontrado** 🔍

**Sintoma**: "Tesseract is not installed or tesseract is not in PATH"

**Causa**: Tesseract não instalado ou não em PATH

**Solução**:
```bash
# Windows
choco install tesseract
# ou baixar de: https://github.com/UB-Mannheim/tesseract/wiki

# Linux
sudo apt install tesseract-ocr tesseract-ocr-por

# macOS
brew install tesseract
```

---

### 🟡 Médios (Afetam Alguns Casos)

#### 3. **Imagens Muito Grandes Causam Lag** 📸

**Sintoma**: GUI fica lenta ao processar imagens > 10MB

**Causa**: Sem compressão de pré-processamento

**Solução**: Adicionar resize automático

```python
# Em preprocessar_imagem()
if imagem.width > 3000:
    escala = 3000 / imagem.width
    imagem = imagem.resize((int(imagem.width * escala), int(imagem.height * escala)))
```

---

#### 4. **PDFs Sem Texto (Scaneados) Não Funcionam** 📄

**Sintoma**: `extract_pdf_text()` retorna vazio para PDFs scaneados

**Causa**: Não há OCR para PDFs

**Solução**: Usar OCR + PDF em pipeline

```python
# Detectar PDF scaneado e processar página por página com Tesseract
```

---

### 🟢 Baixos (Cosméticos ou Raros)

#### 5. **Alguns Emojis não Renderizam no Windows 7** 😢

**Sintoma**: Emojis aparecem como quadrados em Windows 7

**Causa**: Sem suporte nativo para emoji

**Impacto**: Apenas visual  
**Solução**: Usar fallback ASCII

---

#### 6. **Configurações Salvas Não Persistem** 💾

**Sintoma**: Caminhos personalizados voltam ao padrão após restart

**Causa**: Config não salva ao sair

**Solução**: Chamar `save_config()` ao fechar app

```python
def on_closing():
    cfg = {
        'imagens_dir': self.imagens_dir,
        'resultados_dir': self.resultados_dir,
    }
    save_config(cfg)
    self.root.destroy()

self.root.protocol("WM_DELETE_WINDOW", on_closing)
```

---

## Stack de Dependências

### Dependências Obrigatórias

| Pacote | Versão | Uso | Status |
|--------|--------|-----|--------|
| `customtkinter` | >=5.0 | GUI moderna | ✅ |
| `pytesseract` | >=0.3 | OCR wrapper | ✅ |
| `pillow` | >=9.0 | Processamento imagem | ✅ |
| `opencv-python` | >=4.5 | Pré-processamento | ✅ |
| `numpy` | >=1.21 | Arrays/embeddings | ✅ |
| `openai` | >=1.0 | Chat completion API | ✅ |
| `pypdf` | >=4.0 | Extração PDF | ✅ |
| `ollama` | >=0.1 | Embeddings Ollama | ✅ |

### Dependências Opcionais

| Pacote | Versão | Uso | Status |
|--------|--------|-----|--------|
| `deep-translator` | >=1.11 | Tradução fallback | ⚠️ |
| `httpx` | >=0.24 | HTTP client | ⚠️ |

### Dependências Externas (Sistema)

| Software | Versão | Uso | Status |
|----------|--------|-----|--------|
| `Tesseract OCR` | >=5.0 | OCR motor | ✅ **OBRIGATÓRIO** |
| `Ollama` | >=0.0 | IA local | ⚠️ Opcional |
| `Python` | >=3.8 | Runtime | ✅ |

### Arquivo: `requirements.txt`

```
customtkinter>=5.0
pytesseract>=0.3.10
Pillow>=9.0
opencv-python>=4.5
numpy>=1.21
openai>=1.0
pypdf>=4.0
ollama>=0.1
deep-translator>=1.11
httpx>=0.24
```

### Instalação de Dependências

```bash
# 1. Criar ambiente virtual
python -m venv .venv
.venv\Scripts\activate  # Windows
source .venv/bin/activate  # Linux/macOS

# 2. Instalar dependencies Python
pip install -r requirements.txt

# 3. Instalar Tesseract (obrigatório)
# Windows: https://github.com/UB-Mannheim/tesseract/wiki
# Linux: sudo apt install tesseract-ocr tesseract-ocr-por
# macOS: brew install tesseract

# 4. Instalar Ollama (opcional, para embeddings locais)
# https://ollama.ai/
# ollama pull nomic-embed-text

# 5. Executar
python codigo/gui_ocr.py
```

---

## Guia de Extensibilidade

### Adicionar Novo Tipo de Documento

**Arquivo**: `document_classifier.py`

**Passos**:

1. **Adicionar padrões** (função `_classificar_por_padrao`):

```python
padroes = {
    # ... tipos existentes ...
    "novo_tipo": {
        "keywords": [
            r"palavra_chave_1",
            r"palavra_chave_2",
            r"expressão regex"
        ],
        "peso": 0.85
    }
}
```

2. **Adicionar ícone** (função `obter_icone_tipo`):

```python
iconesEmoji = {
    # ...
    "novo_tipo": "🎯",
}
```

3. **Testar**:

```python
tipo, conf = classificar_documento("Texto com palavra_chave_1...")
assert tipo == "novo_tipo"
```

---

### Adicionar Nova Aba à GUI

**Arquivo**: `gui_ocr.py`

**Passos**:

1. **Adicionar botão** em `criar_abas()`:

```python
tabs_config = [
    # ...
    ("🆕 Nova Aba", "nova_aba"),
]
```

2. **Criar método** `criar_aba_nova_aba()`:

```python
def criar_aba_nova_aba(self):
    frame = ctk.CTkFrame(self.content_frame, fg_color=PALETA["fundo_claro"])
    frame.pack(fill="both", expand=True, padx=15, pady=15)
    
    label = ctk.CTkLabel(frame, text="Conteúdo da nova aba")
    label.pack()
```

3. **Adicionar ao switch** em `mudar_aba()`:

```python
elif tab_name == "nova_aba":
    self.criar_aba_nova_aba()
```

---

### Adicionar Nova IA (além de Groq/OLLAMA/DeepSeek)

**Arquivo**: `ai_deepseek.py`

**Passos**:

1. **Adicionar ao `_build_client()`**:

```python
def _build_client():
    # 1. Groq
    # 2. OLLAMA
    # 3. NEW_IA
    nova_ia_key = os.getenv("NOVA_IA_API_KEY")
    if nova_ia_key:
        try:
            client = NovaIAClient(api_key=nova_ia_key)
            return client
        except Exception:
            pass
    # 4. DeepSeek
```

2. **Testar**:

```bash
export NOVA_IA_API_KEY=sk-xxx
python -c "from ai_deepseek import _build_client; print(_build_client())"
```

---

### Adicionar Novo Componente GUI

**Exemplo**: Novo painel de análise

**Arquivo**: `novo_painel.py`

```python
import customtkinter as ctk
from .theme import PALETA

class NovoPanel(ctk.CTkFrame):
    def __init__(self, parent, **kwargs):
        super().__init__(parent, **kwargs)
        
        titulo = ctk.CTkLabel(
            self,
            text="📊 Novo Painel",
            font=("Segoe UI", 12, "bold"),
            text_color=PALETA["accent"]
        )
        titulo.pack(anchor="w", pady=(0, 10))
        
        # Resto do código...
```

**Uso em GUI**:

```python
# Em gui_ocr.py
from .novo_painel import NovoPanel

# Em criar_aba_nova_aba()
painel = NovoPanel(frame)
painel.pack(fill="both", expand=True)
```

---

### Adicionar Pipeline de Pós-Processamento

**Exemplo**: Limpeza de texto após OCR

**Localização**: `ocr_funcoes.py`

**Função**:

```python
def limpar_texto_ocr(texto: str) -> str:
    """Remove erros comuns de OCR."""
    # Remove linhas em branco múltiplas
    texto = re.sub(r'\n\n+', '\n\n', texto)
    
    # Corrige espaçamento entre palavras
    texto = re.sub(r'\s+', ' ', texto)
    
    # Remover caracteres de controle
    texto = ''.join(c for c in texto if ord(c) >= 32 or c in '\n\t')
    
    return texto.strip()

# Integrar em processar_imagem()
texto = pytesseract.image_to_string(imagem_processada, config=config)
texto = limpar_texto_ocr(texto)  # Adicionar aqui
```

---

### Adicionar Suporte a Novo Formato de Arquivo

**Exemplo**: Suporte a TIFF

**Localização**: `ocr_funcoes.py`

```python
FORMATOS_SUPORTADOS = {
    '.png': True,
    '.jpg': True,
    '.jpeg': True,
    '.bmp': True,
    '.tiff': True,  # Novo
    '.tif': True,   # Novo
}

def processar_imagem(nome_arquivo, imagens_dir):
    # Validar formato
    extensao = os.path.splitext(nome_arquivo)[1].lower()
    if extensao not in FORMATOS_SUPORTADOS:
        print(f"❌ Formato não suportado: {extensao}")
        return None
    # ... resto do código
```

---

## Conclusão

Este documento oferece uma visão técnica **completa e profunda** do sistema OCR Documentos:

- ✅ **19 módulos** documentados em detalhes
- ✅ **6 componentes GUI** explicados
- ✅ **Schema de banco de dados** normalizado (3 tabelas + índices)
- ✅ **5 formas de empacotamento** descritas
- ✅ **Alterações recentes** e debts técnicos catalogados
- ✅ **7 problemas conhecidos** com soluções
- ✅ **Guia de extensibilidade** com exemplos práticos

**Status Atual**: Sistema estável em produção com limpeza GUI concluída.

**Próximas Prioridades**:
1. Integrar Chat Panel e Dashboard na GUI
2. Adicionar timeout em chamadas IA
3. Suporte multi-plataforma em Tesseract
4. Parallelização de OCR

**Data de Atualização**: Maio 28, 2026  
**Versão**: 1.0.0

---

**Fim da Documentação**
