#!/usr/bin/env bash
set -eu
export LC_ALL=C PYTHONUTF8=1 PIP_DISABLE_PIP_VERSION_CHECK=1
ROOT="$(cd "$(dirname "$0")" && pwd)"
export SPEECHCUT_HOME="${SPEECHCUT_HOME:-$HOME/.cache/forecast-speechcut/v1}"
case "$SPEECHCUT_HOME" in /*) ;; *) echo "SPEECHCUT_HOME must be an absolute path"; exit 1 ;; esac
export KOUBOU_HOME="$SPEECHCUT_HOME/models-cache"
for arg in "$@"; do
  case "$arg" in
    --no-cover|--no-music|--no-translation|--sensevoice) ;;
    -h|--help) echo "bash setup.sh [--no-cover] [--no-music] [--no-translation] [--sensevoice]"; exit 0 ;;
    *) echo "Unsupported setup option: $arg"; exit 1 ;;
  esac
done
for tool in ffmpeg ffprobe c++ git curl tar bzip2; do
  command -v "$tool" >/dev/null || { echo "Missing: $tool"; exit 1; }
done
py=${PYTHON:-}
if [ -z "$py" ]; then
  for candidate in python3.12 python3.13 python3.14 python3; do
    if command -v "$candidate" >/dev/null; then py="$candidate"; break; fi
  done
fi
[ -n "$py" ] || { echo "Install Python 3.12 first"; exit 1; }
"$py" -c 'import sys; assert (3,12)<=sys.version_info[:2]<=(3,14), "Use Python 3.12–3.14"'
"$py" -m venv "$SPEECHCUT_HOME/venv"
source "$SPEECHCUT_HOME/venv/bin/activate"
python -m pip install --only-binary=:all: -r "$ROOT/requirements.txt"
if [ ! -e "$VIRTUAL_ENV/bin/ffmpeg" ] && { [ "$(uname)" = Darwin ] || ! ffmpeg -hide_banner -filters 2>/dev/null | grep ' ass ' >/dev/null || ! ffmpeg -hide_banner -filters 2>/dev/null | grep ' zscale ' >/dev/null; }; then
  ln -s "$(python -c 'import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())')" "$VIRTUAL_ENV/bin/ffmpeg"
fi
bash "$ROOT/engine/scripts/setup.sh" "$@"
