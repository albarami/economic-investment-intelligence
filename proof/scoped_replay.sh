#!/bin/bash
# Lead-shell wrapper for one scoped assembly replay. Not part of the product.
# Refuses a cache that is the reference, inside it, or inside this repository,
# and an output directory that already exists. The reference cache is hashed
# before and after the replay; any difference exits 3.

set -euo pipefail

refuse() {
  printf '%s\n' "$1"
  exit 2
}

is_inside() {
  case "$1/" in
    "$2"/*) return 0 ;;
  esac
  return 1
}

list_files() {
  local root="$1"
  local out="$2"
  local path rel digest size
  : >"$out"
  if [ ! -d "$root" ]; then
    return 0
  fi
  while IFS= read -r -d '' path; do
    rel="${path#"$root"/}"
    digest=$(sha256sum -- "$path")
    digest="${digest%% *}"
    size=$(stat -c '%s' -- "$path")
    printf '%s %s %s\n' "$digest" "$size" "$rel" >>"$out"
  done < <(find -P "$root" -type f -print0 | LC_ALL=C sort -z)
}

if [ "$#" -ne 5 ]; then
  refuse usage
fi

ROOT=$(cd "$(dirname "$0")/.." && pwd)
CACHE_COPY=$(realpath -m -- "$1")
REFERENCE_CACHE=$(realpath -m -- "$2")
SEED=$3
REPLAY_PY=$(realpath -m -- "$4")
OUT_DIR=$(realpath -m -- "$5")

if [ "$CACHE_COPY" = "$REFERENCE_CACHE" ]; then
  refuse cache_copy_equals_reference
fi
if is_inside "$CACHE_COPY" "$REFERENCE_CACHE"; then
  refuse cache_copy_inside_reference
fi
if is_inside "$CACHE_COPY" "$ROOT"; then
  refuse cache_inside_repository
fi
if is_inside "$REFERENCE_CACHE" "$ROOT"; then
  refuse cache_inside_repository
fi
if [ -e "$OUT_DIR" ]; then
  refuse out_dir_exists
fi

mkdir -p -- "$OUT_DIR"
cd "$ROOT" || refuse usage

STARTED=$(date -u +%Y-%m-%dT%H:%M:%SZ)
INPUT_HASHES=$(
  printf '%s %s\n' \
    "review/verified_places.csv" \
    "$(sha256sum -- "$ROOT/custodian/publicdata/review/verified_places.csv")" \
    "review/flagship_candidates.yaml" \
    "$(sha256sum -- "$ROOT/custodian/publicdata/review/flagship_candidates.yaml")" \
    "review/licences/CDLA-Permissive-2.0.txt" \
    "$(sha256sum -- "$ROOT/custodian/publicdata/review/licences/CDLA-Permissive-2.0.txt")" \
    "places/review.py" \
    "$(sha256sum -- "$ROOT/custodian/src/eii_custodian/publicdata/places/review.py")"
)
# sha256sum prints "digest  path". Keep the digest only.
INPUT_DIGESTS=""
while read -r name digest _rest; do
  INPUT_DIGESTS="${INPUT_DIGESTS}${name} ${digest}"$'\n'
done <<<"$INPUT_HASHES"

list_files "$REFERENCE_CACHE" "$OUT_DIR/reference.list"

set +e
uv run --locked python "$REPLAY_PY" "$CACHE_COPY" "$SEED" >"$OUT_DIR/replay.log"
REPLAY_RC=$?
set -e
printf '%s\n' "$REPLAY_RC" >"$OUT_DIR/replay.rc"

list_files "$REFERENCE_CACHE" "$OUT_DIR/reference.after"
if ! cmp -s "$OUT_DIR/reference.list" "$OUT_DIR/reference.after"; then
  rm -f -- "$OUT_DIR/reference.after"
  printf '%s\n' "reference_changed"
  exit 3
fi
rm -f -- "$OUT_DIR/reference.after"

VERDICT=""
if [ -s "$OUT_DIR/replay.log" ]; then
  VERDICT=$(tail -n 1 "$OUT_DIR/replay.log")
  VERDICT=${VERDICT%$'\r'}
fi
ENDED=$(date -u +%Y-%m-%dT%H:%M:%SZ)
REPLAY_SHA=$(sha256sum -- "$REPLAY_PY")
REPLAY_SHA=${REPLAY_SHA%% *}
HEAD=$(git rev-parse HEAD)
TREE=$(git rev-parse 'HEAD^{tree}')

export EII_INPUT_DIGESTS="$INPUT_DIGESTS"
export EII_REPLAY_SHA="$REPLAY_SHA"
export EII_SEED="$SEED"
export EII_REPLAY_RC="$REPLAY_RC"
export EII_VERDICT="$VERDICT"
export EII_STARTED="$STARTED"
export EII_ENDED="$ENDED"
export EII_HEAD="$HEAD"
export EII_TREE="$TREE"
export EII_RECEIPT_PATH="$OUT_DIR/receipt.json"

uv run --locked python - <<'PY'
import json
import os
from pathlib import Path

inputs: dict[str, str] = {}
for line in os.environ["EII_INPUT_DIGESTS"].splitlines():
    if line == "":
        continue
    name, digest = line.split(" ", 1)
    inputs[name] = digest
payload = {
    "ended_at": os.environ["EII_ENDED"],
    "head": os.environ["EII_HEAD"],
    "inputs_sha256": inputs,
    "kind": "assembly_replay_scoped",
    "replay_py_sha256": os.environ["EII_REPLAY_SHA"],
    "replay_rc": int(os.environ["EII_REPLAY_RC"]),
    "seed": os.environ["EII_SEED"],
    "started_at": os.environ["EII_STARTED"],
    "tree": os.environ["EII_TREE"],
    "verdict": os.environ["EII_VERDICT"],
}
Path(os.environ["EII_RECEIPT_PATH"]).write_text(
    json.dumps(payload, sort_keys=True) + "\n",
    encoding="utf-8",
)
PY

exit "$REPLAY_RC"
