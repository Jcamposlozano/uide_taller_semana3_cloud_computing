#!/usr/bin/env bash
# Alternativa nativa para depurar con Python 3.11. No ejecutar si Compose ya ocupa el puerto.
set -eu
cd "$(dirname "$0")"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
# Crear el entorno aislado solo cuando falta Uvicorn. Tras modificar requirements.txt,
# actualizar las dependencias explícitamente dentro de .venv.
if [ ! -x .venv/bin/uvicorn ]; then
  python3.11 -m venv .venv
  .venv/bin/python -m pip install -r requirements.txt
fi
# exec deja a Uvicorn en primer plano para que reciba las señales del terminal.
exec .venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 8412 --workers "${WORKERS:-2}"
