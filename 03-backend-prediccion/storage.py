"""Catálogo y descarga de artefactos publicados. Solo lectura."""
import json
import os
from functools import lru_cache
from pathlib import Path

import boto3

# Al arrancar, IRIS_BUCKET selecciona S3. Si está vacío se usa el directorio local.
# Docker define IRIS_DIR=/data dentro del contenedor y Compose monta allí los archivos.
BUCKET = os.getenv("IRIS_BUCKET")
ROOT = Path(os.getenv("IRIS_DIR", Path(__file__).resolve().parents[1] / "soporte/artifacts"))


@lru_cache
def s3():
    """Reutiliza un cliente S3 por proceso. En EC2 boto3 obtiene credenciales del rol de instancia."""
    return boto3.client("s3")


def get(key):
    """Lee key como bytes. El llamador decide si debe interpretar JSON, CSV o un modelo."""
    if BUCKET:
        return s3().get_object(Bucket=BUCKET, Key=key)["Body"].read()
    return (ROOT / key).read_bytes()


def catalog():
    """Devuelve identificadores de versiones publicadas, en orden descendente.

    Se enumeran manifiestos, no todos los modelos. Un listado vacío es válido
    antes del primer entrenamiento. La consulta se repite para detectar novedades.
    """
    if BUCKET:
        # La paginación recorre también las versiones que no caben en la primera respuesta.
        pages = s3().get_paginator("list_objects_v2").paginate(Bucket=BUCKET, Prefix="published/")
        keys = [obj["Key"] for page in pages for obj in page.get("Contents", [])]
    else:
        keys = [p.relative_to(ROOT).as_posix() for p in (ROOT / "published").glob("*.json")]
    # Quitar el prefijo published/ (10 caracteres) y el sufijo .json (5 caracteres).
    return sorted([k[10:-5] for k in keys if k.endswith(".json")], reverse=True)


@lru_cache(maxsize=32)
def manifest(run):
    """Lee el resumen JSON de run. Cada worker conserva hasta 32 versiones en memoria.

    La caché presupone que los identificadores no se reutilizan. Para cambiar un
    modelo se publica una nueva versión en lugar de sobrescribir la anterior.
    """
    return json.loads(get(f"published/{run}.json"))
