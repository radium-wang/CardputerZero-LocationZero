#!/bin/sh
# Load the same LCD renderer with a simulated phone on Apple Silicon.
set -eu
PATH="${PATH:-/usr/bin:/bin}:/opt/homebrew/bin:/usr/local/bin"
export PATH
base=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
app=${LZ_EMULATOR_APP:-"$HOME/Library/Caches/cardputerzero-ds5-ui/M5CardputerZero Emulator.app"}
if [ ! -x "$app/Contents/MacOS/cardputer-emu" ]; then
    echo 'Set LZ_EMULATOR_APP to M5CardputerZero Emulator.app. See README.md.'
    exit 1
fi
export LZ_SCRIPT="$base/demo.py" LZ_PYTHON="$(command -v python3)" PYTHONDONTWRITEBYTECODE=1
if ! "$LZ_PYTHON" -c 'import PIL.Image' 2>/dev/null; then
    export PYTHONPATH="$base/../../CardputerZero-DS5Bridge/build/python"
    "$LZ_PYTHON" -c 'import PIL.Image' || { echo 'Install Pillow. See README.md.'; exit 1; }
fi
out="$base/../build"
mkdir -p "$out"
clang++ -std=c++17 -O2 -Wall -Wextra -dynamiclib -undefined dynamic_lookup \
    -I"$(brew --prefix sdl2)/include" "$base/display.cpp" -o "$out/locationzero.dylib"
case "${1-}" in
    --build) exit 0 ;;
    --test) export LZ_TEST=1 SDL_RENDER_DRIVER=software ;;
    "") ;;
    *) exit 2 ;;
esac
exec "$app/Contents/MacOS/cardputer-emu" "$out/locationzero.dylib"
