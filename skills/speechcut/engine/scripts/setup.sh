#!/usr/bin/env bash
# 检查系统里的工具，下载模型和乐器录音。仓库里不带这些文件，都从各自的官方发布页下，下完核对校验和。
#
#   bash setup.sh                 全装
#   bash setup.sh --no-cover      不要封面抠图模型（省 26 MB）
#   bash setup.sh --no-music      不要乐器录音（省 187 MB）
#   bash setup.sh --no-translation  不装本地英译模型，双语由助手写
#   bash setup.sh --sensevoice    多装一个听写模型，用来对照（多 230 MB）
#
# 默认放在 ~/.cache/forecast-speechcut/v1/models-cache。要换地方，先设环境变量 KOUBOU_HOME。
set -euo pipefail
export ORT_DISABLE_TELEMETRY=1 # onnxruntime 默认会往微软发使用统计，关掉

cover=1 music=1 sensevoice=0 translation=1
for arg in "$@"; do
  case "$arg" in
    --no-cover) cover=0 ;;
    --no-music) music=0 ;;
    --no-translation) translation=0 ;;
    --sensevoice) sensevoice=1 ;;
    *) sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'; exit 1 ;;
  esac
done

home="${KOUBOU_HOME:-$HOME/.cache/forecast-speechcut/v1/models-cache}"
models="$home/models"
mkdir -p "$models"

# ---- 系统里要有的 ----
missing=""
for tool in python3 ffmpeg ffprobe git curl tar bzip2; do
  command -v "$tool" >/dev/null || missing="$missing $tool"
done
[ -z "$missing" ] || { echo "系统里缺：${missing}。Ubuntu、Debian 上：sudo apt-get install ffmpeg fontconfig git curl bzip2"; exit 1; }
filters="$(ffmpeg -hide_banner -filters 2>/dev/null)" encoders="$(ffmpeg -hide_banner -encoders 2>/dev/null)"
[[ "$filters" == *" ass "* ]] || { echo "这个 ffmpeg 没带 libass，烧不了字幕，换一个带的。"; exit 1; }
[[ "$encoders" == *libx264* ]] || { echo "这个 ffmpeg 没带 libx264，换一个带的。"; exit 1; }
if [ ! -f /System/Library/Fonts/PingFang.ttc ]; then
for weight in Bold Black; do
  [[ "$(fc-match -f '%{family}|%{style}' "Noto Sans CJK SC:style=$weight")" == *"Noto Sans CJK SC"*"|"*"$weight"* ]] ||
    { echo "没装字体 Noto Sans CJK SC 的 $weight 粗细。Ubuntu、Debian 上装 fonts-noto-cjk 和 fonts-noto-cjk-extra。"; exit 1; }
done
fi

digest() { if command -v sha256sum >/dev/null; then sha256sum "$1"; else shasum -a 256 "$1"; fi | cut -d' ' -f1; }

verify() { # 文件 校验和
  [ "$(digest "$1")" = "$2" ] || { echo "Checksum mismatch, kept for review: $1"; exit 1; }
}

fetch() { # 地址 文件 校验和
  [ -f "$2" ] || { echo "下载 $(basename "$2")"; curl -fL --retry 3 --connect-timeout 20 --speed-time 60 --speed-limit 256 -sS -o "$2.part" "$1"; verify "$2.part" "$3"; mv "$2.part" "$2"; }
  verify "$2" "$3"
}

speech_model() { # 名字 模型校验和
  local url="https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/$1.tar.bz2"
  if [ ! -f "$models/$1/model.int8.onnx" ] || [ ! -f "$models/$1/tokens.txt" ]; then
    echo "下载 $1"
    curl -fL --retry 3 -sS -o "$models/$1.tar.bz2" "$url"
    # Extract only two regular files. Never unpack arbitrary archive members into the cache.
    python3 -I - "$models" "$1" "$2" "$3" <<'PYTHON'
from pathlib import Path
import hashlib, tarfile, sys
root=Path(sys.argv[1])
name=sys.argv[2]
folder=root/name
folder.mkdir(exist_ok=True)
with tarfile.open(root/(name+'.tar.bz2'),'r|bz2') as tf:
    want={'model.int8.onnx':sys.argv[3], 'tokens.txt':sys.argv[4]}
    for m in tf:
        key=Path(m.name).name
        if key not in want or not m.isfile() or m.size>480000000: continue
        data=tf.extractfile(m).read()
        if hashlib.sha256(data).hexdigest()!=want.pop(key):sys.exit("Bad checksum: "+key)
        temp=folder/(key+'.part')
        temp.write_bytes(data)
        temp.replace(folder/key)
        if not want: break
    if want: sys.exit("Invalid model archive")
PYTHON
    rm "$models/$1.tar.bz2"
  fi
  verify "$models/$1/model.int8.onnx" "$2"
  verify "$models/$1/tokens.txt" "$3"
}

