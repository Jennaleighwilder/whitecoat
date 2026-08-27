#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
SAINT_JUDE_DIR="${SAINT_JUDE_PATH:-$REPO_DIR/vendor/saint_jude}"
if [[ ! -f "$SAINT_JUDE_DIR/jude_core.py" && -f "$HOME/saint_jude/jude_core.py" ]]; then
  SAINT_JUDE_DIR="$HOME/saint_jude"
fi
DET_TMP="$(mktemp -d "${TMPDIR:-/tmp}/whitecoat-determinism.XXXXXX")"
trap 'if [[ -n "${DET_TMP:-}" && -d "$DET_TMP" ]]; then rm -rf "$DET_TMP"; fi' EXIT

reference_hash=""
versions=0
docker_versions=0

record_hash() {
  local label="$1"
  local value="$2"
  printf '%-20s %s\n' "$label" "$value"
  if [[ -z "$reference_hash" ]]; then
    reference_hash="$value"
  elif [[ "$value" != "$reference_hash" ]]; then
    printf 'DETERMINISM FAILURE: %s differs from reference %s\n' "$value" "$reference_hash" >&2
    exit 1
  fi
}

run_local() {
  local interpreter="$1"
  local label="$2"
  local destination="$DET_TMP/$label"
  "$interpreter" -m whitecoat.suite full \
    --config "$REPO_DIR/suite.yaml" --out "$destination" >/dev/null
  local value
  value="$("$interpreter" -c 'import json,sys; print(json.load(open(sys.argv[1]))["manifest_hash"])' "$destination/evidence_packet.json")"
  record_hash "$label" "$value"
  versions=$((versions + 1))
}

seen=""
for command in python3.10 python3.11 python3.12 python3.13 python3.14 python3; do
  if ! command -v "$command" >/dev/null 2>&1; then
    continue
  fi
  resolved="$(command -v "$command")"
  if [[ " $seen " == *" $resolved "* ]]; then
    continue
  fi
  seen="$seen $resolved"
  run_local "$resolved" "local-$command"
done

if ! command -v docker >/dev/null 2>&1 || ! docker info >/dev/null 2>&1; then
  printf 'Docker is required for the determinism gate but is unavailable.\n' >&2
  exit 1
fi

for version in 3.10 3.11 3.12; do
  destination="$DET_TMP/docker-$version"
  mkdir -p "$destination"
  docker run --rm \
    -v "$REPO_DIR:/work:ro" \
    -v "$SAINT_JUDE_DIR:/saint_jude:ro" \
    -v "$destination:/out" \
    -e SAINT_JUDE_PATH=/saint_jude \
    -w /work "python:$version-slim" \
    sh -c 'pip install --quiet pandas==2.3.3 && python -m whitecoat.suite full --config /work/suite.yaml --out /out >/dev/null'
  value="$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["manifest_hash"])' "$destination/evidence_packet.json")"
  record_hash "docker-python$version" "$value"
  versions=$((versions + 1))
  docker_versions=$((docker_versions + 1))
done

if (( versions < 3 || docker_versions < 1 )); then
  printf 'DETERMINISM FAILURE: need at least three interpreter runs including Docker.\n' >&2
  exit 1
fi

printf 'PASS: %d interpreter runs, including %d Docker runs, produced one manifest hash.\n' "$versions" "$docker_versions"
