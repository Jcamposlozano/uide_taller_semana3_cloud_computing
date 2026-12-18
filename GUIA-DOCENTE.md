# Iris Lab · Del botón al modelo

**Guía de lectura del código para la semana 3** · Cloud Computing para IA y Ciencia de Datos

Pregunta para abrir la demostración **¿Por qué podemos seguir clasificando flores si detenemos el entrenamiento?**

Para responderla, sigue un identificador de ejecución desde la interfaz hasta el CSV y una predicción. El alumno debe poder explicar qué proceso atendió cada petición y qué datos persisten al recrear los contenedores.

## 1. Mapa para preparar la clase de tres horas

Las referencias de sección corresponden al PDF de despliegue. Los tiempos son orientativos e incluyen la espera del aprovisionamiento. Prepara los permisos y las cuatro subredes antes de la sesión. Si el aula carece de acceso a AWS, la demostración local permite comprobar procesos y persistencia. No demuestra balanceo entre instancias.

| Minutos | Sección de la guía | Código que conviene abrir | Evidencia para el estudiante |
|---|---|---|---|
| 00–15 | 1–3. Arquitectura | [Cliente Angular](01-frontend/src/app/app.ts), [proxy local](01-frontend/proxy.conf.json) | Identificar qué servicio recibe cada ruta. |
| 15–35 | 4–5. Arranque | [Lanzador](iniciar.sh), [Dockerfile de entrenamiento](02-backend-entrenamiento/Dockerfile), [Compose de predicción](03-backend-prediccion/docker-compose.yml) | Dos servicios saludables. Distinguir el puerto del equipo del puerto interno. |
| 35–55 | 5.3. Prueba local | [Entrenamiento](02-backend-entrenamiento/app.py), [pipeline](02-backend-entrenamiento/pipeline.py), [predicción](03-backend-prediccion/app.py) | Encontrar el mismo run en la respuesta, el CSV y la predicción. |
| 55–75 | 6–7. Red y plantilla | [Generador](soporte/aws/template.py), [CloudFront](soporte/aws/cloudfront.py), [pruebas](soporte/aws/test_arquitectura.py) | Señalar quién puede escribir modelos y quién solo puede leerlos. |
| 75–105 | 8. Creación | [Despliegue](soporte/aws/deploy.sh), [empaquetado](soporte/aws/empaquetar.sh) | Distinguir una etiqueta de imagen de una versión de modelo. |
| 105–125 | 9. Verificación | [Instrucciones AWS](soporte/aws/README.md) | Un destino de entrenamiento y dos de predicción saludables. Comprobar /runs en CloudFront. |
| 125–150 | 10. Concurrencia | [Medición local](03-backend-prediccion/carga.py), [API de lectura](03-backend-prediccion/app.py) | Separar solicitudes por proceso. Para la prueba AWS usar la URL de la distribución según el PDF. |
| 150–160 | 11. Interfaz | [Publicación de Angular](soporte/aws/publicar-frontend.sh) | Explicar por qué index.html se sube al final. |
| 160–180 | 12–14. Cierre | [Diagnóstico y retirada](soporte/aws/README.md) | Guardar evidencias. Comprobar la eliminación de la pila y revisar los dos buckets retenidos. |

## 2. Sustituciones para la edición anterior del PDF

- **Secciones 4 y 5.** El inicio normal usa Docker con Compose y Node con npm. Python 3.11 está dentro de cada imagen. Los scripts iniciar.sh de cada backend siguen permitiendo depuración nativa y requieren Python 3.11. No ejecutes ambos modos en los mismos puertos.
- **Sección 8.** Cada paquete de EC2 lleva image.tar.gz y docker-compose.yml. La imagen Linux AMD64 se construye en el equipo del docente. La EC2 ejecuta docker load y luego Compose. Los modelos se publican por separado cuando se solicita el entrenamiento.
- **Sección 9.** Para depurar en EC2, consulta el servicio docker y, desde /opt/iris, usa sudo docker compose ps y sudo docker compose logs --tail 80. La unidad iris.service de la primera versión ya no forma parte del arranque.
- **Sección 10.** El campo worker combina el hostname del contenedor y el PID. No es el ID de una instancia EC2. Contrasta los hostnames con los destinos del ALB antes de atribuir el reparto a varias máquinas.

## 3. Demostración reproducible en local

Desde la raíz ejecuta en la primera terminal. El lanzador permanece activo y Ctrl+C cierra los proyectos de Compose.

```bash
bash iniciar.sh
```

