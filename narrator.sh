#!/usr/bin/env bash
set -euo pipefail

PORT="${PORT:-8675}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --port) PORT="$2"; shift 2 ;;
    -h|--help)
      echo "Usage: $0 [--port PORT]"
      echo "  --port PORT  Host port to bind (default: 9000)"
      exit 0 ;;
    *) echo "Unknown option: $1"; exit 1 ;;
  esac
done

docker rm -f narrator 2>/dev/null || true

docker build -t narrator . 2>&1

docker run -d --name narrator --gpus all -p "${PORT}":8000 narrator

for i in $(seq 1 30); do
  if curl -sf http://localhost:"$PORT"/health >/dev/null 2>&1; then
    echo "Narrator running at http://localhost:$PORT"
    exit 0
  fi
  sleep 0.3
done

echo "ERROR: Narrator failed to start. See logs with: docker logs narrator"
exit 1
