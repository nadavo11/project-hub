#!/usr/bin/env bash
# Lazy, isolated toolchain for the visual-communication skill. Idempotent; installs nothing into project envs.
#   bash setup.sh            core: venv (matplotlib, numpy, scipy, pillow, playwright+chromium), mathjax-full, Inter
#   bash setup.sh --manim    also Manim 0.19.1 in a separate micromamba env (~1 GB, optional)
# Needs: python3 + uv or venv, node + npm, ffmpeg (system). No GPU, no root.
set -euo pipefail
ROOT="${PROJECTHUB_VISUAL:-$HOME/.cache/projecthub-visual}"
mkdir -p "$ROOT/tmp" "$ROOT/node"
export TMPDIR="$ROOT/tmp"

if [ ! -x "$ROOT/venv/bin/python" ]; then
  if command -v uv >/dev/null; then uv venv -q "$ROOT/venv"; else python3 -m venv "$ROOT/venv"; fi
fi
PY="$ROOT/venv/bin/python"
if ! "$PY" -c "import matplotlib, numpy, scipy, PIL, playwright" 2>/dev/null; then
  PKGS="matplotlib==3.10.9 numpy==2.2.6 scipy==1.16.3 pillow==13.0.0 playwright==1.64.1"
  if command -v uv >/dev/null; then uv pip install -q --python "$PY" $PKGS; else "$PY" -m pip install -q $PKGS; fi
fi
"$PY" -m playwright install chromium >/dev/null

if [ ! -d "$ROOT/node/node_modules/mathjax-full" ]; then
  (cd "$ROOT/node" && { [ -f package.json ] || npm init -y >/dev/null; } && npm install --silent mathjax-full@3.2.2)
fi

FONTS="$HOME/.local/share/fonts/inter"
if [ ! -f "$FONTS/Inter-Regular.ttf" ]; then
  mkdir -p "$FONTS"
  curl -fsSL -o "$ROOT/tmp/inter.zip" https://github.com/rsms/inter/releases/download/v4.1/Inter-4.1.zip
  "$PY" - "$ROOT/tmp/inter.zip" "$FONTS" <<'PYEOF'
import sys, zipfile
z = zipfile.ZipFile(sys.argv[1])
for n in z.namelist():
    base = n.rsplit("/", 1)[-1]
    if n.startswith("extras/ttf/") and base in {"Inter-Regular.ttf", "Inter-Medium.ttf", "Inter-SemiBold.ttf",
                                                "Inter-Bold.ttf", "Inter-Italic.ttf"} or base == "LICENSE.txt":
        open(f"{sys.argv[2]}/{base}", "wb").write(z.read(n))
PYEOF
  rm -f "$ROOT/tmp/inter.zip"; fc-cache -f "$FONTS" >/dev/null 2>&1 || true
fi

if [ "${1:-}" = "--manim" ] && [ ! -x "$ROOT/manim-env/bin/manim" ]; then
  mkdir -p "$ROOT/bin"
  [ -x "$ROOT/bin/micromamba" ] || curl -fsSL https://micro.mamba.pm/api/micromamba/linux-64/latest | tar -xj -C "$ROOT" bin/micromamba
  MAMBA_ROOT_PREFIX="$ROOT/mamba" "$ROOT/bin/micromamba" create -y -q -p "$ROOT/manim-env" -c conda-forge python=3.12 manim=0.19.1
  MAMBA_ROOT_PREFIX="$ROOT/mamba" "$ROOT/bin/micromamba" clean -a -y -q
fi

command -v ffmpeg >/dev/null || echo "WARNING: ffmpeg not found; animations (MP4/GIF) need it" >&2
echo "visual-communication toolchain ready: $PY"
