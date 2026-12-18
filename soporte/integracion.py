"""Verifica el flujo real a través del proxy de Angular. Crea una versión local."""
import os
import csv
import json
from urllib.request import Request, urlopen


def call(path, payload=None):
    """Consulta una ruta local y devuelve el texto de la respuesta.

    Sin payload usa GET. Un diccionario se codifica como JSON y activa POST.
    El puerto habitual es 8410. TRAIN_PORT y PREDICT_PORT permiten probar
    los backends directamente, sin el proxy de Angular.
    """
    data = None if payload is None else json.dumps(payload).encode()
    port = os.getenv("TRAIN_PORT" if path == "/train" else "PREDICT_PORT", "8410")
    req = Request(f"http://127.0.0.1:{int(port)}" + path, data=data, headers={"Content-Type":"application/json"})
    with urlopen(req, timeout=110) as response:
        return response.read().decode()


if "PREDICT_PORT" not in os.environ:
    assert "<app-root" in call("/")
else:
    assert json.loads(call("/health"))["role"] == "inference"
# Fijar la misma versión en todas las comprobaciones evita mezclar dos entrenamientos.
run = json.loads(call("/train", {}))["run"]
assert run in json.loads(call("/runs"))
summary = json.loads(call("/runs/"+run))
rows = list(csv.DictReader(call(f"/runs/{run}/metrics.csv").splitlines()))
assert len(rows) == len(summary["rows"]) == 12
# Comprobar que se puede cargar cada candidato y el modelo final, incluso si sus
# predicciones para esta flor coinciden. La prueba no mide la calidad estadística.
for row in rows:
    data = dict(run=run, model=row["model"], sepal_length=5.9, sepal_width=3, petal_length=4.2, petal_width=1.5)
    result = json.loads(call("/predict", data))
    assert result["run"] == run and result["model"] == row["model"]
    print(row["model"], result["class_name"], result["worker"])
