"""API de solo lectura para consultar ejecuciones y clasificar una flor con un modelo publicado."""

import io
import os
import socket
from functools import lru_cache


import joblib
import sklearn  # Cargar las bibliotecas antes de atender la primera petición.
from fastapi import FastAPI, HTTPException, Response

from pydantic import BaseModel, ConfigDict, PositiveFloat, Field
import storage
from botocore.exceptions import ClientError

app = FastAPI(title="Iris · Predicción")
# El hostname distingue contenedores y el PID distingue procesos dentro de uno de ellos.
# Ambos pueden cambiar al recrear el contenedor. No representan un ID permanente de EC2.
worker = f"{socket.gethostname()}:{os.getpid()}"


class IrisInput(BaseModel):
    """Medidas positivas y finitas del sépalo y el pétalo en centímetros.

    run identifica la ejecución y model es el nombre exacto de una fila del reporte.
    Se rechazan campos desconocidos y versiones con formato inválido mediante HTTP 422.
    """
    model_config = ConfigDict(allow_inf_nan=False, extra="forbid")
    sepal_length: PositiveFloat
    sepal_width: PositiveFloat
    petal_length: PositiveFloat
    petal_width: PositiveFloat
    run: str | None = Field(None, pattern=r"^[0-9]{8}T[0-9]{6}Z-[a-f0-9]{10}$")
    model: str | None = None


# /healt conserva la URL del servicio Iris original. El laboratorio comprueba /health.
@app.get("/health")
@app.get("/healt", include_in_schema=False)
def health():
    """Identifica el proceso activo. Esta comprobación no carga modelos ni verifica S3."""
    return {"role": "inference", "worker": worker}


@app.get("/runs")
def runs():
    """Lista las ejecuciones con manifiesto publicado. Angular usa la primera como selección inicial."""
    return storage.catalog()


@app.get("/runs/{run}")
def details(run: str):
    """Devuelve ganador y métricas de run. Una versión fuera del catálogo produce HTTP 404."""
    if run not in runs():
        raise HTTPException(404, "Ejecución desconocida")
    return storage.manifest(run)


@app.get("/runs/{run}/metrics.csv")
def report(run: str):
    """Descarga el CSV original de run con un nombre que conserva el identificador de ejecución."""
    details(run)
    return Response(storage.get(f"runs/{run}/metrics.csv"), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="iris-{run}.csv"'})


@lru_cache(maxsize=24)
def load(run, name):
    """Carga un pipeline autorizado por el manifiesto de run y lo conserva por (run, name).

    Cada proceso tiene su propia caché de hasta 24 pipelines. El primer acceso puede
    incluir descarga y deserialización. Un nombre ajeno al manifiesto produce HTTP 404.
    """
    if name not in [row["model"] for row in storage.manifest(run)["rows"]]:
        raise HTTPException(404, "Modelo desconocido")
    # joblib puede ejecutar código al deserializar. Solo el entrenador de confianza
    # debe poder publicar modelos y manifiestos en el almacenamiento compartido.
    return joblib.load(io.BytesIO(storage.get(f"runs/{run}/{name}.joblib")))


@app.post("/predict")
def predict(data: IrisInput):
    """Clasifica una flor y devuelve la especie, el modelo, la versión y el worker.

    Si falta run, usa la primera versión del catálogo. Si falta model, usa la copia
    final del ganador de esa versión. Un catálogo vacío sin run devuelve HTTP 409.
    La respuesta incluye probabilidades solo cuando el clasificador las admite.
    """
    run = data.run or next(iter(runs()), None)
    if not run:
        raise HTTPException(409, "Primero entrena los modelos")
    try:
        name = data.model or "Final - " + storage.manifest(run)["winner"]
        pipe = load(run, name)
    except FileNotFoundError:
        raise HTTPException(404, "Ejecución desconocida")
    except ClientError as exc:
        if exc.response["Error"]["Code"] in ("NoSuchKey", "404"):
            raise HTTPException(404, "Ejecución desconocida")
        raise HTTPException(503, "Almacenamiento no disponible")
    # Reproducir el orden de load_iris. La lista exterior representa un lote de una flor.
    # El pipeline ya contiene el escalador aprendido durante el entrenamiento.
    x = [[data.sepal_length, data.sepal_width, data.petal_length, data.petal_width]]
    pred = int(pipe.predict(x)[0])
    # Este orden coincide con la recodificación binaria de pipeline.py.
    classes = ["versicolor", "virginica"]
    result = dict(prediction=pred, class_name=classes[pred], model=name, run=run, worker=worker)
    if hasattr(pipe, "predict_proba"):
        result["probability"] = dict(zip(classes, map(float, pipe.predict_proba(x)[0])))
    return result


