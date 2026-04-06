#!/usr/bin/env bash
set -euo pipefail

echo "=== PDGA Knowledge Base Setup ==="
echo ""

# Check for .env
if [ ! -f .env ]; then
  echo "Creating .env from .env.example..."
  cp .env.example .env
  echo ""
  echo "IMPORTANT: Edit .env and add your OpenAI API key before continuing."
  echo "  nano .env"
  echo ""
  echo "Then re-run this script."
  exit 1
fi

# Check for API key
if grep -q "sk-your-openai-api-key-here" .env; then
  echo "ERROR: You need to set your OpenAI API key in .env"
  echo "  Edit .env and replace 'sk-your-openai-api-key-here' with your actual key."
  exit 1
fi

# Create inputs directory
mkdir -p data/inputs

# Download vector data if not present
if [ ! -f graph/vdb_entities.json ]; then
  echo "Downloading pre-built vector data (1.3GB)..."
  echo "This contains the pre-computed embeddings so you don't need to re-index."
  echo ""

  RELEASE_URL=$(gh release view v1.0.0 --json assets --jq '.assets[] | select(.name == "pdga-vectors.tar.gz") | .url' 2>/dev/null || echo "")

  if [ -z "$RELEASE_URL" ]; then
    echo "Could not find release download URL."
    echo "Download manually from the GitHub Releases page and extract to graph/"
    echo ""
    echo "Or rebuild the index from scratch (costs ~\$5-10 in OpenAI API):"
    echo "  cp data/extracted/**/*.md data/inputs/"
    echo "  docker compose up -d"
    echo "  curl -X POST http://localhost:9621/documents/scan"
    echo ""
    exit 1
  fi

  curl -L "$RELEASE_URL" -o /tmp/pdga-vectors.tar.gz
  echo "Extracting vectors to graph/..."
  tar xzf /tmp/pdga-vectors.tar.gz -C graph/
  rm /tmp/pdga-vectors.tar.gz
  echo "Done."
else
  echo "Vector data already present, skipping download."
fi

echo ""
echo "Starting LightRAG..."
docker compose up -d

echo ""
echo "Waiting for LightRAG to start..."
for i in $(seq 1 30); do
  if curl -s http://localhost:9621/health > /dev/null 2>&1; then
    echo "LightRAG is ready!"
    echo ""
    echo "=== You're all set! ==="
    echo ""
    echo "  Web UI:    http://localhost:9621"
    echo "  API:       http://localhost:9621/query"
    echo ""
    echo "Try a query:"
    echo '  curl -s -X POST http://localhost:9621/query \'
    echo '    -H "Content-Type: application/json" \'
    echo '    -d '\''{"query": "How has PDGA membership changed over the years?", "mode": "mix"}'\'' | python3 -m json.tool'
    echo ""
    exit 0
  fi
  sleep 2
done

echo "LightRAG is taking a while to start. Check logs with: docker compose logs -f"
