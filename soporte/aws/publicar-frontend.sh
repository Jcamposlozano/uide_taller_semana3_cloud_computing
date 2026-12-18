#!/usr/bin/env bash
# Solo actualiza los recursos estáticos. Los modelos y las EC2 quedan intactos.
set -euo pipefail
cd "$(dirname "$0")/../.."
: "${AWS_PROFILE:?Indica perfil}" "${AWS_REGION:?Indica región}"
export AWS_DEFAULT_REGION="$AWS_REGION" AWS_PAGER=""
# deploy.sh pasa --compilado. En una actualización independiente se reconstruye Angular.
if [[ "${1:-}" != "--compilado" ]]; then
  (cd 01-frontend && npm ci && npm run build)
fi

# Recibe una clave de Outputs y devuelve el valor de la pila activa del laboratorio.
output() {
  aws cloudformation describe-stacks --stack-name iris-semana3 \
    --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue | [0]" --output text
}
# SiteBucket es el origen web. No sincronizar nunca Angular con ModelBucket.
site=$(output SiteBucket)
distribution=$(output DistributionId)
url=$(output URL)
[[ "$url" == https://*.cloudfront.net && "$site" != None && "$distribution" != None ]] || exit 1
dist=01-frontend/dist/iris-frontend/browser
test -f "$dist/index.html"
# Subir el HTML al final evita que apunte a archivos todavía ausentes.
aws s3 sync "$dist/" "s3://$site/" --exclude index.html --cache-control 'public,max-age=3600'
aws s3 cp "$dist/index.html" "s3://$site/index.html" --cache-control 'no-cache,max-age=0,must-revalidate' --content-type 'text/html; charset=utf-8'
# Invalidar después de la subida y esperar antes de comprobar la portada pública.
id=$(aws cloudfront create-invalidation --distribution-id "$distribution" --paths '/*' --query Invalidation.Id --output text)
aws cloudfront wait invalidation-completed --distribution-id "$distribution" --id "$id"
echo "Angular publicado en $url desde $site"
curl --fail --silent --show-error --retry 3 "$url/" | grep -q '<app-root'
