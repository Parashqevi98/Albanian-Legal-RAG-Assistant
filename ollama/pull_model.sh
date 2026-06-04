#!/usr/bin/env bash
# Pull the LLM model used by the RAG pipeline into Ollama.
# Run this once on the host before starting Docker services.
#
# Usage:
#   bash ollama/pull_model.sh
#   bash ollama/pull_model.sh mistral   # pull a different model

set -euo pipefail

MODEL="${1:-llama3.2:3b}"

echo "Checking Ollama..."
if ! command -v ollama &>/dev/null; then
  echo "ERROR: ollama is not installed. Download from https://ollama.com/download"
  exit 1
fi

if ! ollama list &>/dev/null; then
  echo "ERROR: Ollama daemon is not running. Start it with: ollama serve"
  exit 1
fi

echo "Pulling model: ${MODEL}"
ollama pull "${MODEL}"

echo ""
echo "Model '${MODEL}' is ready."
echo "Verify with: ollama run ${MODEL} 'Hello, who are you?'"
