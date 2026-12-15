#!/usr/bin/env bash
# Rotina diária: API nativa, Ollama no host e infraestrutura no Compose.
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

die() { printf '[IIC] %s\n' "$*" >&2; exit 1; }
log() { printf '[IIC] %s\n' "$*"; }

if [[ "${1:-}" == "--help" ]]; then
  printf 'Uso: bash scripts/start-local.sh\nGuia: docs/USO_DIARIO.md\n'
  exit 0
fi
[[ $# -eq 0 ]] || die 'Argumento desconhecido. Use --help.'
[[ -f .env ]] || die 'Falta .env. Complete docs/GETTING_STARTED.md.'
[[ -x .venv/bin/python && -x .venv/bin/uvicorn ]] \
  || die 'Falta o ambiente Python. Execute: uv sync --locked --dev'
[[ -f static/dist/index.html && -d static/dist/assets ]] \
  || die 'Falta compilar a UI. Execute na raiz: npm ci && npm run build -w @copilot/iic-ui'
for command in docker curl; do
  command -v "$command" >/dev/null || die "Comando não encontrado: $command"
done

# Lê settings sem executar o .env como código e sem imprimir credenciais.
CONFIG_OUTPUT="$(.venv/bin/python - <<'PY'
import os
import socket
from urllib.parse import urlsplit

from dotenv import dotenv_values
from sqlalchemy.engine import make_url
from app.config import settings

def local(url):
    return urlsplit(url).hostname in {'localhost', '127.0.0.1', '::1'}

with socket.socket() as probe:
    try:
        probe.bind(('127.0.0.1', 8000))
    except OSError:
        raise SystemExit('Porta 8000 indisponível. Pare a API anterior antes de continuar.')

services = []
if local(settings.qdrant_url):
    services.append('qdrant')
if settings.database_url and make_url(settings.database_url).host in {'localhost', '127.0.0.1', '::1'}:
    services.extend(['postgres', 'grafana'])
if settings.redis_url and local(settings.redis_url):
    services.append('redis')
if settings.graph_rag_enabled and local(settings.neo4j_uri):
    services.append('neo4j')

values = {**dotenv_values('.env'), **os.environ}
print(' '.join(services))
print(settings.ollama_host.rstrip('/'))
print(settings.llm_model if settings.llm_provider == 'ollama' else '')
print(settings.embedding_model if settings.embedding_backend == 'ollama' else '')
print(values.get('GRAFANA_HOST_PORT') or '3002')
PY
)" || die 'Configuração inválida; confira o erro acima e docs/GETTING_STARTED.md.'
mapfile -t CONFIG <<< "$CONFIG_OUTPUT"
read -r -a SERVICES <<< "${CONFIG[0]}"
OLLAMA_URL="${CONFIG[1]}"
LLM_MODEL="${CONFIG[2]}"
EMBEDDING_MODEL="${CONFIG[3]}"
GRAFANA_PORT="${CONFIG[4]}"

docker compose config -q
docker info >/dev/null 2>&1 || die 'Docker indisponível. Inicie o Docker e tente novamente.'

API_PID=''
OLLAMA_PID=''
cleanup() {
  local pid
  trap - EXIT INT TERM
  for pid in "$API_PID" "$OLLAMA_PID"; do
    if [[ -n "$pid" ]]; then
      kill "$pid" 2>/dev/null || true
      wait "$pid" 2>/dev/null || true
    fi
  done
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

if [[ ${#SERVICES[@]} -gt 0 ]]; then
  log "Iniciando infraestrutura: ${SERVICES[*]}"
  docker compose --profile observability --profile async --profile graphrag \
    up -d --wait --wait-timeout 120 "${SERVICES[@]}"
fi

if [[ -n "$OLLAMA_URL" ]]; then
  if ! curl --silent --fail --max-time 3 "$OLLAMA_URL/api/tags" >/dev/null; then
    case "$OLLAMA_URL" in
      http://127.0.0.1:11434|http://localhost:11434)
        command -v ollama >/dev/null || die 'Ollama não encontrado. Complete a instalação inicial.'
        log 'Iniciando Ollama neste terminal...'
        OLLAMA_HOST="$OLLAMA_URL" ollama serve &
        OLLAMA_PID=$!
        ;;
      *) die 'Ollama configurado está inacessível. Inicie o serviço no endereço do .env.' ;;
    esac
  fi
  OLLAMA_READY=false
  for ((attempt = 0; attempt < 30; attempt++)); do
    if curl --silent --fail --max-time 2 "$OLLAMA_URL/api/tags" >/dev/null; then
      OLLAMA_READY=true
      break
    fi
    [[ -z "$OLLAMA_PID" ]] || kill -0 "$OLLAMA_PID" 2>/dev/null \
      || die 'Ollama encerrou durante a inicialização.'
    sleep 1
  done
  [[ "$OLLAMA_READY" == true ]] || die 'Ollama não ficou disponível no prazo esperado.'
  .venv/bin/python - "$OLLAMA_URL" "$LLM_MODEL" "$EMBEDDING_MODEL" <<'PY'
import json
import sys
from urllib.request import urlopen

with urlopen(sys.argv[1] + '/api/tags', timeout=5) as response:
    models = {item['name'] for item in json.load(response)['models']}
for model in filter(None, sys.argv[2:]):
    normalized = model if ':' in model else model + ':latest'
    if normalized not in models:
        raise SystemExit(f'Modelo ausente: {model}. Execute ollama pull com esse nome no servidor configurado.')
PY
fi

log 'Iniciando API nativa; logs abaixo. Ctrl+C encerra esta sessão.'
.venv/bin/uvicorn iic_copilot.main:app --host 127.0.0.1 --port 8000 &
API_PID=$!
for ((attempt = 0; attempt < 60; attempt++)); do
  kill -0 "$API_PID" 2>/dev/null || die 'A API encerrou. Confira o erro nos logs acima.'
  if curl --silent --fail --max-time 5 http://127.0.0.1:8000/ready >/dev/null; then
    log 'Ambiente disponível: http://127.0.0.1:8000'
    if [[ " ${SERVICES[*]} " == *' grafana '* ]]; then
      log "Grafana: http://127.0.0.1:$GRAFANA_PORT"
    fi
    log 'Entre com seu usuário da UI. Mantenha este terminal aberto.'
    log 'Ctrl+C encerra a API e o Ollama iniciado pelo script; containers permanecem ativos.'
    wait "$API_PID"
    exit $?
  fi
  sleep 1
done
die 'A API não ficou pronta. Confira os logs e /ready; valide banco, migrações e demais serviços.'
