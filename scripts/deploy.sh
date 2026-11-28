#!/usr/bin/env bash
# Legacy Beget VPS deployment. Current REG.RU/Passenger procedure: docs/PRODUCTION.md.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ -z "${ZASOR_DEPLOY_HOST:-}" ]]; then
  echo "This legacy script requires an explicit ZASOR_DEPLOY_HOST; current production is on REG.RU. See docs/PRODUCTION.md." >&2
  exit 1
fi
if [[ -n "$(git status --porcelain)" ]]; then
  echo "Commit or stash working-tree changes before deployment." >&2
  exit 1
fi
zasor_revision="$(git rev-parse --verify --end-of-options "${1:-HEAD}^{commit}")"
zasor_key="${ZASOR_DEPLOY_KEY:-$HOME/.ssh/zasor_deploy_ed25519}"
zasor_host="$ZASOR_DEPLOY_HOST"
if [[ ! -f "$zasor_key" ]]; then
  echo "Deploy identity is missing: $zasor_key" >&2
  exit 1
fi
node --test tests/js/*.test.cjs
python3 -m unittest discover -s tests -p 'test_server_release.py'
git archive --format=tar.gz "$zasor_revision" | ssh -T \
  -i "$zasor_key" -o IdentitiesOnly=yes -o BatchMode=yes \
  -o StrictHostKeyChecking=yes -o ConnectTimeout=10 \
  -o ServerAliveInterval=15 -o ServerAliveCountMax=3 \
  "$zasor_host" "deploy $zasor_revision"
