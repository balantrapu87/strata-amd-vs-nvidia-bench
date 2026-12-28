#!/usr/bin/env bash
# Unified environment bootstrap for BOTH AMD (ai-pc Ubuntu) and NVIDIA (Google Colab L4).
# Installs/verifies:
#   1. Node.js >= 22.19 (uses existing NVM Node 22+ if present, else installs Node 22)
#   2. ffmpeg + Chromium shared libraries (root/Colab safe)
#   3. Strata latest (>= v0.2.38 for Meta Muse-Glimmer 1.5 support)
#   4. OpenCode CLI (`npm i -g opencode-ai`)
#   5. Pinned HyperFrames 0.10.80 inside starter/ + headless browser ensure + doctor check

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

activate_paths() {
  export PATH="$HOME/.local/bin:$HOME/.opencode/bin:$PATH"
  if [ -d "$HOME/.nvm/versions/node" ]; then
    local best_node
    best_node="$(ls -d "$HOME/.nvm/versions/node"/v2[2-9].* "$HOME/.nvm/versions/node"/v[3-9][0-9].* 2>/dev/null | sort -V | tail -n 1 || true)"
    if [ -n "$best_node" ] && [ -d "$best_node/bin" ]; then
      export PATH="$best_node/bin:$PATH"
    fi
  fi
  if command -v npm >/dev/null 2>&1; then
    local npm_bin
    npm_bin="$(npm prefix -g 2>/dev/null)/bin"
    if [ -d "$npm_bin" ]; then
      export PATH="$npm_bin:$PATH"
    fi
  fi
}

activate_paths

echo "==> [setup] Checking Node.js (>= 22.19 required by HyperFrames)..."
NEED_NODE=1
if command -v node >/dev/null 2>&1; then
  NODE_MAJOR="$(node -p 'process.versions.node.split(".")[0]')"
  NODE_MINOR="$(node -p 'process.versions.node.split(".")[1]')"
  if [ "$NODE_MAJOR" -gt 22 ] || { [ "$NODE_MAJOR" -eq 22 ] && [ "$NODE_MINOR" -ge 19 ]; }; then
    echo "    Found Node $(node -v) at $(command -v node)"
    NEED_NODE=0
  fi
fi

if [ "$NEED_NODE" -eq 1 ]; then
  if [ "$(id -u)" -eq 0 ]; then
    echo "    Installing Node.js 22.x via NodeSource (root/Colab)..."
    curl -fsSL https://deb.nodesource.com/setup_22.x | bash -
    apt-get install -y -qq nodejs
  else
    echo "ERROR: Node >= 22.19 not found on PATH and not running as root."
    echo "       Install Node 22 via nvm: nvm install 22 && nvm use 22"
    exit 1
  fi
  activate_paths
  echo "    Installed Node $(node -v)"
fi

echo "==> [setup] Checking ffmpeg & Chromium libraries..."
if ! command -v ffmpeg >/dev/null 2>&1; then
  if [ "$(id -u)" -eq 0 ]; then
    apt-get update -qq && apt-get install -y -qq ffmpeg
  else
    echo "ERROR: ffmpeg not found on PATH."
    exit 1
  fi
fi
echo "    ffmpeg: $(command -v ffmpeg)"

if [ "$(id -u)" -eq 0 ]; then
  echo "    Installing headless Chromium shared libraries (Colab root)..."
  apt-get update -qq
  apt-get install -y -qq libnss3 libatk-bridge2.0-0 libgbm1 libxkbcommon0 libgtk-3-0 fonts-noto-core || true
  apt-get install -y -qq libasound2t64 2>/dev/null || apt-get install -y -qq libasound2 || true
fi

echo "==> [setup] Checking Strata (>= 0.2.38 required for Muse-Glimmer 1.5)..."
NEED_STRATA=1
if command -v strata >/dev/null 2>&1; then
  CUR_VER="$(strata --version 2>&1 | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -n 1 || echo "0.0.0")"
  echo "    Current strata version: $CUR_VER"
  if python3 - "$CUR_VER" <<'PY'
import sys
cur = tuple(int(x) for x in sys.argv[1].split("."))
sys.exit(0 if cur >= (0, 2, 38) else 1)
PY
  then
    NEED_STRATA=0
  else
    echo "    Strata $CUR_VER < 0.2.38 -> upgrading to latest release..."
  fi
fi

if [ "$NEED_STRATA" -eq 1 ]; then
  TMP_INST="$(mktemp /tmp/strata-install.XXXXXX.sh)"
  curl -fsSL --connect-timeout 15 --max-time 120 \
    https://github.com/Niko1221/Strata/releases/latest/download/install.sh -o "$TMP_INST"
  sh "$TMP_INST"
  rm -f "$TMP_INST"
  activate_paths
fi
echo "    Strata ready: $(strata --version 2>&1 | head -n 1)"

echo "==> [setup] Checking OpenCode CLI (opencode-ai)..."
NEED_OPENCODE=1
if command -v opencode >/dev/null 2>&1; then
  OC_VER="$(opencode --version 2>&1 || true)"
  if ! echo "$OC_VER" | grep -qi "rune"; then
    echo "    Found OpenCode CLI: $OC_VER at $(command -v opencode)"
    NEED_OPENCODE=0
  else
    echo "    Found unrelated opencode-rune at $(command -v opencode); installing opencode-ai globally..."
  fi
fi

if [ "$NEED_OPENCODE" -eq 1 ]; then
  npm install -g --no-audit --no-fund opencode-ai
  activate_paths
fi
echo "    OpenCode ready: $(opencode --version 2>&1 | head -n 1) ($(command -v opencode))"

echo "==> [setup] Installing pinned HyperFrames 0.10.80 deps in starter/..."
cd "$REPO_ROOT/starter"
npm install --no-audit --no-fund
if [ "$(id -u)" -eq 0 ]; then
  export PUPPETEER_ARGS="--no-sandbox --disable-setuid-sandbox"
fi
npx hyperframes browser ensure || true
npx hyperframes doctor --json || true
echo "==> [setup] Environment ready!"
