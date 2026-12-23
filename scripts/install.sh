#!/usr/bin/env bash
# Guarded install of the project-local env. Run:  bash scripts/install.sh
# - every cache/temp path is redirected into the project BEFORE conda/pip run
# - prints free space on / and /workspace before and after
# - a watchdog kills the install if / drops below ROOT_MIN_MB (default 1024)
set -euo pipefail
ROOT_MIN_MB="${ROOT_MIN_MB:-1024}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck disable=SC1091
source "$HERE/scripts/activate.sh" >/dev/null || true

for v in CONDA_PKGS_DIRS PIP_CACHE_DIR TMPDIR HF_HOME XDG_CACHE_HOME XDG_DATA_HOME npm_config_cache; do
  case "${!v}" in "$HERE"/*) echo "  $v=${!v}";; *) echo "ABORT: $v points outside the project"; exit 1;; esac
done

free_mb() { df -Pm "$1" | awk 'NR==2{print $4}'; }
show() { echo "== free space ($1): /=$(free_mb /) MB  /workspace=$(free_mb /workspace) MB"; }
check_root() {
  if [ "$(free_mb /)" -lt "$ROOT_MIN_MB" ]; then echo "ABORT: / below ${ROOT_MIN_MB} MB"; exit 1; fi
}

show before
check_root

# watchdog: kill the whole install if / gets too low
( while sleep 2; do
    if [ "$(free_mb /)" -lt "$ROOT_MIN_MB" ]; then
      echo "WATCHDOG: / below ${ROOT_MIN_MB} MB, stopping install" >&2
      kill -TERM 0; exit 1
    fi
  done ) &
WATCH=$!
trap 'kill $WATCH 2>/dev/null || true' EXIT

export CONDA_REMOTE_MAX_RETRIES=6 CONDA_REMOTE_BACKOFF_FACTOR=2
if [ ! -x "$HERE/.conda/bin/python" ]; then
  rm -rf "$HERE/.conda"   # a half-created env from an interrupted run
  conda create -y -p "$HERE/.conda" -c conda-forge --override-channels python=3.12
fi
check_root
# shellcheck disable=SC1091
source "$HERE/scripts/activate.sh"
pip install --no-cache-dir -r "$HERE/backend/requirements.txt"
pip install --no-cache-dir --no-deps -e "$HERE/backend"
check_root
show after
du -sh "$HERE/.conda" "$HERE/.cache" 2>/dev/null || true
