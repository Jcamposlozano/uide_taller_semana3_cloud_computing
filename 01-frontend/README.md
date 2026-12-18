# 01 · Frontend Angular

La interfaz permite solicitar entrenamientos, elegir la versión y el modelo, descargar métricas y consultar predicciones. El historial guarda hasta 20 consultas en memoria y se borra al recargar la página.

## Ejecución independiente

Desde esta carpeta, con Node.js 22.23 y npm, ejecuta `bash iniciar.sh` y abre http://127.0.0.1:8410. El primer arranque instala los paquetes. El frontend puede arrancar solo. Para ver datos inicia el servicio de predicción. Para crear una versión inicia también el de entrenamiento.

| Archivo | Función |
|---|---|
| src/app/app.ts | Estado del formulario, selección de modelo y peticiones HTTP |
| src/app/app.html | Pantalla y controles |
| src/app/app.css y src/styles.css | Estilos específicos y globales |
| public/ | Ilustración e identidad visual |
| proxy.conf.json | Destinos de desarrollo |
| test.mjs | Prueba de separación de rutas |

## Conexión y prueba

Angular envía POST /train al puerto 8411. Envía GET /runs, GET /runs/{id}, GET /runs/{id}/metrics.csv y POST /predict al 8412. Si cambias las direcciones, modifica proxy.conf.json y reinicia Angular. En AWS CloudFront sirve Angular desde un bucket S3 privado y dirige estas cuatro rutas al ALB interno sin almacenar respuestas de la API en caché. El navegador nunca necesita credenciales de S3.

1. Pulsa Entrenar modelos. Espera a que aparezca el identificador UTC.
2. Selecciona KNN y descarga el CSV. Su fila debe indicar validation.
3. Conserva las medidas iniciales y pulsa Predecir especie. Comprueba la especie y el worker. Cambia al modelo final y compara el historial.
4. Si aparece un error de conexión, verifica los dos /health de las APIs. Si el entrenamiento responde 409, espera y pulsa Actualizar.

Para ejecutar las pruebas de rutas y la compilación usa `npm test` después de `npm ci`. La salida de producción queda en dist/iris-frontend/browser. En desarrollo usa `npm start`.


## Publicación en AWS

El origen web utiliza los archivos de dist/iris-frontend/browser. Para actualizar una pila ya creada, ejecuta `bash soporte/aws/publicar-frontend.sh` desde la raíz del taller completo. La [guía de despliegue](../soporte/aws/README.md) explica la creación inicial y las comprobaciones. No hace falta configurar una URL absoluta para las APIs.
