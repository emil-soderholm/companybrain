#!/usr/bin/env bash
# Company Brain — Build & Deploy Static Web Frontend to LXC 1 (Nginx)
# Track A Owner: Emil (Task CB-15)
#
# Runs on a developer workstation to build client/dist/ with VITE_API_BASE_URL=/api
# and deploy the static bundle cleanly into /var/www/companybrain on LXC 1.
#
# Usage:
#   ./infra/lxc1-nginx/deploy-web.sh
#   LXC1_SSH_HOST=root@vamk.net LXC1_SSH_PORT=23019 ./infra/lxc1-nginx/deploy-web.sh

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
CLIENT_DIR="${REPO_ROOT}/client"

LXC1_SSH_HOST="${LXC1_SSH_HOST:-root@vamk.net}"
LXC1_SSH_PORT="${LXC1_SSH_PORT:-23019}"
WEB_ROOT="${WEB_ROOT:-/var/www/companybrain}"

TMP_ARCHIVE="$(mktemp /tmp/companybrain-web-XXXXXX.tar.gz)"
cleanup() {
    rm -f "${TMP_ARCHIVE}"
}
trap cleanup EXIT

echo "[1/3] Building static Web SPA in ${CLIENT_DIR} (VITE_API_BASE_URL=/api)..."
(
    cd "${CLIENT_DIR}"
    if [[ ! -d node_modules ]]; then
        ELECTRON_SKIP_BINARY_DOWNLOAD=1 npm ci
    fi
    VITE_API_BASE_URL=/api npm run build:web
)

echo "[2/3] Packaging ${CLIENT_DIR}/dist..."
COPYFILE_DISABLE=1 tar --no-xattrs -czf "${TMP_ARCHIVE}" -C "${CLIENT_DIR}/dist" .

echo "[3/3] Uploading and extracting into ${LXC1_SSH_HOST}:${WEB_ROOT} (port ${LXC1_SSH_PORT})..."
scp -P "${LXC1_SSH_PORT}" "${TMP_ARCHIVE}" "${LXC1_SSH_HOST}:/tmp/cb-web-dist.tar.gz"
ssh -p "${LXC1_SSH_PORT}" "${LXC1_SSH_HOST}" \
    "set -euo pipefail && mkdir -p '${WEB_ROOT}' && find '${WEB_ROOT}' -mindepth 1 -delete && tar xzf /tmp/cb-web-dist.tar.gz -C '${WEB_ROOT}' && chown -R www-data:www-data '${WEB_ROOT}' && rm -f /tmp/cb-web-dist.tar.gz"

echo "Web SPA deployed successfully to ${WEB_ROOT} on ${LXC1_SSH_HOST}."