Abre [Angular](http://127.0.0.1:8410), [Swagger de entrenamiento](http://127.0.0.1:8411/docs) y [Swagger de predicción](http://127.0.0.1:8412/docs). En una segunda terminal, desde la misma carpeta, usa el siguiente ejemplo en Bash. Requiere Python 3 en el equipo para leer JSON.

```bash
set -o pipefail
BASE=http://127.0.0.1:8410
curl -fsS http://127.0.0.1:8411/health
curl -fsS http://127.0.0.1:8412/health
curl -fsS "$BASE/runs"

RUN=$(curl -fsS -X POST "$BASE/train" | python3 -c 'import json,sys; print(json.load(sys.stdin)["run"])')
echo "$RUN"
curl -fsS "$BASE/runs/$RUN/metrics.csv" -o "iris-$RUN.csv"
head -n 2 "iris-$RUN.csv"
tail -n 1 "iris-$RUN.csv"

curl -fsS "$BASE/predict" -H 'Content-Type: application/json' \
  -d "{\"run\":\"$RUN\",\"model\":\"KNN\",\"sepal_length\":5.9,\"sepal_width\":3,\"petal_length\":4.2,\"petal_width\":1.5}"
```

Para repetir las llamadas de aplicación en AWS, asigna a BASE la URL HTTPS de CloudFront sin barra final. Los dos /health anteriores son comprobaciones locales. En AWS el ALB comprueba internamente la salud de cada grupo.

**Qué comprobar.** El CSV contiene una cabecera y doce filas. La respuesta de KNN debe mencionar el mismo run, el modelo y el worker. Si se omite model, se usa el ganador reentrenado de esa versión. Si el alumno pulsa Entrenar modelos en la interfaz y además ejecuta el bloque anterior, crea dos versiones distintas.

## 4. Lectura guiada de los tres componentes

### Frontend

En [app.html](01-frontend/src/app/app.html) localiza el botón de entrenamiento y el formulario. En [app.ts](01-frontend/src/app/app.ts) sigue train(), show() y predict(). El navegador envía medidas y nombres de versión por HTTP. Nunca descarga el archivo joblib. El historial conserva las últimas 20 consultas en la sesión del navegador.

### Entrenamiento

1. [start()](02-backend-entrenamiento/app.py) intenta adquirir un bloqueo. Si ya está ocupado devuelve 409. Dos procesos tendrían dos bloqueos independientes.
2. [train()](02-backend-entrenamiento/pipeline.py) excluye setosa y separa 64 flores de ajuste, 16 de validación y 20 de prueba. fit() guarda juntos el escalador y el clasificador.
3. evaluate() calcula las métricas. Elige entre los 11 candidatos por F1 de validación, luego ROC AUC y finalmente nombre. El ganador se vuelve a ajustar con 80 flores. Solo su copia final usa la prueba.
4. [put()](02-backend-entrenamiento/storage.py) guarda los doce pipelines, luego metrics.csv y por último published/ID.json. Si falla antes del último paso, la versión no aparece en el catálogo.

| Columnas del CSV | Interpretación |
|---|---|
| run, model, stage | Identifican ejecución, candidato y etapa. Compara entre sí solo filas de validation. |
| n_train, n_eval, fit_ms | Cantidades de ajuste y evaluación. El tiempo en ms excluye evaluación y transferencia a S3. |
| train_score, accuracy | Exactitud en ajuste y en el conjunto reservado de la fila, respectivamente. |
| precision, recall, f1 | Proporción de aciertos entre las predicciones positivas, fracción de positivos detectados y media armónica. La clase positiva es virginica. |
| roc_auc, average_precision | Evalúan cómo se ordenan las muestras según su puntuación. Ridge usa su función de decisión. |

### Predicción

En [catalog() y manifest()](03-backend-prediccion/storage.py) observa qué archivos hacen visible una versión. En [load() y predict()](03-backend-prediccion/app.py) identifica cómo se valida el nombre, cómo se carga el modelo y por qué no se ajusta de nuevo el escalador. La caché pertenece a cada proceso. Una segunda solicitud puede llegar a un proceso que aún no tiene el modelo.

Para comprobar la pregunta inicial, una vez publicada una versión, detén solo el entrenador con el siguiente comando. Repite el POST de predicción anterior y reactiva el servicio.

```bash
(cd 02-backend-entrenamiento && docker compose stop entrenamiento)
# Repite aquí el POST /predict con el mismo RUN.
(cd 02-backend-entrenamiento && docker compose start entrenamiento)
```

La inferencia puede continuar porque consulta el almacenamiento compartido o su caché. La creación de nuevas versiones depende del entrenador.

## 5. Verificación y diagnóstico rápido

| Observación | Qué comprobar |
|---|---|
| /health responde, pero /runs devuelve [] | Un proceso activo puede tener el catálogo vacío. Comprueba el manifiesto y que ambos servicios compartan el directorio o bucket. |
| /train devuelve 409 | Hay un ajuste en curso. Actualiza el catálogo antes de volver a intentar. |
| /predict devuelve 422 | Comprueba las cuatro medidas positivas en centímetros y el formato de run. |
| /predict devuelve 404 | Consulta el manifiesto de la versión y copia el nombre exacto del modelo. |
| CloudFront devuelve 504 al entrenar | Consulta /runs antes de reintentar. La espera del origen puede agotarse antes de la del cliente. |
| Las 100 solicitudes llegan a pocos procesos | El reparto no tiene que ser uniforme. No deduzcas escalamiento solo del número de PID. |

Para comprobar las doce opciones de modelo ejecuta `python3 soporte/integracion.py`. Esta prueba crea otra ejecución. Para medir 100 predicciones con ocho hilos de cliente usa `python3 03-backend-prediccion/carga.py`. Esta segunda prueba apunta directamente al puerto local 8412 y se interrumpe ante errores de conexión. El p95 es la latencia de la posición 95 al ordenar las 100 observaciones.

**Cierre de la explicación.** Pide que cada estudiante señale qué se modifica al cambiar WORKERS, al aumentar las instancias del grupo Predict y al volver a entrenar. Las respuestas esperadas son procesos por contenedor, capacidad del grupo de EC2 y versión de los archivos de modelo, respectivamente.
