#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
: "${AWS_PROFILE:?Indica perfil}" "${AWS_REGION:?Indica región}" "${VPC:?Indica VPC}" "${SUBNETS:?Dos subredes públicas}" "${PRIVATE_SUBNETS:?Dos subredes privadas}" "${CLASSROOM:?IP pública con /32}"
export AWS_DEFAULT_REGION="$AWS_REGION"
export AWS_PAGER=""
[[ "$CLASSROOM" == */32 && "$SUBNETS" == *,* && "$PRIVATE_SUBNETS" == *,* ]] || exit 2
stack=iris-semana3
if aws cloudformation describe-stacks --stack-name "$stack" >/dev/null 2>&1; then
  echo "Ya existe $stack. Este script solo crea un laboratorio nuevo."; exit 1
fi
python3 - "$CLASSROOM" <<'CHECK'
import ipaddress, sys
ipaddress.IPv4Network(sys.argv[1])
CHECK
prefix=$(aws ec2 describe-managed-prefix-lists --filters Name=prefix-list-name,Values=com.amazonaws.global.cloudfront.origin-facing --query 'PrefixLists[0].PrefixListId' --output text)
[[ "$prefix" == pl-* ]] || { echo "Lista de prefijos de CloudFront no disponible"; exit 1; }
(cd 01-frontend && npm ci && npm run build)
id=$(python3 -c 'import uuid;print(uuid.uuid4().hex[:16])')
bucket="iris-semana3-$id"
key="release/$id"
package=$(mktemp -d)
(cd 02-backend-entrenamiento && zip -q "$package/Train.zip" app.py pipeline.py storage.py requirements.txt)
(cd 03-backend-prediccion && zip -q "$package/Predict.zip" app.py storage.py requirements.txt)
echo "Bucket independiente para conservar los resultados: $bucket"
aws s3 mb "s3://$bucket" --region "$AWS_REGION"
aws s3api put-public-access-block --bucket "$bucket" --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3 cp "$package/" "s3://$bucket/$key/" --recursive
aws cloudformation deploy --stack-name "$stack" --template-file soporte/aws/iris.json --capabilities CAPABILITY_IAM \
  --parameter-overrides "Vpc=$VPC" "Subnets=$SUBNETS" "PrivateSubnets=$PRIVATE_SUBNETS" "PrefixList=$prefix" "Classroom=$CLASSROOM" "Bucket=$bucket" "Key=$key"
bash soporte/aws/publicar-frontend.sh --compilado
url=$(aws cloudformation describe-stacks --stack-name "$stack" --query "Stacks[0].Outputs[?OutputKey=='URL'].OutputValue | [0]" --output text)
for target in TrainTarget PredictTarget; do
  arn=$(aws cloudformation describe-stack-resource --stack-name "$stack" --logical-resource-id "$target" --query 'StackResourceDetail.PhysicalResourceId' --output text)
  expected=1
  if [ "$target" = PredictTarget ]; then expected=2; fi
  for attempt in {1..60}; do
    count=$(aws elbv2 describe-target-health --target-group-arn "$arn" --query "length(TargetHealthDescriptions[?TargetHealth.State=='healthy'])" --output text)
    if [ "$count" -ge "$expected" ]; then break; fi
    sleep 10
  done
  if [ "$count" -lt "$expected" ]; then echo "Revisar $target en EC2. Los recursos siguen activos."; exit 1; fi
done
curl --fail --retry 3 "$url/runs" | python3 -c 'import json,sys; assert isinstance(json.load(sys.stdin),list)'
echo "Abre $url y pulsa Entrenar modelos."
