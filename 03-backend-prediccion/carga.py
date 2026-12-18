"""Carga de práctica limitada al servidor de desarrollo en loopback."""
import json
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from time import perf_counter
from urllib.request import urlopen, Request

url = "http://127.0.0.1:8412"
# Fijar la versión mantiene la comparación aunque alguien entrene otro modelo.
run = json.load(urlopen(url+"/runs"))[0]
payload = json.dumps(dict(run=run, sepal_length=5.9, sepal_width=3.,
                          petal_length=4.2, petal_width=1.5)).encode()


def request(_):
    """Envía una muestra fija y devuelve el worker y los milisegundos de ida y vuelta.

    El argumento es solo el índice del envío. Un fallo HTTP o de red se propaga y
    puede detener el lote. La prueba presupone que existe una versión publicada.
    """
    start = perf_counter()
    with urlopen(Request(url+"/predict", data=payload, headers={"Content-Type":"application/json"}), timeout=20) as r:
        result = json.load(r)
    return result["worker"], 1000*(perf_counter()-start)


# Ocho hilos del cliente envían 100 peticiones. Esto es independiente del número
# de procesos del servidor. El tiempo total incluye esperas y concurrencia.
with ThreadPoolExecutor(max_workers=8) as pool:
    start = perf_counter()
    results = list(pool.map(request, range(100)))
    elapsed = perf_counter()-start
print(Counter(w for w, _ in results))
# RPS divide las respuestas por el tiempo del lote. El índice 94 identifica el
# valor número 95 de las 100 latencias ordenadas de menor a mayor.
print(f"{100/elapsed:.1f} solicitudes/s, p95 {sorted(t for _, t in results)[94]:.1f} ms")
