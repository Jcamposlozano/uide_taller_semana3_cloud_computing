"""Genera la plantilla con CloudFront, S3 y dos grupos de destino y permisos distintos por función."""
import json
from cloudfront import build_distribution

resources = {}
params = {k:dict(Type=t) for k,t in dict(Vpc="AWS::EC2::VPC::Id", Subnets="List<AWS::EC2::Subnet::Id>",
    PrivateSubnets="List<AWS::EC2::Subnet::Id>", PrefixList="String",
    Bucket="String", Key="String", Classroom="String", Image="AWS::SSM::Parameter::Value<AWS::EC2::Image::Id>").items()}
params["Image"]["Default"]="/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
params["Classroom"]["AllowedPattern"]=r"(?:[0-9]{1,3}\.){3}[0-9]{1,3}/32"


def ref(name):
    return {"Ref":name}


def attr(name, key="Arn"):
    return {"Fn::GetAtt":[name,key]}


def sub(value):
    return {"Fn::Sub":value}


def add(name, kind, **props):
    resources[name]=dict(Type="AWS::"+kind, Properties=props)
    return ref(name)


front=add("Front","EC2::SecurityGroup",GroupDescription="Iris classroom",VpcId=ref("Vpc"),
          SecurityGroupIngress=[dict(IpProtocol="tcp",FromPort=80,ToPort=80,SourcePrefixListId=ref("PrefixList"))])
add("Nodes","EC2::SecurityGroup",GroupDescription="ALB only",VpcId=ref("Vpc"),
    SecurityGroupIngress=[dict(IpProtocol="tcp",FromPort=8000,ToPort=8000,SourceSecurityGroupId=attr("Front","GroupId"))])
lb="ElasticLoadBalancingV2::"
alb=add("ALB",lb+"LoadBalancer",Type="application",Scheme="internal",
        Subnets=ref("PrivateSubnets"),SecurityGroups=[attr("Front","GroupId")],
        LoadBalancerAttributes=[dict(Key="idle_timeout.timeout_seconds",Value="120")])
bucket="arn:${AWS::Partition}:s3:::${Bucket}"
for name,module,count in [("Train","app",1),("Predict","app",2)]:
    train=name=="Train"
    statements=[dict(Effect="Allow",Action="s3:GetObject",Resource=sub(bucket+"/${Key}/"+name+".zip"))]
    paths=[sub(bucket+"/"+p+"/*") for p in ("runs","published")]
    statements.append(dict(Effect="Allow", Action="s3:PutObject" if train else "s3:GetObject", Resource=paths))
    if name=="Predict":
        statements.append(dict(Effect="Allow",Action="s3:ListBucket",Resource=sub(bucket),
                               Condition={"StringEquals":{"s3:prefix":"published/"}}))
    role=add(name+"Role","IAM::Role",AssumeRolePolicyDocument=dict(Version="2012-10-17",Statement=[
        dict(Effect="Allow",Action="sts:AssumeRole",Principal=dict(Service="ec2.amazonaws.com"))]),
        Policies=[dict(PolicyName="Artifacts",PolicyDocument=dict(Version="2012-10-17",Statement=statements))])
    profile=add(name+"Profile","IAM::InstanceProfile",Roles=[role])
    target=add(name+"Target",lb+"TargetGroup",VpcId=ref("Vpc"),Protocol="HTTP",Port=8000,
               HealthCheckPath="/health",HealthyThresholdCount=2,HealthCheckIntervalSeconds=15,
               TargetGroupAttributes=[dict(Key="deregistration_delay.timeout_seconds",Value="15")])
    script="""#!/bin/bash
set -euxo pipefail
dnf install -y python3.11 python3.11-pip unzip
mkdir -p /opt/iris
cd /opt/iris
aws s3 cp s3://${Bucket}/${Key}/ROLE.zip release.zip --region ${AWS::Region}
unzip -o release.zip
python3.11 -m venv venv
venv/bin/pip install -r requirements.txt
cat >/etc/systemd/system/iris.service <<'UNIT'
[Unit]
After=network-online.target
[Service]
User=ec2-user
WorkingDirectory=/opt/iris
Environment=IRIS_BUCKET=${Bucket} AWS_DEFAULT_REGION=${AWS::Region} OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
ExecStart=/opt/iris/venv/bin/uvicorn MODULE:app --workers COUNT --host 0.0.0.0 --port 8000
Restart=always
RestartSec=5
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable --now iris
""".replace("ROLE",name).replace("MODULE",module).replace("COUNT",str(count))
    launch=add(name+"Launch","EC2::LaunchTemplate",LaunchTemplateData=dict(
        ImageId=ref("Image"),InstanceType="t3.small",IamInstanceProfile=dict(Name=profile),
        NetworkInterfaces=[dict(DeviceIndex=0,AssociatePublicIpAddress=True,Groups=[attr("Nodes","GroupId")])],
        MetadataOptions=dict(HttpTokens="required"),UserData={"Fn::Base64":sub(script)}))
    group=add(name+"Group","AutoScaling::AutoScalingGroup",MinSize=str(count),MaxSize="4" if name=="Predict" else "1",
        HealthCheckType="ELB",HealthCheckGracePeriod=600,VPCZoneIdentifier=ref("Subnets"),
        LaunchTemplate=dict(LaunchTemplateId=launch,Version=attr(name+"Launch","LatestVersionNumber")),
        TargetGroupARNs=[target])
    resources[name+"Group"]["DependsOn"]=name+"Route"
    if name=="Predict":
        add("Scale","AutoScaling::ScalingPolicy",AutoScalingGroupName=group,PolicyType="TargetTrackingScaling",
            TargetTrackingConfiguration=dict(TargetValue=60,PredefinedMetricSpecification=dict(PredefinedMetricType="ASGAverageCPUUtilization")))
listener=add("Listener",lb+"Listener",LoadBalancerArn=alb,Protocol="HTTP",Port=80,
             DefaultActions=[dict(Type="fixed-response",FixedResponseConfig=dict(StatusCode="404"))])
add("PredictRoute",lb+"ListenerRule",ListenerArn=listener,Priority=2,
    Conditions=[dict(Field="path-pattern",Values=["/predict","/runs","/runs/*"])],
    Actions=[dict(Type="forward",TargetGroupArn=ref("PredictTarget"))])
add("TrainRoute",lb+"ListenerRule",ListenerArn=listener,Priority=1,Conditions=[dict(Field="path-pattern",Values=["/train"])],
    Actions=[dict(Type="forward",TargetGroupArn=ref("TrainTarget"))])
outputs = build_distribution(resources, add, ref, attr, sub)
print(json.dumps(dict(Parameters=params, Resources=resources, Outputs=outputs), indent=2))
