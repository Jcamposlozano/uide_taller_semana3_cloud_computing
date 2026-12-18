# Iris Lab · Semana 3

Tres aplicaciones independientes para estudiar cómo cambia la capacidad de respuesta del servicio de IA mientras se entrena una nueva versión.

| Aplicación y guía | Puerto local | Responsabilidad |
|---|---:|---|
| [01 · Frontend](01-frontend/README.md) | 8410 | Angular, formulario, selección e historial |
| [02 · Backend de entrenamiento](02-backend-entrenamiento/README.md) | 8411 | Ajustar 11 candidatos, reentrenar el ganador y publicar resultados |
| [03 · Backend de predicción](03-backend-prediccion/README.md) | 8412 | Consultar versiones y clasificar solicitudes con varios workers |

## Inicio rápido

En macOS o Linux instala Node 22.23 con npm y Python 3.11. En la raíz del taller ejecuta `bash iniciar.sh`. El primer arranque descarga dependencias. Abre http://127.0.0.1:8410 cuando los tres procesos estén listos. Ctrl+C detiene el conjunto. El lanzador utiliza exclusivamente almacenamiento local.

Para ver los procesos por separado abre tres terminales desde la raíz y ejecuta una línea en cada una en lugar del lanzador.

```bash
bash 01-frontend/iniciar.sh
bash 02-backend-entrenamiento/iniciar.sh
WORKERS=2 bash 03-backend-prediccion/iniciar.sh
```

Si descargas los ZIP separados, extrae las tres carpetas como hermanas. Con el catálogo vacío pulsa Entrenar modelos antes de predecir. En el ZIP completo se incluye una ejecución de ejemplo.

## Qué se comparte

Los dos backends se comunican por archivos. Cada uno tiene su propio entorno y sus dependencias. El directorio soporte contiene los recursos auxiliares del taller.

```text
Angular ── POST /train ───────────→ Entrenamiento ── escribe ─┐
                                                               ├─ Disco local o S3
Angular ── /runs y POST /predict ─→ Predicción ───── lee ─────┘
```

La carpeta soporte/artifacts/runs/ID contiene los modelos y metrics.csv. Al terminar se publica soporte/artifacts/published/ID.json. La interfaz permite cambiar de versión sin reiniciar las APIs.

## Comprobación para la clase

1. Entrena desde la interfaz. Compara las 11 filas de validación y revisa por separado la prueba final.
2. Elige dos modelos y predice con las mismas medidas. Cambia de versión y descarga el CSV.
3. Con los tres servicios activos ejecuta `python3 soporte/integracion.py`. Crea una nueva ejecución y prueba los doce modelos a través de Angular.
4. Detén solo el entrenador en el modo de tres terminales. Comprueba que las predicciones anteriores siguen funcionando. Compara uno y dos workers con la guía 03.

## Despliegue opcional

La [guía de AWS](soporte/aws/README.md) explica cómo publicar Angular en S3 privado con CloudFront y enviar las llamadas de la API al balanceador interno. Solo hay dos grupos de destino, entrenamiento y predicción. Los modelos y CSV usan otro bucket privado. El despliegue genera costos. El entorno local y las pruebas simuladas no necesitan una cuenta AWS.
