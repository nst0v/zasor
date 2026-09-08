#!/usr/bin/env bash
# Publish a committed revision through the restricted server deploy account.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -n "$(git status --porcelain)" ]]; then
  echo "Commit or stash working-tree changes before deployment." >&2
  exit 1
fi
zasor_revision="$(git rev-parse --verify --end-of-options "${1:-HEAD}^{commit}")"
zasor_key="${ZASOR_DEPLOY_KEY:-$HOME/.ssh/zasor_deploy_ed25519}"
zasor_host="${ZASOR_DEPLOY_HOST:-zasor-deploy@155.212.143.18}"
if [[ ! -f "$zasor_key" ]]; then
  echo "Deploy identity is missing: $zasor_key" >&2
  exit 1
fi
node --test tests/js/metrica.test.cjs
python3 -m unittest discover -s tests -p 'test_server_release.py'
git archive --format=tar.gz "$zasor_revision" | ssh -T \
  -i "$zasor_key" -o IdentitiesOnly=yes -o BatchMode=yes \
  -o StrictHostKeyChecking=yes -o ConnectTimeout=10 \
  -o ServerAliveInterval=15 -o ServerAliveCountMax=3 \
  "$zasor_host" "deploy $zasor_revision"
