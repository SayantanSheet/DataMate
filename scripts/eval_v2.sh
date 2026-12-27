#!/usr/bin/env bash
# The one run of the held-out set v2. Finished questions are kept: run it again to resume.
#   bash scripts/eval_v2.sh          then:  tail -f temp/eval_v2.log
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PATH="$ROOT/.conda/bin:$PATH" TMPDIR="$ROOT/temp/tmp"
mkdir -p "$TMPDIR"
cd "$ROOT/backend"
nohup setsid flock -n "$ROOT/temp/eval_v2.lock" \
  python -m evals run heldout-v2 --label v2-official --phase6 >> "$ROOT/temp/eval_v2.log" 2>&1 < /dev/null &
echo "Started (or already running). Watch: tail -f $ROOT/temp/eval_v2.log"
