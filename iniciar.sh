#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
unset IRIS_BUCKET IRIS_DIR
pids=()
cleanup() {
  for pid in "${pids[@]}"; do kill "$pid" 2>/dev/null || true; done
}
trap cleanup EXIT
trap 'exit 0' INT TERM
for component in 02-backend-entrenamiento 03-backend-prediccion 01-frontend; do
  bash "$component/iniciar.sh" &
  pids+=("$!")
done
while true; do
  for pid in "${pids[@]}"; do
    if ! kill -0 "$pid" 2>/dev/null; then echo "Un servicio se detuvo. Revisa los mensajes anteriores."; exit 1; fi
  done
  sleep 2
done
