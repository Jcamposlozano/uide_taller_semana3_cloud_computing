"""Genera la plantilla con CloudFront, S3 y dos grupos de destino y permisos distintos por función."""
import json
from cloudfront import build_distribution

# La red existe antes del taller. Subnets recibe las subredes públicas de las EC2
# y PrivateSubnets las privadas del ALB. ReleaseTag identifica las imágenes de Docker.
resources = {}
params = {k:dict(Type=t) for k,t in dict(Vpc="AWS::EC2::VPC::Id", Subnets="List<AWS::EC2::Subnet::Id>",
    PrivateSubnets="List<AWS::EC2::Subnet::Id>", PrefixList="String",
    Bucket="String", Key="String", ReleaseTag="String", Classroom="String", Image="AWS::SSM::Parameter::Value<AWS::EC2::Image::Id>").items()}
params["Image"]["Default"]="/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
params["Classroom"]["AllowedPattern"]=r"(?:[0-9]{1,3}\.){3}[0-9]{1,3}/32"


def ref(name):
    """Crea una referencia lógica. CloudFormation resuelve el identificador al desplegar."""
    return {"Ref":name}


def attr(name, key="Arn"):
    """Solicita un atributo de un recurso, por ejemplo el DNS del ALB o el ID del grupo."""
    return {"Fn::GetAtt":[name,key]}


def sub(value):
    """Marca una cadena para que CloudFormation sustituya sus variables durante el despliegue."""
    return {"Fn::Sub":value}


def add(name, kind, **props):
    """Registra un recurso en la plantilla y devuelve su referencia lógica.

    name identifica el recurso en la pila. kind omite el prefijo AWS:: y props
    contiene las propiedades que validará CloudFormation. Ejecutar este generador
    solo produce JSON. deploy.sh envía la plantilla a AWS.
    """
    resources[name]=dict(Type="AWS::"+kind, Properties=props)
    return ref(name)


# 1. Front acepta el tráfico de origen de CloudFront. Nodes solo admite conexiones
# al puerto 8000 desde el grupo del ALB. La IP del aula se valida en cloudfront.py.
front=add("Front","EC2::SecurityGroup",GroupDescription="Iris classroom",VpcId=ref("Vpc"),
          SecurityGroupIngress=[dict(IpProtocol="tcp",FromPort=80,ToPort=80,SourcePrefixListId=ref("PrefixList"))])
add("Nodes","EC2::SecurityGroup",GroupDescription="ALB only",VpcId=ref("Vpc"),
    SecurityGroupIngress=[dict(IpProtocol="tcp",FromPort=8000,ToPort=8000,SourceSecurityGroupId=attr("Front","GroupId"))])

# 2. El ALB tiene un DNS interno. Las solicitudes del navegador llegan por CloudFront.
lb="ElasticLoadBalancingV2::"
alb=add("ALB",lb+"LoadBalancer",Type="application",Scheme="internal",
        Subnets=ref("PrivateSubnets"),SecurityGroups=[attr("Front","GroupId")],
        LoadBalancerAttributes=[dict(Key="idle_timeout.timeout_seconds",Value="120")])

