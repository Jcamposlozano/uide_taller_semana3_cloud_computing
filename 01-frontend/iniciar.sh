#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
export NG_CLI_ANALYTICS=false
if [ ! -x node_modules/.bin/ng ]; then npm ci; fi
exec node_modules/.bin/ng serve --host 127.0.0.1 --port 8410
