#!/usr/bin/env bash
# Execute a separately reviewed, already-local Linux image in an offline sandbox.
set -euo pipefail
if [[ $# != 1 || ! $1 =~ ^sha256:[0-9a-f]{64}$ ]]; then
  printf 'Usage: %s sha256:LOCAL_IMAGE_ID\n' "$0" >&2
  exit 2
fi
if [[ -n ${DOCKER_CONTEXT:-} ]]; then
  endpoint=$(docker context inspect "$DOCKER_CONTEXT" --format '{{.Endpoints.docker.Host}}')
else
  endpoint=${DOCKER_HOST:-$(docker context inspect --format '{{.Endpoints.docker.Host}}')}
fi
if [[ $endpoint != unix://* ]]; then
  printf 'Use a local Unix-socket Docker context.\n' >&2
  exit 2
fi
unset DOCKER_CONTEXT
export DOCKER_HOST="$endpoint"
# Volume declarations can create writable mounts even without command-line mounts.
if [[ $(docker image inspect --format '{{len .Config.Volumes}}' "$1") != 0 ]]; then
  printf 'Image-declared volumes are outside the sandbox profile.\n' >&2
  exit 2
fi
work=$(mktemp -d)
cleanup() {
  local cid
  if [[ -f $work/cid ]]; then
    cid=$(<"$work/cid")
    if [[ $cid =~ ^[0-9a-f]{64}$ ]]; then
      docker rm -f "$cid" >/dev/null 2>&1 || true
    fi
  fi
  rm -f "$work/cid" "$work/observation"
  rmdir "$work"
}
trap cleanup EXIT
# Capture a bounded combined stream before exposing any target output.
max_observation_bytes=65536
set +e
timeout --signal=TERM --kill-after=5s 60s docker run --rm --cidfile "$work/cid" --pull=never \
  --network=none --ipc=private --read-only --cap-drop=ALL \
  --security-opt=no-new-privileges --user=65534:65534 \
  --memory=256m --memory-swap=256m --cpus=1 --pids-limit=64 \
  --tmpfs /tmp:rw,noexec,nosuid,nodev,size=16m,mode=1777 \
  --log-driver=none "$1" 2>&1 | head -c "$((max_observation_bytes + 1))" > "$work/observation"
pipeline_status=("${PIPESTATUS[@]}")
set -e

if (( pipeline_status[1] != 0 )); then
  printf 'Could not collect the container observation.\n' >&2
  exit 1
fi
if (( $(wc -c < "$work/observation") > max_observation_bytes )); then
  printf 'Container observation exceeded %d bytes.\n' "$max_observation_bytes" >&2
  exit 1
fi
cat "$work/observation"
exit "${pipeline_status[0]}"
