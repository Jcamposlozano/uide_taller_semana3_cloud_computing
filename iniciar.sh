#!/usr/bin/env bash
# Arranque local. Cada backend conserva un proyecto de Compose independiente.
set -euo pipefail
cd "$(dirname "$0")"
# Evitar heredar del terminal los parámetros de una instalación en EC2.
unset IRIS_BUCKET IRIS_TAG IRIS_PORT IRIS_BIND
# Ambos contenedores ven la misma carpeta. Al recrearlos se conservan los modelos.
export IRIS_DIR="$PWD/soporte/artifacts" IRIS_UID=$(id -u) IRIS_GID=$(id -g)
mkdir -p "$IRIS_DIR"
# Comprobar por separado el complemento Compose y el motor de Docker.
docker compose version
docker info >/dev/null
backends=(02-backend-entrenamiento 03-backend-prediccion)

# Cerrar ambos proyectos al salir o pulsar Ctrl+C. El directorio compartido sigue en disco.
cleanup() {
  for dir in "${backends[@]}"; do (cd "$dir" && docker compose down) || true; done
}
trap cleanup EXIT
trap 'exit 0' INT TERM

# --wait exige que el HEALTHCHECK pase antes de continuar con el siguiente servicio.
for dir in "${backends[@]}"; do
  (cd "$dir" && docker compose up --build -d --wait)
done
# Angular permanece en primer plano y reenvía las peticiones por proxy.conf.json.
bash 01-frontend/iniciar.sh
