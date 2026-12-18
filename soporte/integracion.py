"""Verifica el flujo real a través del proxy de Angular. Crea una versión local."""
import csv
import json
from urllib.request import Request, urlopen


def call(path, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    req = Request("http://127.0.0.1:8410" + path, data=data, headers={"Content-Type":"application/json"})
    with urlopen(req, timeout=110) as response:
        return response.read().decode()


assert "<app-root" in call("/")
run = json.loads(call("/train", {}))["run"]
assert run in json.loads(call("/runs"))
summary = json.loads(call("/runs/"+run))
rows = list(csv.DictReader(call(f"/runs/{run}/metrics.csv").splitlines()))
assert len(rows) == len(summary["rows"]) == 12
for row in rows:
    data = dict(run=run, model=row["model"], sepal_length=5.9, sepal_width=3, petal_length=4.2, petal_width=1.5)
    result = json.loads(call("/predict", data))
    assert result["run"] == run and result["model"] == row["model"]
    print(row["model"], result["class_name"], result["worker"])
