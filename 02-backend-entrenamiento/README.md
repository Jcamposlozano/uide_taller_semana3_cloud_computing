# 02 · Backend de entrenamiento

Recibe una orden, ajusta los clasificadores en secuencia y publica una versión completa. Funciona sin Angular ni el proceso de predicción.

## Ejecución con Docker Compose

Desde esta carpeta con Docker Desktop o Docker Engine y Compose v2 o posterior, ejecuta lo siguiente. En Linux y macOS el UID del usuario evita problemas de permisos en el volumen local.

```bash
mkdir -p ../soporte/artifacts
export IRIS_UID=$(id -u) IRIS_GID=$(id -g)
docker compose up --build -d --wait
docker compose ps
docker compose logs --tail 30
```

El puerto 8411 del equipo apunta al 8000 del contenedor. Hay un único worker y un único entrenamiento simultáneo. El volumen /data permite escritura. Prueba con `curl -X POST http://127.0.0.1:8411/train`.

- Dockerfile instala las dependencias y define la comprobación de salud de /health. La aplicación corre sin privilegios de administrador.
- docker-compose.yml configura el servicio. docker-compose.override.yml añade automáticamente la carpeta local compartida. IRIS_DIR permite seleccionar otra ruta absoluta en el equipo.
- En EC2 se utiliza solo docker-compose.yml con IRIS_BUCKET y AWS_DEFAULT_REGION. El rol de instancia proporciona las credenciales. El ALB conecta al puerto 8000.
- Para detener el servicio ejecuta `docker compose down`. Los modelos permanecen en la carpeta compartida. No ejecutes la alternativa Python en el mismo puerto mientras el contenedor siga activo.

## Alternativa con Python y contrato HTTP

Con Python 3.11 en macOS o Linux, abre una terminal y ejecuta `bash iniciar.sh`. La primera vez se crea .venv y se instalan las dependencias. En otra terminal usa [Swagger](http://127.0.0.1:8411/docs) o los siguientes comandos.

```bash
curl http://127.0.0.1:8411/health
curl -X POST http://127.0.0.1:8411/train
```

GET /health identifica el proceso. POST /train no necesita parámetros. El código 201 devuelve run, winner y rows. Un segundo POST durante un ajuste obtiene 409. El bloqueo de app.py funciona dentro del proceso. Mantén un solo worker. La ejecución es síncrona y no hay cola de trabajos.

## Flujo del código

- pipeline.py adapta PipeLine (1).ipynb a un módulo ejecutable. Conserva los 11 algoritmos y StandardScaler. División estratificada con semilla 42, 64 muestras para entrenar, 16 para validar y 20 para prueba. Cada candidato se ajusta una sola vez de forma secuencial. El ganador por F1, luego ROC AUC y finalmente nombre, se clona y reentrena con 80 muestras. Solo ese modelo pasa por prueba. Los 11 originales permanecen disponibles.
- En ../soporte/artifacts/ o en el bucket privado, runs/ID contiene 12 pipelines joblib y metrics.csv. storage.py realiza las escrituras. El manifiesto published/ID.json se escribe al final para evitar que se seleccionen resultados incompletos. Un fallo puede dejar archivos sin publicar. Nunca cargues objetos joblib de autores desconocidos.
- El CSV incluye ID, modelo, etapa, milisegundos de ajuste, tamaños, exactitud de entrenamiento, exactitud de evaluación, precisión, sensibilidad, F1, ROC AUC y precisión promedio. Las dos últimas usan probabilidades o función de decisión. La clase positiva es virginica. Los datos de prueba son pocos y se reutilizan al repetir el taller.

## Configuración y pruebas

Para cambiar el destino local usa `IRIS_DIR=/ruta/absoluta bash iniciar.sh`. Si se define IRIS_BUCKET, S3 tiene prioridad y requiere AWS_DEFAULT_REGION y autorización s3:PutObject para runs/* y published/*. La instancia usa su rol IAM. No guardes claves en el código. Para entrenar sin HTTP ejecuta `.venv/bin/python pipeline.py` con el servicio detenido.

```bash
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m unittest -v
```

Si usas uv, instala con `uv pip install -r requirements-dev.txt`. test_app.py simula S3 y verifica el bloqueo, el CSV y los modelos. Si falla la publicación, comprueba permisos y espacio libre. Una versión sin manifiesto no aparece en el catálogo.
