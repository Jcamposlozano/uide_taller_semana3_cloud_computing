#!/usr/bin/env bash
# Construye una vez por versión. El ASG solo descarga y carga la imagen asignada.
set -euo pipefail
cd "$(dirname "$0")/../.."
# El primer argumento es un directorio temporal y el segundo la etiqueta común.
dest=${1:?Directorio absoluto para los ZIP}
tag=${2:?Identificador de versión}
[[ "$dest" == /* && "$tag" =~ ^[a-z0-9-]+$ ]] || exit 2
mkdir -p "$dest"
for role in Train Predict; do
  if [[ "$role" == Train ]]; then
    service=entrenamiento
    dir=02-backend-entrenamiento
  else
    service=prediccion
    dir=03-backend-prediccion
  fi
  # El subshell limita el directorio de trabajo y las variables a este componente.
  (
    cd "$dir"
    export IRIS_TAG="$tag"
    # Validar solo la configuración de EC2, sin el montaje local del archivo override.
    docker compose -f docker-compose.yml config -q
    image="iris-$service:$tag"
    # El destino es una t3.small x86_64, aunque el instructor compile en Apple Silicon.
    docker buildx build --platform linux/amd64 --provenance=false --load -t "$image" .
    # docker save conserva la etiqueta que buscará Compose. Se comprime una sola vez
    # con gzip y se añade al ZIP junto al archivo de servicio sin volver a comprimir.
    docker image save "$image" | gzip -1 > "$dest/image.tar.gz"
    zip -0jq "$dest/$role.zip" docker-compose.yml "$dest/image.tar.gz"
  )
done
