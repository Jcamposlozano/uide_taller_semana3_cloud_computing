#!/usr/bin/env bash
# Servidor de desarrollo de Angular. En AWS se publican los archivos compilados en S3.
set -eu
cd "$(dirname "$0")"
export NG_CLI_ANALYTICS=false
# npm ci usa las versiones de package-lock.json si todavía no se instaló la CLI local.
if [ ! -x node_modules/.bin/ng ]; then npm ci; fi
exec node_modules/.bin/ng serve --host 127.0.0.1 --port 8410
