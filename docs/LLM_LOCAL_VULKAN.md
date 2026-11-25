# Execução de LLM Local com Vulkan (`llama-server`)

Este guia documenta como iniciar um servidor de inferência local compatível com a API da OpenAI utilizando o executável `llama-server` do projeto `llama.cpp` com aceleração por GPU via backend Vulkan.

Esta configuração atende diretamente à hipótese do TCC de **processamento 100% local com aceleração por hardware (RX 7600 / AMD / Vulkan)** sem dependência de serviços externos em nuvem.

---

## 1. Comando de Execução

No terminal (PowerShell ou Prompt de Comando), execute:

```powershell
llama-server -m models/seu_modelo.gguf -ngl 99 -c 4096 --port 8080
```

### Parâmetros:
- `-m <caminho.gguf>`: Caminho para o modelo quantizado em formato GGUF (ex: Qwen2.5-3B-Instruct-Q4_K_M.gguf, Llama-3.2-3B-Instruct-Q4_K_M.gguf).
- `-ngl 99` (*Number of GPU Layers*): Move todas as camadas neurais para a VRAM da GPU via Vulkan.
- `-c 4096` (*Context Size*): Tamanho da janela de contexto (4096 tokens é ideal para documentos e históricos escolares).
- `--port 8080`: Porta de escuta da API compatível com OpenAI (endereço padrão configurado no roteador: `http://127.0.0.1:8080/v1`).

---

## 2. Modelos Recomendados para RX 7600 (8 GB VRAM)

| Modelo | Tamanho GGUF | Consumo VRAM | Velocidade Média |
|---|---|---|---|
| **Qwen 2.5 3B Instruct (Q4_K_M)** | ~2.1 GB | ~3.0 GB | > 45 tok/s |
| **Llama 3.2 3B Instruct (Q4_K_M)** | ~2.2 GB | ~3.1 GB | > 40 tok/s |
| **Qwen 2.5 7B Instruct (Q4_K_M)** | ~4.7 GB | ~5.8 GB | > 22 tok/s |

---

## 3. Integração com o OCR_Documentos

O roteador (`codigo/llm_router.py`) detecta e prioriza automaticamente o endpoint `http://127.0.0.1:8080/v1` (`local_openai`) como o primeiro da cadeia:
1. `local_openai` (`http://127.0.0.1:8080/v1`)
2. `ollama` (`http://127.0.0.1:11434`)
3. Provedores em nuvem (somente se `modo_privado` estiver inativo e o dado não for sensível).
