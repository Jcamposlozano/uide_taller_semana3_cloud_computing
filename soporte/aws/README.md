# Angular en S3 y CloudFront · APIs detrás del ALB

La URL HTTPS de CloudFront es la entrada del laboratorio. El navegador usa rutas relativas. CloudFront elige el origen de cada petición y conserva la ruta. El navegador nunca tiene que conocer la dirección del balanceador.

```text
Navegador ── HTTPS ── CloudFront
                       ├── / y archivos estáticos ── OAC ── S3 privado de Angular
                       └── API sin caché ── origen VPC ── ALB interno
                                                           ├── /train ── EC2 entrenamiento
                                                           └── /predict y /runs… ── EC2 predicción
                                                   
EC2 entrenamiento ── escribe ──▶ S3 privado de modelos y CSV ◀── lee ── EC2 predicción
```

| Petición | Destino | Comportamiento |
|---|---|---|
| GET /, JS, CSS, imágenes | S3 web | index.html como raíz, caché de recursos, acceso firmado con OAC |
| POST /train | ALB → TrainTarget | Un proceso por instancia, una instancia |
| POST /predict | ALB → PredictTarget | Dos workers por instancia, entre dos y cuatro instancias |
| GET /runs y /runs/* | ALB → PredictTarget | Catálogo, detalle y descarga del CSV |

CloudFront conserva los cuerpos JSON y desactiva la caché de las APIs. Los grupos del ALB comprueban /health directamente en el puerto 8000. Las rutas desconocidas del ALB responden 404. La función de CloudFront comprueba la IPv4 del visitante en cada ruta, incluso al servir contenido en caché. El acceso está limitado a una IP /32, compartida por todos los usuarios de esa salida. No hay autenticación individual. El origen VPC usa HTTP privado en el puerto 80. El tiempo de espera de lectura del origen es 60 segundos. Si un entrenamiento tarda más, revisa el catálogo antes de repetirlo.

## Preparación

- Ejecuta los comandos desde la raíz del taller. Necesitas AWS CLI v2, Python 3, Node 22.23, npm, Docker con Buildx y Compose, gzip, zip y curl. Docker debe estar activo y poder construir para linux/amd64. En Apple Silicon usa Docker Desktop con emulación x86 habilitada. Usa un perfil con permisos de CloudFormation, IAM y creación de roles de servicio, S3, CloudFront y orígenes VPC, SSM, EC2, Auto Scaling y ELB.
- Usa una región con soporte de orígenes VPC y una VPC con Internet Gateway adjunto. En dos zonas distintas selecciona dos subredes privadas con IPv4 libres para el ALB y el origen VPC. Para las EC2 usa dos subredes públicas de esas mismas zonas con salida a Internet para instalar Docker, descargar Compose desde GitHub y obtener los paquetes desde S3. Las EC2 aceptan tráfico de aplicación únicamente desde el ALB.
- Reemplaza los identificadores y la IP de ejemplo por los reales. Usa la IPv4 pública de salida del equipo que ejecuta el despliegue y las comprobaciones. El script localiza la lista administrada de prefijos IPv4 de CloudFront para el grupo de seguridad del ALB.

## Creación inicial con costo

```bash
export AWS_PROFILE=perfil-del-laboratorio AWS_REGION=us-east-1
export VPC=vpc-xxxxxxxx
export SUBNETS=subnet-publica-a,subnet-publica-b
export PRIVATE_SUBNETS=subnet-privada-a,subnet-privada-b
export CLASSROOM=203.0.113.10/32
bash soporte/aws/deploy.sh
```

El script crea la pila iris-semana3 en una instalación nueva. No migra una pila existente. Sube Train.zip y Predict.zip al bucket de modelos, crea el bucket web con bloqueo de acceso público, publica los archivos compilados y verifica la portada, la salud de ambos grupos y el catálogo. Los modelos locales quedan en el equipo. Accede a la salida URL, pulsa Entrenar modelos, elige KNN, solicita una predicción y descarga el CSV.

Se provisionan tres EC2 t3.small iniciales y hasta cinco en total. La política de inferencia sigue un objetivo de 60 % de CPU. También pueden facturarse el ALB, IPv4, almacenamiento, CloudFront, invalidaciones y tráfico. La validación local de la plantilla no sustituye un despliegue en la cuenta.

## Docker en EC2 · cambios respecto a la guía PDF de diciembre

**Secciones 4 y 5.** Comprueba `docker info`, `docker compose version` y `docker buildx version`. El lanzador local `bash iniciar.sh` construye los dos contenedores. Python 3.11 ya viene en las imágenes. Los scripts Python nativos siguen disponibles como alternativa.

**Secciones 8.2 y 8.3.** El comando sigue siendo `bash soporte/aws/deploy.sh`. Antes de crear recursos, empaquetar.sh construye las imágenes Linux AMD64 con una etiqueta común por despliegue. Cada ZIP contiene solo docker-compose.yml e image.tar.gz. La subida de imágenes requiere más ancho de banda que la de los antiguos ZIP de código. El bucket de artefactos guarda esos paquetes bajo release/ID. Usa estos comandos para probar solo el empaquetado local.

```bash
dest=$(mktemp -d)
bash soporte/aws/empaquetar.sh "$dest" ensayo
unzip -l "$dest/Train.zip"
unzip -l "$dest/Predict.zip"
```

El arranque de cada EC2 instala Docker y el complemento Compose 2.39.4 con verificación SHA-256. Descarga el ZIP de su función, carga la imagen con docker load y ejecuta Compose desde /opt/iris con --no-build. El archivo .env contiene la etiqueta, región, bucket y puerto. No contiene claves. Cada contenedor accede a S3 mediante el rol de su EC2. Se exige IMDSv2 con límite de dos saltos para el puente de Docker. El servicio Docker arranca al reiniciar la instancia y Compose configura restart: unless-stopped.

**Sección 9.2 y diagnóstico.** En una instancia con acceso administrativo autorizado sustituye las consultas a iris.service por los comandos siguientes. No se necesita exponer el puerto de Docker ni habilitar SSH público.

```bash
sudo systemctl status docker
cd /opt/iris
sudo docker compose ps
sudo docker compose logs --tail 80
curl -fsS http://127.0.0.1:8000/health
sudo tail -80 /var/log/cloud-init-output.log
```

**Sección 10.** El identificador de worker combina hostname del contenedor y PID. Con un contenedor por instancia permite distinguir réplicas durante la prueba. Una recreación cambia el identificador. Usa el grupo de destino del ALB para comprobar las instancias.

[Instalación de Compose](https://docs.docker.com/compose/install/linux/) · [Metadatos de instancia en contenedores](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/configuring-instance-metadata-options.html)

## Actualizar únicamente Angular

Con el perfil y la región de la pila configurados, ejecuta desde la raíz

```bash
bash soporte/aws/publicar-frontend.sh
```

El script consulta SiteBucket, DistributionId y URL en CloudFormation. Compila Angular, sube los archivos antes de index.html, invalida la caché y comprueba el HTML. Conserva archivos antiguos para no romper sesiones abiertas. No modifica el bucket de modelos ni las EC2.

## Diagnóstico y retirada

- Un 403 en todas las rutas puede indicar una IP distinta de CLASSROOM. Si solo falla la portada, comprueba index.html y la política OAC del bucket web. El acceso directo al bucket privado debe estar restringido.
- Si falla la API, revisa las reglas de CloudFront, el origen VPC, los destinos saludables del ALB y los registros de arranque de EC2. Un catálogo vacío antes de entrenar es normal.
- Antes de eliminar la pila anota SiteBucket y ModelBucket. Elimina la pila desde CloudFormation y confirma que terminó. Los dos buckets se conservan. Revisa y respalda sus datos antes de vaciarlos y eliminarlos cuando ya no sean necesarios. Si falla la creación, revisa también el bucket anunciado por el script.

## Validación local

template.py genera la infraestructura base y cloudfront.py define los orígenes, las rutas y la política S3. Para regenerar y probar sin acceder a AWS usa Node, Python y cfn-lint.

```bash
python3 soporte/aws/template.py > soporte/aws/iris.json
cfn-lint -r us-east-1 -t soporte/aws/iris.json
python3 soporte/aws/test_arquitectura.py -v
```

Documentación AWS sobre [acceso privado a S3](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/private-content-restricting-access-to-s3.html), [orígenes VPC](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/private-content-vpc-origins.html) y [políticas de caché](https://docs.aws.amazon.com/AmazonCloudFront/latest/DeveloperGuide/using-managed-cache-policies.html).
