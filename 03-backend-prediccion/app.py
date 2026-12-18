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
worker = f"{socket.gethostname()}:{os.getpid()}"


class IrisInput(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False, extra="forbid")
    sepal_length: PositiveFloat
    sepal_width: PositiveFloat
    petal_length: PositiveFloat
    petal_width: PositiveFloat
    run: str | None = Field(None, pattern=r"^[0-9]{8}T[0-9]{6}Z-[a-f0-9]{10}$")
    model: str | None = None


@app.get("/health")
@app.get("/healt", include_in_schema=False)
def health():
    return {"role": "inference", "worker": worker}


@app.get("/runs")
def runs():
    return storage.catalog()


@app.get("/runs/{run}")
def details(run: str):
    if run not in runs():
        raise HTTPException(404, "Ejecución desconocida")
    return storage.manifest(run)


@app.get("/runs/{run}/metrics.csv")
def report(run: str):
    details(run)
    return Response(storage.get(f"runs/{run}/metrics.csv"), media_type="text/csv",
                    headers={"Content-Disposition": f'attachment; filename="iris-{run}.csv"'})


@lru_cache(maxsize=24)
def load(run, name):
    if name not in [row["model"] for row in storage.manifest(run)["rows"]]:
        raise HTTPException(404, "Modelo desconocido")
    return joblib.load(io.BytesIO(storage.get(f"runs/{run}/{name}.joblib")))


@app.post("/predict")
def predict(data: IrisInput):
    """Usa el modelo solicitado o el ganador de la última ejecución publicada."""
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
    x = [[data.sepal_length, data.sepal_width, data.petal_length, data.petal_width]]
    pred = int(pipe.predict(x)[0])
    classes = ["versicolor", "virginica"]
    result = dict(prediction=pred, class_name=classes[pred], model=name, run=run, worker=worker)
    if hasattr(pipe, "predict_proba"):
        result["probability"] = dict(zip(classes, map(float, pipe.predict_proba(x)[0])))
    return result


