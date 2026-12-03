import ollama

try:
    resposta = ollama.embed(
        model="nomic-embed-text",
        input="texto de teste"
    )
    print("Success!")
    print(type(resposta))
    vetor = resposta.get("embeddings", [[]])[0]
    print(f"Vetor: {vetor[:5]}...")
    print(f"Dims: {len(vetor)}")
except Exception as e:
    print(f"Error: {e}")