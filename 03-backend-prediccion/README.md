# 03 · Backend de predicción

Clasifica flores con modelos ya publicados. app.py valida medidas, selecciona versiones y ejecuta la inferencia. storage.py consulta el catálogo y lee archivos. Cada worker conserva hasta 24 modelos y 32 manifiestos en memoria.

## Ejecución con Docker Compose

Desde esta carpeta con Docker Desktop o Docker Engine y Compose v2 o posterior, ejecuta lo siguiente. En Linux y macOS el UID del usuario evita problemas de permisos en el volumen local.

```bash
mkdir -p ../soporte/artifacts
export IRIS_UID=$(id -u) IRIS_GID=$(id -g)
docker compose up --build -d --wait
docker compose ps
docker compose logs --tail 30
```

El puerto 8412 del equipo apunta al 8000 del contenedor. /data es de solo lectura. Prueba con `curl http://127.0.0.1:8412/runs`. Cambia la concurrencia con `WORKERS=4 docker compose up -d --wait` y restaura el valor con `WORKERS=2 docker compose up -d --wait`. El identificador worker contiene el hostname del contenedor y el PID de Uvicorn.

- Dockerfile instala las dependencias y define la comprobación de salud de /health. La aplicación corre sin privilegios de administrador.
- docker-compose.yml configura el servicio. docker-compose.override.yml añade automáticamente la carpeta local compartida. IRIS_DIR permite seleccionar otra ruta absoluta en el equipo.
- En EC2 se utiliza solo docker-compose.yml con IRIS_BUCKET y AWS_DEFAULT_REGION. El rol de instancia proporciona las credenciales. El ALB conecta al puerto 8000.
- Para detener el servicio ejecuta `docker compose down`. Los modelos permanecen en la carpeta compartida. No ejecutes la alternativa Python en el mismo puerto mientras el contenedor siga activo.

## Alternativa con Python y contrato HTTP

Desde esta carpeta, con Python 3.11, ejecuta `WORKERS=2 bash iniciar.sh`. Se instala el entorno .venv en el primer arranque. Abre [Swagger](http://127.0.0.1:8412/docs).

| Método y ruta | Resultado |
|---|---|
| GET /health | Rol y nombre del worker |
| GET /runs | Versiones publicadas, orden descendente de identificador |
| GET /runs/{id} | Ganador y métricas por modelo |
| GET /runs/{id}/metrics.csv | Reporte descargable |
| POST /predict | Clase, especie, modelo, versión, worker y probabilidades si existen |

Desde otra terminal prueba la versión más reciente.

```bash
curl http://127.0.0.1:8412/runs
curl -X POST http://127.0.0.1:8412/predict -H 'Content-Type: application/json' \
  -d '{"sepal_length":5.9,"sepal_width":3,"petal_length":4.2,"petal_width":1.5,"model":"KNN"}'
```

Las medidas son positivas, en cm. El campo opcional run fija una versión. Si omites model se usa el ganador reentrenado. prediction vale 0 para versicolor y 1 para virginica. Ridge no devuelve probabilidades. Una entrada inválida produce 422, un modelo desconocido 404 y un catálogo vacío sin versión solicitada 409.

## Datos y permisos

Por defecto lee ../soporte/artifacts/. Para usar otra carpeta inicia con `IRIS_DIR=/ruta/absoluta bash iniciar.sh`. Usa la misma ruta que el entrenador. Si defines IRIS_BUCKET y AWS_DEFAULT_REGION se usa S3. El rol necesita s3:GetObject sobre runs/* y published/* y s3:ListBucket limitado al prefijo published/. Solo carga archivos joblib de procedencia confiable y mantén las versiones de scikit-learn y NumPy alineadas con entrenamiento.

## Pruebas

Con el entorno creado ejecuta `.venv/bin/python -m pip install -r requirements-dev.txt` o `uv pip install -r requirements-dev.txt` y luego `.venv/bin/python -m unittest -v`. test_app.py usa un modelo de prueba en S3 simulado. No requiere entrenar.

Con al menos una versión publicada ejecuta `.venv/bin/python carga.py`. Se envían 100 predicciones locales con hasta 8 solicitudes simultáneas. Compara WORKERS=1 y WORKERS=2 reiniciando el servicio. Repite después de calentar las cachés. Observa peticiones por segundo, reparto y p95, el tiempo en que se completa el 95 % de las solicitudes. La prueba local no mide el balanceador de AWS.
