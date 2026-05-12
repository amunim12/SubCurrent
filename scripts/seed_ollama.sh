#!/bin/bash
# Pull the llama3.2:3b model into Ollama
set -e

OLLAMA_CONTAINER=$(docker ps -q -f name=ollama)
if [ -z "$OLLAMA_CONTAINER" ]; then
    echo "ERROR: Ollama container not running. Run 'make start' first."
    exit 1
fi

echo "Pulling llama3.2:3b model (this may take a few minutes)..."
docker exec "$OLLAMA_CONTAINER" ollama pull llama3.2:3b
echo "Model ready."