# ---- 降噪、听写 ----
release="https://github.com/Rikorose/DeepFilterNet/releases/download/v0.5.6/deep-filter-0.5.6"
case "$(uname -s)-$(uname -m)" in
  Linux-x86_64) build=x86_64-unknown-linux-musl sum=70775e251eee44c0f2451a1e833326cf8bcbbe304d3e7cd12851e6fce72ef7da ;;
  Linux-aarch64) build=aarch64-unknown-linux-gnu sum=14e02a1c0028f3ca0bdf83b62b3336e56ba0556894ef295a95e8573f06557166 ;;
  Darwin-arm64) build=aarch64-apple-darwin sum=4601e7f4e4c03e59a4c5b5000216ef3add3e808799cfccd95e14e83ea4611081 ;;
  Darwin-x86_64) build=x86_64-apple-darwin sum=d3be84003acb7c23e738ad7f70a158ec779a8d233a82e7fa3e717d112eb5b50f ;;
  *) echo "DeepFilterNet 没有给 $(uname -s) $(uname -m) 的现成程序，降噪要自己想办法。"; exit 1 ;;
esac
fetch "$release-$build" "$models/deep-filter" "$sum"
chmod +x "$models/deep-filter"
fetch https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx \
  "$models/silero_vad.onnx" 9e2449e1087496d8d4caba907f23e0bd3f78d91fa552479bb9c23ac09cbb1fd6
speech_model sherpa-onnx-paraformer-zh-2023-09-14 f36a0433bcf096bd6d6f11b80a3ac8bed110bdca632fe0d731df8d1a84475945 59aba8873a2ed1e122c25fee421e25f283b63290efbde85c1f01a853d83cb6e6
if [ "$sensevoice" = 1 ]; then
  speech_model sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17 c71f0ce00bec95b07744e116345e33d8cbbe08cef896382cf907bf4b51a2cd51 f449eb28dc567533d7fa59be34e2abca8784f771850c78a47fb731a31429a1dc
fi

# Qwen3-4B-Instruct-2507, Apache-2.0. CPU inference on a verified llama.cpp release.
if [ "$translation" = 1 ]; then
  mt="$models/local-english"
  mkdir -p "$mt"
  case "$(uname -s)-$(uname -m)" in
    Darwin-arm64) platform=macos-arm64 sum=305fa2edb2eca4504d8bd1a058cea592e14ecf080cbdf0875b863e2cea61098e ;;
    Linux-aarch64) platform=ubuntu-arm64 sum=e98518add6a40cbe9bc1cf700ad19095bb77ef41fe2567b1e76380e402a1517f ;;
    Linux-x86_64) platform=ubuntu-x64 sum=f7314b66fe1cdc0493b0fdd0eaac72dabca5226d16e442d544f969579c786de4 ;;
    *) echo "Use --no-translation on this system and have the assistant write second.txt."; exit 1 ;;
  esac
  url="https://github.com/ggml-org/llama.cpp/releases/download/b13738/llama-b13738-bin-$platform.tar.gz"
  fetch "$url" "$mt/runtime-b13738-$platform.tgz" "$sum"
  python3 -I - "$mt" "$platform" <<'PYTHON'
