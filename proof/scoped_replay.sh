#!/bin/bash
# Places-stage proof wrapper. Not part of the product.
# The caller runs this from the clone so `uv run --locked` finds the project.
# Offline execution is set here. The caller's environment is not consulted.
#
# Exit 0: the stage returned 0 and every binding held.
# Exit 2: a closed refusal before the stage, or an operational refusal.
# Exit 3: a binding changed, or the post-stage preflight could not prove it.
# Any other exit code is the stage's own code, after a receipt was written.
#
# Exit 2 reasons: usage, cache_copy_equals_reference, cache_copy_inside_reference,
# cache_inside_repository, cache_missing, out_dir_exists, unsupported_layout,
# listing_failed, hash_failed, module_missing, module_hash, git_failed,
# registry_drift, production_drift, run_record_drift, run_record_missing,
# write_failed.
# Exit 3 reasons: reference_changed, parent_changed, input_hash, copy_listing,
# head_changed, tree_changed, registry_drift, production_drift, run_record_drift,
# run_record_missing, unsupported_layout, hash_failed and git_failed. The last
# four are exit 3 only from post-stage preflight; other operational sites exit 2.

set -euo pipefail

export UV_OFFLINE=1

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

py() {
  set +e
  PY_OUT=$(uv run --offline --locked python "$CHECK" "$@")
  PY_RC=$?
  set -e
  PY_OUT=${PY_OUT##*$'\n'}
  if [ "$PY_RC" -ne 0 ]; then
    printf '%s\n' "$PY_OUT"
    exit "$PY_RC"
  fi
}

has_link() {
  local remaining=$1
  local cursor=.
  local component
  case "$remaining" in /*) cursor=/ ;; esac
  while [ -n "$remaining" ]; do
    case "$remaining" in
      */*) component=${remaining%%/*}; remaining=${remaining#*/} ;;
      *) component=$remaining; remaining= ;;
    esac
    if [ -z "$component" ]; then
      continue
    fi
    cursor=${cursor%/}/$component
    if [ -L "$cursor" ]; then
      return 0
    fi
  done
  return 1
}

