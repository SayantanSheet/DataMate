# Source this file:  source scripts/activate.sh
# Activates the project-local conda env and keeps EVERY cache/download inside
# the project folder (on /workspace), never on the nearly full / partition.

DATAMATE_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export DATAMATE_ROOT

# Caches and downloads -> project folder (visible, deletable)
export CONDA_PKGS_DIRS="$DATAMATE_ROOT/.cache/conda-pkgs"
export PIP_CACHE_DIR="$DATAMATE_ROOT/.cache/pip"
export npm_config_cache="$DATAMATE_ROOT/.cache/npm"
export HF_HOME="$DATAMATE_ROOT/models/hf"
export HF_HUB_DISABLE_TELEMETRY=1
export NEXT_TELEMETRY_DISABLED=1
export XDG_CACHE_HOME="$DATAMATE_ROOT/.cache/xdg"
export XDG_DATA_HOME="$DATAMATE_ROOT/.cache/xdg-data"
# conda: don't register the env in ~/.conda/environments.txt (that file is on /)
export CONDA_REGISTER_ENVS=false
# Python tempfile temp files -> project temp/ (not /tmp on /)
export TMPDIR="$DATAMATE_ROOT/temp/tmp"
mkdir -p "$TMPDIR" "$HF_HOME" "$CONDA_PKGS_DIRS" "$PIP_CACHE_DIR" "$XDG_CACHE_HOME" "$XDG_DATA_HOME" "$npm_config_cache"

if [ -d "$DATAMATE_ROOT/.conda" ]; then
  # shellcheck disable=SC1091
  eval "$(conda shell.bash hook)"
  conda activate "$DATAMATE_ROOT/.conda"
else
  echo "DataMate: no env yet at $DATAMATE_ROOT/.conda (run: bash scripts/install.sh)"
fi
