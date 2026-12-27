#!/usr/bin/env bash
set -eu
ROOT="$(cd "$(dirname "$0")" && pwd)"
export SPEECHCUT_HOME="${SPEECHCUT_HOME:-$HOME/.cache/forecast-speechcut/v1}"
case "$SPEECHCUT_HOME" in /*) ;; *) echo "SPEECHCUT_HOME must be an absolute path"; exit 1 ;; esac
export KOUBOU_HOME="$SPEECHCUT_HOME/models-cache" PYTHONDONTWRITEBYTECODE=1 ORT_DISABLE_TELEMETRY=1
[ -f "$SPEECHCUT_HOME/venv/bin/activate" ] || { echo "Run bash $ROOT/setup.sh first"; exit 1; }
source "$SPEECHCUT_HOME/venv/bin/activate"
exec python -B -I "$ROOT/scripts/studio.py" "$@"
