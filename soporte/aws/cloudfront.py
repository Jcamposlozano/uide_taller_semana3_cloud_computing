"""Distribución de un solo dominio para la interfaz y las APIs del taller."""


def build_distribution(resources, add, ref, attr, sub):
    """Añade la interfaz privada y el acceso a las APIs a la plantilla de Iris.

    resources es el mapa de recursos de template.py. add, ref, attr y sub construyen
    las expresiones de CloudFormation. Se devuelven la URL pública, el ID de la
    distribución y los nombres de los dos buckets que deben revisarse al terminar.
    """
    # Angular se entrega como objetos de un bucket privado. OAC firma las solicitudes
    # entre CloudFront y S3. El navegador nunca recibe credenciales del bucket.
    site = add("Site", "S3::Bucket",
               PublicAccessBlockConfiguration=dict(BlockPublicAcls=True, IgnorePublicAcls=True,
                                                   BlockPublicPolicy=True, RestrictPublicBuckets=True),
               OwnershipControls=dict(Rules=[dict(ObjectOwnership="BucketOwnerEnforced")]))
    # Conservar el contenido al desmontar la pila. El instructor decide cuándo borrarlo.
    resources["Site"].update(DeletionPolicy="Retain", UpdateReplacePolicy="Retain")
    oac = add("SiteAccess", "CloudFront::OriginAccessControl",
              OriginAccessControlConfig=dict(Name=sub("${AWS::StackName}-site"),
                                             OriginAccessControlOriginType="s3",
                                             SigningBehavior="always", SigningProtocol="sigv4"))
    # El origen VPC conecta CloudFront con el ALB interno por HTTP en el puerto 80.
    # La conexión HTTPS del navegador termina en CloudFront.
    add("BackendOrigin", "CloudFront::VpcOrigin", VpcOriginEndpointConfig=dict(
        Arn=ref("ALB"), Name=sub("${AWS::StackName}-api"), HTTPPort=80, HTTPSPort=443,
        OriginProtocolPolicy="http-only", OriginSSLProtocols=["TLSv1.2"]))
    resources["BackendOrigin"]["DependsOn"] = ["TrainRoute", "PredictRoute"]

    # CloudFront conoce la IP del navegador. El ALB solo ve el origen de CloudFront.
    add("ClassroomAccess", "CloudFront::Function", AutoPublish=True,
        Name=sub("${AWS::StackName}-classroom"),
        FunctionConfig=dict(Comment="Acceso del laboratorio por IPv4", Runtime="cloudfront-js-2.0"),
        FunctionCode=sub("""function handler(event) {
  if (event.viewer.ip + '/32' !== '${Classroom}') {
    return {statusCode: 403, statusDescription: 'Forbidden'};
  }
  return event.request;
}"""))
    # La misma restricción se aplica a archivos y APIs antes de consultar la caché.
    # Personas que comparten la salida IPv4 del aula también comparten este acceso.
    common = dict(ViewerProtocolPolicy="redirect-to-https",
                  FunctionAssociations=[dict(EventType="viewer-request",
                                             FunctionARN=attr("ClassroomAccess", "FunctionARN"))])
    static = dict(**common, TargetOriginId="web", Compress=True,
                  CachePolicyId="658327ea-f89d-4fab-a63d-7e88639e58f6")
    # CachingDisabled evita reutilizar predicciones y catálogos. AllViewerExceptHost
    # reenvía, entre otras cabeceras, Content-Type y deja que el origen reciba su propio Host.
    api = dict(**common, TargetOriginId="api", CachePolicyId="4135ea2d-6df8-44a3-9df3-4b5a84be39ad",
               OriginRequestPolicyId="b689b0a8-53d0-40ab-baf2-68738e2966ac")
    # /runs cubre la lista y /runs/* cubre el detalle y el CSV. Las llamadas POST
    # necesitan el conjunto completo de métodos en CloudFront. FastAPI valida cada ruta.
    routes = []
    for path in ["/train", "/predict", "/runs", "/runs/*"]:
        methods = ["GET", "HEAD"]
        if path in ("/train", "/predict"):
            methods += ["OPTIONS", "POST", "PUT", "PATCH", "DELETE"]
        routes.append(dict(**api, PathPattern=path, AllowedMethods=methods))

    # Los archivos siguen el comportamiento predeterminado. Las cuatro rutas de API
    # usan el origen VPC, con un único intento y 60 s de espera de lectura.
    distribution = add("Distribution", "CloudFront::Distribution", DistributionConfig=dict(
        Enabled=True, IPV6Enabled=False, DefaultRootObject="index.html",
        Origins=[
            dict(Id="web", DomainName=attr("Site", "RegionalDomainName"),
                 S3OriginConfig=dict(OriginAccessIdentity=""), OriginAccessControlId=oac),
            dict(Id="api", DomainName=attr("ALB", "DNSName"), ConnectionAttempts=1,
                 VpcOriginConfig=dict(VpcOriginId=attr("BackendOrigin", "Id"), OriginReadTimeout=60))
        ], DefaultCacheBehavior=static, CacheBehaviors=routes))
    # Restringir la lectura del origen web al ARN de esta distribución concreta.
    add("SitePolicy", "S3::BucketPolicy", Bucket=site, PolicyDocument=dict(
        Version="2012-10-17", Statement=[dict(
            Effect="Allow", Principal=dict(Service="cloudfront.amazonaws.com"),
            Action="s3:GetObject", Resource=sub("${Site.Arn}/*"),
            Condition={"StringEquals": {"AWS:SourceArn": sub(
                "arn:${AWS::Partition}:cloudfront::${AWS::AccountId}:distribution/${Distribution}")}})]))
    return dict(URL=dict(Value=sub("https://${Distribution.DomainName}")),
                SiteBucket=dict(Value=site), DistributionId=dict(Value=distribution),
                ModelBucket=dict(Value=ref("Bucket")))
