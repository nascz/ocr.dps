#!/usr/bin/env python
import sys
sys.stdout = open(sys.stdout.fileno(), 'w', encoding='utf-8')

with open('codigo/embeddings.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Replace the problematic line - use plain text without emoji
old = 'print("Nenhum embedding disponível (Ollama offline + Groq sem API key)")'
new = 'print("Nenhum embedding disponível (Ollama offline + Groq sem API key)")'

if old in content:
    content = content.replace(old, new)
    with open('codigo/embeddings.py', 'w', encoding='utf-8') as f:
        f.write(content)
    print('Fixed line 36')
else:
    print('Line not found, showing surrounding content:')
    # Show what's around line 36
    lines = content.split('\n')
    for i in range(34, 40):
        print(f"{i+1}: {lines[i]}")