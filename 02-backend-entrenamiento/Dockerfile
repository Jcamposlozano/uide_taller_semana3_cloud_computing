# Usar la misma versión de Python y de scikit-learn en ambos servicios permite
# que el lector interprete los pipelines joblib que genera el entrenador.
FROM python:3.11-slim-bookworm

# Evitar archivos .pyc y mostrar los logs de inmediato en docker compose logs.
# Limitar los hilos de cálculo evita multiplicar el consumo de CPU por cada worker.
# IRIS_DIR define la ruta local dentro del contenedor cuando IRIS_BUCKET está vacío.
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 \
    IRIS_DIR=/data

# Las rutas de COPY y la importación de app:app se resuelven desde este directorio.
WORKDIR /app

# Cachear las dependencias independientemente del código de la API.
COPY requirements.txt .
# Instalar durante la construcción evita descargar dependencias al arrancar cada EC2.
RUN pip install --no-cache-dir -r requirements.txt \
    && mkdir -p /data && chown 1000:1000 /data

# Copiar exclusivamente los módulos del servicio. Los datos quedan fuera de la imagen.
COPY app.py storage.py pipeline.py ./

# Ejecutar la API sin privilegios de root. Compose local puede ajustar UID y GID.
USER 1000:1000
# Puerto interno. El puerto visible en el equipo se publica en docker-compose.yml.
EXPOSE 8000

# Docker comprueba que el proceso HTTP responde. El ALB hace su propia consulta
# desde la red de AWS. Ninguna de las dos verifica que exista un modelo publicado.
HEALTHCHECK --interval=10s --timeout=4s --start-period=30s --retries=3 \
    CMD ["python", "-c", "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/health', timeout=3).close()"]

# app:app identifica el objeto FastAPI del módulo app.py. Escuchar en todas las
# interfaces internas permite que Docker reenvíe el tráfico del host.
# Un solo proceso mantiene la exclusión mutua del bloqueo de entrenamiento.
CMD ["python", "-m", "uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1"]
