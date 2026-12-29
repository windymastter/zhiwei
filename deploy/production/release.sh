#!/usr/bin/env bash
set -euo pipefail
cd /opt/zhiwei
exec 9>/opt/zhiwei/release.lock
flock -n 9 || exit 75
export ZHIWEI_PUBLIC_HOST
ZHIWEI_PUBLIC_HOST=$(cat host)
run_revision() {
  export ZHIWEI_REVISION="$1" ZHIWEI_IMAGE="zhiwei:sha-$1"
  docker image tag "$2" "$ZHIWEI_IMAGE" &&
  docker compose -f compose.yaml up --detach --pull never --wait --wait-timeout 45 &&
    python3 health.py
}
if [[ "${1:-}" == rollback ]]; then
  read -r rev image < previous
else
  rev="$1"
  image="$2"
fi
[[ "$rev" =~ ^[0-9a-f]{40}$ && "$image" =~ ^sha256:[a-f0-9]{64}$ ]]
test "$(docker image inspect --format '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$image")" = "$rev"
if run_revision "$rev" "$image"; then
  if [[ -f current && "$(cat current)" != "$rev $image" ]]; then cp current previous; fi
  printf '%s %s\n' "$rev" "$image" > current.new
  mv current.new current
else
  if [[ -f current ]]; then
    echo "Health check failed, restoring previous build" >&2
    read -r oldrev oldimage < current
    run_revision "$oldrev" "$oldimage"
  else
    docker compose -f compose.yaml stop api
  fi
  exit 1
fi
