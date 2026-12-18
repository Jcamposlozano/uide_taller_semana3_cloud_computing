"""Publicación de modelos y reportes. Solo escritura."""
import os
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

import boto3

# Al arrancar, IRIS_BUCKET selecciona S3. Si está vacío se usa el directorio local.
# Docker define IRIS_DIR=/data dentro del contenedor y Compose monta allí los archivos.
BUCKET = os.getenv("IRIS_BUCKET")
ROOT = Path(os.getenv("IRIS_DIR", Path(__file__).resolve().parents[1] / "soporte/artifacts"))


@lru_cache
def s3():
    """Reutiliza un cliente S3 por proceso. En EC2 boto3 obtiene credenciales del rol de instancia."""
    return boto3.client("s3")


def put(key, data):
    """Escribe data (bytes) en la clave relativa key, generada por el pipeline.

    La función propaga los errores al entrenador para evitar publicar una versión
    incompleta. El rol de entrenamiento necesita permiso de escritura en ambos prefijos.
    """
    if BUCKET:
        s3().put_object(Bucket=BUCKET, Key=key, Body=data)
    else:
        path = ROOT / key
        path.parent.mkdir(parents=True, exist_ok=True)
        # El archivo temporal queda en el mismo directorio. replace publica el archivo
        # completo en un solo paso, sin exponer contenido a medio escribir.
        tmp = path.with_suffix("." + uuid4().hex)
        tmp.write_bytes(data)
        tmp.replace(path)


