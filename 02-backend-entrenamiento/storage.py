"""Publicación de modelos y reportes. Solo escritura."""
import os
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

import boto3

BUCKET = os.getenv("IRIS_BUCKET")
ROOT = Path(os.getenv("IRIS_DIR", Path(__file__).resolve().parents[1] / "soporte/artifacts"))


@lru_cache
def s3():
    return boto3.client("s3")


def put(key, data):
    if BUCKET:
        s3().put_object(Bucket=BUCKET, Key=key, Body=data)
    else:
        path = ROOT / key
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix("." + uuid4().hex)
        tmp.write_bytes(data)
        tmp.replace(path)


