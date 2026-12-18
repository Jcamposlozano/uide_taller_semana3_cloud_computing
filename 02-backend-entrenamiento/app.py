"""API de entrenamiento de Iris. El cliente solicita una ejecución y espera su publicación."""

from threading import Lock
from fastapi import FastAPI, HTTPException
from pipeline import train

app = FastAPI(title="Iris · Entrenamiento")

# El Lock lo comparten los hilos de un solo proceso. Otro worker tendría su propio Lock.
# Por eso el Dockerfile fija un worker y el grupo Train limita el despliegue a una EC2.
busy = Lock()


@app.get("/health")
def health():
    """Indica que el proceso responde. Docker y el ALB consultan esta ruta sin entrenar."""
    return {"role": "trainer"}


@app.post("/train", status_code=201)
def start():
    """Entrena los 11 candidatos y reentrena al ganador sin recibir datos del cliente.

    Devuelve HTTP 201 con el identificador de ejecución (run), el nombre del ganador
    de validación (winner) y las 12 filas de métricas (rows). Si ya se está entrenando,
    responde HTTP 409 de inmediato. No existe una cola de espera.
    """
    if not busy.acquire(blocking=False):
        raise HTTPException(409, "Ya hay un entrenamiento en curso.")
    try:
        return train()
    finally:
        # Liberar también ante un fallo de entrenamiento o escritura permite reintentar.
        busy.release()
