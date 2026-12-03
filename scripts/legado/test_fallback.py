from codigo.embeddings import embed_textos, obter_status_embedding

# Check status
status = obter_status_embedding()
print('Status do embedding:')
print('  disponivel:', status['disponivel'])
print('  modelo:', status['modelo'])
print('  ollama_ativo:', status['ollama_ativo'])

# Test embed_textos
print('\nEmbedding textos:')
result = embed_textos(['documento de teste'])
if result:
    print('  Success: %d vectors, model=%s, dim=%d' % (len(result.vetores), result.modelo, result.dim))
else:
    print('  Returned None - embedding failed!')