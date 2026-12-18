from threading import Lock
from fastapi import FastAPI, HTTPException
from pipeline import train

app = FastAPI(title="Iris · Entrenamiento")
busy = Lock()


@app.get("/health")
def health():
    return {"role": "trainer"}


@app.post("/train", status_code=201)
def start():
    """El bloqueo protege un único proceso de entrenamiento."""
    if not busy.acquire(blocking=False):
        raise HTTPException(409, "Ya hay un entrenamiento en curso.")
    try:
        return train()
    finally:
        busy.release()
