"""Catálogo y descarga de artefactos publicados. Solo lectura."""
import json
import os
from functools import lru_cache
from pathlib import Path

import boto3

BUCKET = os.getenv("IRIS_BUCKET")
ROOT = Path(os.getenv("IRIS_DIR", Path(__file__).resolve().parents[1] / "soporte/artifacts"))


@lru_cache
def s3():
    return boto3.client("s3")


def get(key):
    if BUCKET:
        return s3().get_object(Bucket=BUCKET, Key=key)["Body"].read()
    return (ROOT / key).read_bytes()


def catalog():
    if BUCKET:
        pages = s3().get_paginator("list_objects_v2").paginate(Bucket=BUCKET, Prefix="published/")
        keys = [obj["Key"] for page in pages for obj in page.get("Contents", [])]
    else:
        keys = [p.relative_to(ROOT).as_posix() for p in (ROOT / "published").glob("*.json")]
    return sorted([k[10:-5] for k in keys if k.endswith(".json")], reverse=True)


@lru_cache(maxsize=32)
def manifest(run):
    return json.loads(get(f"published/{run}.json"))