# 3. El bucket de modelos lo crea deploy.sh antes de la pila para subir las imágenes.
# Este ARN identifica ese bucket, distinto del que contiene el frontend.
bucket="arn:${AWS::Partition}:s3:::${Bucket}"
# count es el mínimo de instancias por grupo. Los procesos por contenedor se
# definen en Dockerfile y Compose, aunque aquí coincidan los valores iniciales.
for name,count in [("Train",1),("Predict",2)]:
    train=name=="Train"
    # Cada perfil puede leer su ZIP. Sobre runs/ y published/ el entrenador escribe
    # y predicción lee. Solo predicción necesita enumerar el prefijo del catálogo.
    statements=[dict(Effect="Allow",Action="s3:GetObject",Resource=sub(bucket+"/${Key}/"+name+".zip"))]
    paths=[sub(bucket+"/"+p+"/*") for p in ("runs","published")]
    statements.append(dict(Effect="Allow", Action="s3:PutObject" if train else "s3:GetObject", Resource=paths))
    if name=="Predict":
        statements.append(dict(Effect="Allow",Action="s3:ListBucket",Resource=sub(bucket),
                               Condition={"StringEquals":{"s3:prefix":"published/"}}))
    # El rol concede permisos. El perfil permite asignar ese rol a la instancia EC2.
    role=add(name+"Role","IAM::Role",AssumeRolePolicyDocument=dict(Version="2012-10-17",Statement=[
        dict(Effect="Allow",Action="sts:AssumeRole",Principal=dict(Service="ec2.amazonaws.com"))]),
        Policies=[dict(PolicyName="Artifacts",PolicyDocument=dict(Version="2012-10-17",Statement=statements))])
    profile=add(name+"Profile","IAM::InstanceProfile",Roles=[role])
    # Cada aplicación tiene su propio grupo de destino aunque comparten puerto y ruta de salud.
    target=add(name+"Target",lb+"TargetGroup",VpcId=ref("Vpc"),Protocol="HTTP",Port=8000,
               HealthCheckPath="/health",HealthyThresholdCount=2,HealthCheckIntervalSeconds=15,
               TargetGroupAttributes=[dict(Key="deregistration_delay.timeout_seconds",Value="15")])

    # 4. UserData se ejecuta al crear la EC2. Python sustituye ROLE por Train o Predict.
    # Fn::Sub completa los parámetros de la pila antes de que Bash ejecute las órdenes.
    # Primero se comprueba el hash de Compose. Después se carga la imagen localmente
    # y se usa solo el Compose base para que el almacenamiento dependa de S3.
    script="""#!/bin/bash
set -euxo pipefail
dnf install -y docker unzip
systemctl enable --now docker
mkdir -p /opt/iris /usr/local/lib/docker/cli-plugins
cd /opt/iris
base=https://github.com/docker/compose/releases/download/v2.39.4
plugin=docker-compose-linux-x86_64
curl -fsSL --retry 4 "$base/$plugin" -o "$plugin"
echo "7af95166a730b87e172d4fc9aefea8725d3c6c7327d59149267b452114ddb7d4  $plugin" | sha256sum -c -
install -m 0755 "$plugin" /usr/local/lib/docker/cli-plugins/docker-compose
docker compose version
aws s3 cp s3://${Bucket}/${Key}/ROLE.zip release.zip --region ${AWS::Region}
unzip -o release.zip
docker load -i image.tar.gz
cat >.env <<'ENV'
IRIS_TAG=${ReleaseTag}
IRIS_BUCKET=${Bucket}
AWS_DEFAULT_REGION=${AWS::Region}
IRIS_BIND=0.0.0.0
IRIS_PORT=8000
ENV
docker compose -f docker-compose.yml up --no-build --pull never -d --wait --wait-timeout 120
""".replace("ROLE",name)
    # El contenedor obtiene credenciales temporales mediante IMDSv2. Dos saltos
    # permiten atravesar el puente Docker. La IP pública permite descargar dependencias.
    launch=add(name+"Launch","EC2::LaunchTemplate",LaunchTemplateData=dict(
        ImageId=ref("Image"),InstanceType="t3.small",IamInstanceProfile=dict(Name=profile),
        NetworkInterfaces=[dict(DeviceIndex=0,AssociatePublicIpAddress=True,Groups=[attr("Nodes","GroupId")])],
        MetadataOptions=dict(HttpTokens="required",HttpPutResponseHopLimit=2),UserData={"Fn::Base64":sub(script)}))
    # 5. El ASG espera durante el arranque antes de actuar sobre los checks del ALB.
    # El límite de una EC2 entrenadora refleja el alcance local del bloqueo de FastAPI.
    group=add(name+"Group","AutoScaling::AutoScalingGroup",MinSize=str(count),MaxSize="4" if name=="Predict" else "1",
        HealthCheckType="ELB",HealthCheckGracePeriod=600,VPCZoneIdentifier=ref("Subnets"),
        LaunchTemplate=dict(LaunchTemplateId=launch,Version=attr(name+"Launch","LatestVersionNumber")),
        TargetGroupARNs=[target])
    resources[name+"Group"]["DependsOn"]=name+"Route"
    if name=="Predict":
        # El 60 % es un objetivo de CPU media del grupo. Un lote breve de Iris
        # puede finalizar sin provocar ningún cambio en el número de instancias.
        add("Scale","AutoScaling::ScalingPolicy",AutoScalingGroupName=group,PolicyType="TargetTrackingScaling",
            TargetTrackingConfiguration=dict(TargetValue=60,PredefinedMetricSpecification=dict(PredefinedMetricType="ASGAverageCPUUtilization")))

# 6. El listener elige el grupo por ruta. Dentro del grupo se reparte el tráfico.
# Cualquier ruta del ALB que no corresponda a una API recibe 404.
listener=add("Listener",lb+"Listener",LoadBalancerArn=alb,Protocol="HTTP",Port=80,
             DefaultActions=[dict(Type="fixed-response",FixedResponseConfig=dict(StatusCode="404"))])
add("PredictRoute",lb+"ListenerRule",ListenerArn=listener,Priority=2,
    Conditions=[dict(Field="path-pattern",Values=["/predict","/runs","/runs/*"])],
    Actions=[dict(Type="forward",TargetGroupArn=ref("PredictTarget"))])
add("TrainRoute",lb+"ListenerRule",ListenerArn=listener,Priority=1,Conditions=[dict(Field="path-pattern",Values=["/train"])],
    Actions=[dict(Type="forward",TargetGroupArn=ref("TrainTarget"))])

# 7. Completar la distribución y las salidas que leen los scripts de publicación.
outputs = build_distribution(resources, add, ref, attr, sub)
print(json.dumps(dict(Parameters=params, Resources=resources, Outputs=outputs), indent=2))