after_bindings() {
  set +e
  PY_OUT=$(uv run --offline --locked python "$CHECK" --preflight "$CACHE_COPY" "$REFERENCE_CACHE")
  PY_RC=$?
  set -e
  PY_OUT=${PY_OUT##*$'\n'}
  if [ "$PY_RC" -ne 0 ]; then
    printf '%s\n' "$PY_OUT"
    exit 3
  fi
}

parent_names() {
  local parent
  parent=$(dirname -- "$1")
  set +e
  PARENT_TEXT=$(find -P "$parent" -mindepth 1 -maxdepth 1 -printf '%f\n' 2>/dev/null | LC_ALL=C sort 2>/dev/null)
  local rc=$?
  set -e
  if [ "$rc" -ne 0 ]; then
    refuse listing_failed
  fi
}

if [ "$#" -ne 4 ]; then
  refuse usage
fi
if has_link "$1" || has_link "$2"; then
  refuse unsupported_layout
fi

ROOT=$(cd "$(dirname "$0")/.." && pwd)
MODULE=$(cd "$(dirname "$0")" && pwd)/places_stage_call.py
CHECK=$(cd "$(dirname "$0")" && pwd)/coverage_check.py
CACHE_COPY=$(realpath -m -- "$1")
REFERENCE_CACHE=$(realpath -m -- "$2")
EXPECTED_MODULE=$3
OUT_DIR=$(realpath -m -- "$4")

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
if [ -L "$MODULE" ]; then
  refuse unsupported_layout
fi
if [ ! -f "$MODULE" ]; then
  refuse module_missing
fi
if ! ACTUAL=$(sha256sum -- "$MODULE" 2>/dev/null); then
  refuse hash_failed
fi
ACTUAL=${ACTUAL%% *}
if [ "$ACTUAL" != "$EXPECTED_MODULE" ]; then
  refuse module_hash
fi
if [ ! -d "$CACHE_COPY" ] || [ ! -d "$REFERENCE_CACHE" ]; then
  refuse cache_missing
fi
py --preflight "$CACHE_COPY" "$REFERENCE_CACHE"

py --list "$REFERENCE_CACHE"
REF_LIST=$PY_OUT
py --list "$CACHE_COPY" inputs
COPY_LIST=$PY_OUT
if [ -e "$OUT_DIR" ]; then
  refuse out_dir_exists
fi
if ! mkdir -p -- "$OUT_DIR" 2>/dev/null; then
  refuse write_failed
fi
parent_names "$CACHE_COPY"
PARENT_BEFORE=$PARENT_TEXT

if [ ! -e "$ROOT/.git" ]; then
  refuse git_failed
fi
set +e
HEAD=$(git -C "$ROOT" rev-parse HEAD 2>/dev/null)
GIT_RC=$?
set -e
if [ "$GIT_RC" -ne 0 ]; then
  refuse git_failed
fi
set +e
TREE=$(git -C "$ROOT" rev-parse 'HEAD^{tree}' 2>/dev/null)
GIT_RC=$?
set -e
if [ "$GIT_RC" -ne 0 ]; then
  refuse git_failed
fi

py --inputs "$ROOT" "$CACHE_COPY"
if ! printf '%s\n' "$PY_OUT" 2>/dev/null >"$OUT_DIR/inputs.json"; then
  refuse write_failed
fi
STARTED=$(date -u +%Y-%m-%dT%H:%M:%SZ)
if ! : 2>/dev/null >"$OUT_DIR/stage.log" || ! : 2>/dev/null >"$OUT_DIR/stage.err"; then
  refuse write_failed
fi

set +e
uv run --offline --locked python "$MODULE" "$CACHE_COPY" >"$OUT_DIR/stage.log" 2>"$OUT_DIR/stage.err"
STAGE_RC=$?
set -e
ENDED=$(date -u +%Y-%m-%dT%H:%M:%SZ)
after_bindings

py --list "$REFERENCE_CACHE"
if [ "$PY_OUT" != "$REF_LIST" ]; then
  printf '%s\n' reference_changed
  exit 3
fi
py --list "$CACHE_COPY" inputs
if [ "$PY_OUT" != "$COPY_LIST" ]; then
  printf '%s\n' copy_listing
  exit 3
fi
py --inputs "$ROOT" "$CACHE_COPY"
if ! printf '%s\n' "$PY_OUT" 2>/dev/null >"$OUT_DIR/inputs.after"; then
  refuse write_failed
fi
if ! cmp -s "$OUT_DIR/inputs.json" "$OUT_DIR/inputs.after"; then
  printf '%s\n' input_hash
  exit 3
fi
parent_names "$CACHE_COPY"
if [ "$PARENT_TEXT" != "$PARENT_BEFORE" ]; then
  printf '%s\n' parent_changed
  exit 3
fi
if ! NOW=$(sha256sum -- "$MODULE" 2>/dev/null); then
  refuse hash_failed
fi
NOW=${NOW%% *}
if [ "$NOW" != "$ACTUAL" ]; then
  refuse module_hash
fi
set +e
HEAD_AFTER=$(git -C "$ROOT" rev-parse HEAD 2>/dev/null)
GIT_RC=$?
set -e
if [ "$GIT_RC" -ne 0 ]; then
  refuse git_failed
fi
if [ "$HEAD_AFTER" != "$HEAD" ]; then
  printf '%s\n' head_changed
  exit 3
fi
set +e
TREE_AFTER=$(git -C "$ROOT" rev-parse 'HEAD^{tree}' 2>/dev/null)
GIT_RC=$?
set -e
if [ "$GIT_RC" -ne 0 ]; then
  refuse git_failed
fi
if [ "$TREE_AFTER" != "$TREE" ]; then
  printf '%s\n' tree_changed
  exit 3
fi

py --list "$CACHE_COPY" outputs
OUT_LIST=$PY_OUT
VERDICT=stage_failed
if [ -s "$OUT_DIR/stage.log" ]; then
  VERDICT=$(tail -n 1 "$OUT_DIR/stage.log")
  VERDICT=${VERDICT%$'\r'}
fi
py --write-receipt \
  "$OUT_DIR/receipt.json" \
  "$OUT_DIR/inputs.json" \
  "$HEAD" \
  "$TREE" \
  "$ACTUAL" \
  "$STAGE_RC" \
  "$VERDICT" \
  "$STARTED" \
  "$ENDED" \
  "$REF_LIST" \
  "$COPY_LIST" \
  "$OUT_LIST"
exit "$STAGE_RC"
