#!/usr/bin/env bash
# Install text-to-speech backends for zapzup-edit into an isolated venv.
#
# Usage: setup_tts.sh [kokoro] [piper] [chatterbox] [all]
#   default: kokoro piper   (light, about 0.5 GB)
#   chatterbox              (CPU torch + Chatterbox Multilingual, several GB)
#
# Location: ${ZAPZUP_TTS_HOME:-~/.local/share/zapzup-edit}/{venv,models}
# Safe to re-run: finished downloads are kept, partial ones are resumed.
set -euo pipefail

HOME_DIR="${ZAPZUP_TTS_HOME:-$HOME/.local/share/zapzup-edit}"
VENV="$HOME_DIR/venv"
MODELS="$HOME_DIR/models"
KOKORO_URL="https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"
PIPER_URL="https://huggingface.co/rhasspy/piper-voices/resolve/main"
TORCH_CPU_INDEX="https://download.pytorch.org/whl/cpu"

usage() {
  sed -n '2,9p' "$0" | sed 's/^# \{0,1\}//'
}

want_kokoro=0 want_piper=0 want_chatterbox=0
if [ "$#" -eq 0 ]; then
  want_kokoro=1 want_piper=1
fi
for arg in "$@"; do
  case "$arg" in
    kokoro) want_kokoro=1 ;;
    piper) want_piper=1 ;;
    chatterbox) want_chatterbox=1 ;;
    all) want_kokoro=1 want_piper=1 want_chatterbox=1 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "setup_tts: unknown backend '$arg'" >&2; usage >&2; exit 2 ;;
  esac
done

UV="$HOME/.local/bin/uv"
[ -x "$UV" ] || UV="$(command -v uv || true)"
if [ -z "$UV" ]; then
  echo "setup_tts: 'uv' is required: curl -LsSf https://astral.sh/uv/install.sh | sh" >&2
  exit 2
fi
command -v curl >/dev/null || { echo "setup_tts: curl is required" >&2; exit 2; }

mkdir -p "$MODELS/kokoro" "$MODELS/piper"
if [ -x "$VENV/bin/python" ]; then
  echo "== reusing venv $VENV"
else
  echo "== creating venv $VENV (Python 3.12)"
  "$UV" venv --python 3.12 "$VENV"
fi
pip_install() { "$UV" pip install --python "$VENV/bin/python" "$@"; }

# Download to a .part file and rename only when complete, so an interrupted run
# never leaves a truncated model that later looks finished.
download() {
  local url="$1" dest="$2"
  if [ -s "$dest" ]; then
    echo "   ok      $(basename "$dest")"
    return
  fi
  echo "   fetch   $(basename "$dest")"
  curl -fL --retry 5 --retry-delay 3 -C - -o "$dest.part" "$url"
  mv "$dest.part" "$dest"
}

if [ "$want_kokoro" = 1 ]; then
  echo "== kokoro"
  pip_install kokoro-onnx soundfile
  download "$KOKORO_URL/kokoro-v1.0.onnx" "$MODELS/kokoro/kokoro-v1.0.onnx"
  download "$KOKORO_URL/voices-v1.0.bin" "$MODELS/kokoro/voices-v1.0.bin"
fi

if [ "$want_piper" = 1 ]; then
  echo "== piper"
  pip_install piper-tts
  for spec in "tr/tr_TR/dfki/medium/tr_TR-dfki-medium" \
              "en/en_US/lessac/medium/en_US-lessac-medium"; do
    name="$(basename "$spec")"
    download "$PIPER_URL/$spec.onnx" "$MODELS/piper/$name.onnx"
    download "$PIPER_URL/$spec.onnx.json" "$MODELS/piper/$name.onnx.json"
  done
fi

if [ "$want_chatterbox" = 1 ]; then
  echo "== chatterbox (CPU torch; model weights download on first use)"
  # Take torch from the CPU index so pip never pulls multi-GB CUDA wheels.
  pip_install --index-url "$TORCH_CPU_INDEX" torch torchaudio
  pip_install --extra-index-url "$TORCH_CPU_INDEX" --index-strategy unsafe-best-match \
    chatterbox-tts
fi

echo "== done: $HOME_DIR"
du -sh "$VENV" "$MODELS" 2>/dev/null || true