import os, re, subprocess, sys, tarfile, tempfile
from pathlib import Path
root, system = Path(sys.argv[1]), sys.argv[2]
with tempfile.TemporaryDirectory(dir=root) as temp:
    with tarfile.open(root / f"runtime-b13738-{system}.tgz", "r:gz") as archive:
        # Extract the completion app, its libraries and license, never the server or other tools.
        pattern = r"(?:LICENSE.*|llama-completion|lib(?:ggml[^/]*|llama(?:-common|-completion-impl)?|mtmd)(?:\.[0-9]+)*\.(?:dylib|so(?:\.[0-9]+)*))"
        files = [m for m in archive if re.fullmatch(pattern, Path(m.name).name)]
        archive.extractall(temp, members=files, filter="data")
    exes = list(Path(temp).rglob("llama-completion"))
    if len(exes) != 1:
        sys.exit("Unexpected llama.cpp release layout")
    exe = exes[0]
    subprocess.run([exe,"--version"], stdin=subprocess.DEVNULL, check=True)
    dest = root / "b13738"
    dest.mkdir(exist_ok=True)
    for item in exe.parent.iterdir():
        os.replace(item,dest/item.name)
PYTHON
  echo "Local English subtitles use a 2.50 GB download. Use --no-translation for assistant translation."
  fetch https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/resolve/a06e946bb6b655725eafa393f4a9745d460374c9/Qwen3-4B-Instruct-2507-Q4_K_M.gguf \
    "$mt/Qwen3-4B-Instruct-2507-Q4_K_M.gguf" 3605803b982cb64aead44f6c1b2ae36e3acdb41d8e46c8a94c6533bc4c67e597
fi

# ---- 封面抠图 ----
if [ "$cover" = 1 ]; then
  # MODNet, ZHKKKe/MODNet and the Xenova ONNX conversion are Apache-2.0.
  fetch https://huggingface.co/Xenova/modnet/resolve/fa2fa546052fba4c08921230a26cc69a333fca12/onnx/model.onnx \
    "$models/modnet.onnx" 07c308cf0fc7e6e8b2065a12ed7fc07e1de8febb7dc7839d7b7f15dd66584df9
fi

# ---- 乐器录音：只取用得上的 129 个文件，固定在一个版本上 ----
recordings() { find "$home/vsco" -name '*.wav' 2>/dev/null | wc -l | tr -d ' '; }
if [ "$music" = 1 ] && [ "$(recordings)" != 129 ]; then
  echo "下载乐器录音 VSCO 2 CE"
  if [ -e "$home/vsco" ]; then echo "Incomplete vsco cache. Choose a fresh KOUBOU_HOME."; exit 1; fi
  temp=$(mktemp -d "$home/samples.XXXXXXXX")
  git init -q "$temp"
  (
    cd "$temp"
    git remote add origin https://github.com/sgossner/VSCO-2-CE
    git config remote.origin.promisor true
    git config remote.origin.partialclonefilter blob:none
    git sparse-checkout set --no-cone --stdin <<'LIST'
/LICENSE
/Keys/Upright Nr1/*_mf_RR1.wav
/Keys/Upright Nr1/*_pp_RR1.wav
/Strings/Cello Section/susvib/*_v1_1.wav
/Strings/Cello Section/pizzT/*_v1_RR1.wav
/Strings/Violin Section/susVib/*_v1.wav
/Strings/Violin Section/Pizz/*_v1_rr1.wav
/Strings/Viola Section/susvib/*_v1_1.wav
/Strings/Solo Contrabass/SusVib/*_v1_rr1.wav
/Strings/Harp/*_mf.wav
/Percussion/Glock/*.wav
/Percussion/BDrumNewhit_v1_rr1_Sum.wav
/Percussion/BDrumNewhit_v2_rr1_Sum.wav
/Percussion/BDrumNewhit_v3_rr1_Sum.wav
LIST
    git fetch -q --depth 1 --filter=blob:none origin 52ceb8232052f43e60090dbdccc6eff7d0252ac2
    git checkout -q FETCH_HEAD
    # Retain provenance
  )
  mv "$temp" "$home/vsco"
  [ "$(recordings)" = 129 ] || { echo "乐器录音没下全，再跑一次。"; exit 1; }
fi

# ---- Python 包 ----
python3 - <<'PY' || { echo "Python 包没装全：python3 -m pip install -r requirements.txt"; exit 1; }
import cv2, numpy, onnxruntime, PIL, pypinyin, scipy, sherpa_onnx, soundfile  # noqa
PY

echo "都齐了，放在 $home"
