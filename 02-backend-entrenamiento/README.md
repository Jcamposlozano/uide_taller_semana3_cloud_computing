# 02 · Backend de entrenamiento

Recibe una orden, ajusta los clasificadores en secuencia y publica una versión completa. Funciona sin Angular ni el proceso de predicción.

## Ejecutar desde esta carpeta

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
