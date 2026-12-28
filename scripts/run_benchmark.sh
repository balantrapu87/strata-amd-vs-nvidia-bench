#!/usr/bin/env bash
# Unified single-command benchmark runner for BOTH AMD R9700 (ai-pc) and NVIDIA L4 (Colab).
#
# Usage:
#   ./scripts/run_benchmark.sh --label amd-r9700
#   ./scripts/run_benchmark.sh --label nvidia-colab-l4
#
# Optional env overrides (keep identical on both rigs for fair apples-to-apples runs):
#   STRATA_FAMILY=glimmer
#   STRATA_MODEL=UD-Q4_K_XL
#   STRATA_CTX=64k
#   STRATA_KV=int8
#   STRATA_PORT=8080
#   PROXY_PORT=8081

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LABEL="run"
SKIP_SETUP=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --label)
      LABEL="${2:?missing value for --label}"
      shift 2
      ;;
    --skip-setup)
      SKIP_SETUP=1
      shift
      ;;
    *)
      echo "Unknown flag: $1" >&2
      exit 1
      ;;
  esac
done

STRATA_FAMILY="${STRATA_FAMILY:-glimmer}"
STRATA_MODEL="${STRATA_MODEL:-UD-Q4_K_XL}"
STRATA_CTX="${STRATA_CTX:-64k}"
STRATA_KV="${STRATA_KV:-int8}"
STRATA_PORT="${STRATA_PORT:-8080}"
PROXY_PORT="${PROXY_PORT:-8081}"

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

if [ "$(id -u)" -eq 0 ]; then
  export PUPPETEER_ARGS="--no-sandbox --disable-setuid-sandbox"
fi

RUN_TS="$(date -u +%Y%m%d-%H%M%S)"
RUN_ID="${RUN_TS}-${LABEL}"
OUT_DIR="$REPO_ROOT/results/$RUN_ID"
WORK_DIR="$REPO_ROOT/runs/$RUN_ID/workspace"
mkdir -p "$OUT_DIR/frames" "$WORK_DIR"

now_utc() { date -u +"%Y-%m-%dT%H:%M:%S.%3NZ"; }
now_epoch() { python3 -c 'import time; print(f"{time.time():.3f}")'; }
elapsed_s() { python3 -c "print(round(float('$2') - float('$1'), 3))"; }

PROXY_PID=""
TELEM_PID=""
cleanup() {
  if [ -n "$TELEM_PID" ] && kill -0 "$TELEM_PID" 2>/dev/null; then
    kill -TERM "$TELEM_PID" 2>/dev/null || true
    wait "$TELEM_PID" 2>/dev/null || true
  fi
  if [ -n "$PROXY_PID" ] && kill -0 "$PROXY_PID" 2>/dev/null; then
    kill -TERM "$PROXY_PID" 2>/dev/null || true
    wait "$PROXY_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT

RUN_START_UTC="$(now_utc)"
RUN_START_EP="$(now_epoch)"

echo "========================================================================"
echo "  STRATA BENCHMARK :: $RUN_ID"
echo "  Start (UTC): $RUN_START_UTC | Host: $(hostname)"
echo "  Model: --family $STRATA_FAMILY --model $STRATA_MODEL --context $STRATA_CTX --kv $STRATA_KV"
echo "========================================================================"

# ----------------------------------------------------------------------------
# PHASE 1: Environment Setup
# ----------------------------------------------------------------------------
P1_START_UTC="$(now_utc)"
P1_START_EP="$(now_epoch)"
if [ "$SKIP_SETUP" -eq 0 ]; then
  bash "$REPO_ROOT/scripts/setup_env.sh" 2>&1 | python3 "$REPO_ROOT/scripts/ts_tee.py" --log "$OUT_DIR/phase1_setup.log"
else
  echo "Skipping Phase 1 (--skip-setup)"
fi
activate_paths
P1_END_UTC="$(now_utc)"
P1_END_EP="$(now_epoch)"
P1_DUR="$(elapsed_s "$P1_START_EP" "$P1_END_EP")"

# Detect if Muse-Glimmer weights were already cached on disk before Strata launch
WEIGHTS_CACHED="false"
if find "${XDG_DATA_HOME:-$HOME/.local/share}/strata" "$HOME/workspace/code/Strata-data" 2>/dev/null | grep -qi "Muse-Glimmer-1.5-30B-${STRATA_MODEL}"; then
  WEIGHTS_CACHED="true"
fi
echo "==> Weights already cached before Phase 2: $WEIGHTS_CACHED"

# ----------------------------------------------------------------------------
# PHASE 2: Launch Strata Server (Download / Engine Fetch / Cold Load -> Ready)
# ----------------------------------------------------------------------------
P2_START_UTC="$(now_utc)"
P2_START_EP="$(now_epoch)"
echo "==> [Phase 2] Launching Strata ($STRATA_FAMILY / $STRATA_MODEL / ctx=$STRATA_CTX / kv=$STRATA_KV)..."

strata launch \
  --family "$STRATA_FAMILY" \
  --model "$STRATA_MODEL" \
  --context "$STRATA_CTX" \
  --kv "$STRATA_KV" \
  --vision off \
  --parallel 1 \
  --port "$STRATA_PORT" \
  --restart \
  --yes \
  --no-tui 2>&1 | python3 "$REPO_ROOT/scripts/ts_tee.py" --log "$OUT_DIR/phase2_strata_launch.log"

echo "==> Waiting for Strata HTTP API on http://127.0.0.1:${STRATA_PORT}/v1/models ..."
READY=0
for i in $(seq 1 300); do
  if curl -fsS "http://127.0.0.1:${STRATA_PORT}/v1/models" > "$OUT_DIR/strata_models.json" 2>/dev/null; then
    READY=1
    break
  fi
  if [ $((i % 5)) -eq 0 ]; then
    echo "    ... still loading Strata ($((i * 2))s elapsed)"
  fi
  sleep 2
done
if [ "$READY" -ne 1 ]; then
  echo "ERROR: Strata did not become ready on port $STRATA_PORT within 600s." >&2
  exit 1
fi
strata status 2>&1 | tee "$OUT_DIR/strata_status_before.txt" || true

P2_END_UTC="$(now_utc)"
P2_END_EP="$(now_epoch)"
P2_DUR="$(elapsed_s "$P2_START_EP" "$P2_END_EP")"

# ----------------------------------------------------------------------------
# PHASE 3: Start Proxy Logger + Connect OpenCode + Verified Smoke Check
# ----------------------------------------------------------------------------
P3_START_UTC="$(now_utc)"
P3_START_EP="$(now_epoch)"
echo "==> [Phase 3] Starting transparent proxy logger (:${PROXY_PORT} -> :${STRATA_PORT})..."

python3 "$REPO_ROOT/scripts/strata_proxy_logger.py" \
  --listen-port "$PROXY_PORT" \
  --upstream "http://127.0.0.1:${STRATA_PORT}" \
  --log "$OUT_DIR/turns.jsonl" &
PROXY_PID=$!

for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:${PROXY_PORT}/_bench/health" >/dev/null 2>&1; then
    break
  fi
  sleep 0.2
done

echo "==> Connecting OpenCode via strata connect..."
strata connect opencode --write --yes \
  2>&1 | tee "$OUT_DIR/strata_connect_write.log"

# Patch ~/.config/opencode/opencode.json to route through local proxy (:8081 -> :8080)
# and ensure non-interactive permission="allow", then mirror into workspace.
python3 - "$HOME/.config/opencode/opencode.json" "$WORK_DIR/opencode.json" "$PROXY_PORT" <<'PY'
import json, sys
from pathlib import Path

global_cfg = Path(sys.argv[1])
work_cfg = Path(sys.argv[2])
proxy_port = sys.argv[3]

cfg = json.loads(global_cfg.read_text(encoding="utf-8"))
cfg["permission"] = "allow"
prov = cfg.get("provider", {}).get("strata", {})
if isinstance(prov, dict):
    opts = prov.setdefault("options", {})
    opts["baseURL"] = f"http://127.0.0.1:{proxy_port}/v1"

text = json.dumps(cfg, indent=2) + "\n"
global_cfg.write_text(text, encoding="utf-8")
work_cfg.write_text(text, encoding="utf-8")
PY

echo "==> Verifying proxy forwarding + built-in Strata OpenCode prompt/tool smoke check..."
curl -fsS "http://127.0.0.1:${PROXY_PORT}/v1/models" > "$OUT_DIR/proxy_models.json"
strata connect opencode --check --output json \
  > "$OUT_DIR/strata_connect_check.json" || true
cat "$OUT_DIR/strata_connect_check.json"

P3_END_UTC="$(now_utc)"
P3_END_EP="$(now_epoch)"
P3_DUR="$(elapsed_s "$P3_START_EP" "$P3_END_EP")"

# ----------------------------------------------------------------------------
# PHASE 4: HEAD-TO-HEAD CODING AGENT RACE (OpenCode + HyperFrames)
# ----------------------------------------------------------------------------
echo "==> [Phase 4] Preparing fresh empty HyperFrames starter workspace..."
cp -a "$REPO_ROOT/starter/." "$WORK_DIR/"
rm -rf "$WORK_DIR/node_modules"
ln -s "$REPO_ROOT/starter/node_modules" "$WORK_DIR/node_modules"
cp "$REPO_ROOT/SHORT_SCRIPT.md" "$WORK_DIR/SHORT_SCRIPT.md"
cp "$REPO_ROOT/PROMPT.md" "$WORK_DIR/PROMPT.md"

# Reset proxy turn log so turns.jsonl captures ONLY Phase 4 agent turns
curl -fsS -X POST "http://127.0.0.1:${PROXY_PORT}/_bench/reset" >/dev/null

# Start 250ms hardware telemetry poller locked to Phase 4
python3 "$REPO_ROOT/scripts/telemetry_sampler.py" \
  --out "$OUT_DIR/gpu_telemetry.jsonl" \
  --summary "$OUT_DIR/gpu_summary.json" \
  --interval-ms 250 &
TELEM_PID=$!

P4_START_UTC="$(now_utc)"
P4_START_EP="$(now_epoch)"
echo "========================================================================"
echo "  RACE START (UTC): $P4_START_UTC"
echo "  Workspace: $WORK_DIR"
echo "========================================================================"

AGENT_EXIT=0
(
  cd "$WORK_DIR"
  PROMPT_TEXT="$(cat PROMPT.md)"
  opencode run "$PROMPT_TEXT" < /dev/null
) 2>&1 | python3 "$REPO_ROOT/scripts/ts_tee.py" --log "$OUT_DIR/agent_console.log" || AGENT_EXIT=$?

P4_END_UTC="$(now_utc)"
P4_END_EP="$(now_epoch)"
P4_DUR="$(elapsed_s "$P4_START_EP" "$P4_END_EP")"

kill -TERM "$TELEM_PID" 2>/dev/null || true
wait "$TELEM_PID" 2>/dev/null || true
TELEM_PID=""

echo "========================================================================"
echo "  RACE END (UTC): $P4_END_UTC | Agent Wall Time: ${P4_DUR}s | Exit: $AGENT_EXIT"
echo "========================================================================"

# ----------------------------------------------------------------------------
# PHASE 5: Independent Post-Run Verification & Video Evidence Capture
# ----------------------------------------------------------------------------
P5_START_UTC="$(now_utc)"
P5_START_EP="$(now_epoch)"
echo "==> [Phase 5] Independent verification (hyperframes check + ffprobe + frame grabs)..."

POST_CHECK_EXIT=0
(
  cd "$WORK_DIR"
  npx hyperframes check --json > "$OUT_DIR/post_check.json" 2> "$OUT_DIR/post_check.stderr.log"
) || POST_CHECK_EXIT=$?

AGENT_RENDERED="false"
if [ -s "$WORK_DIR/out/short.mp4" ]; then
  AGENT_RENDERED="true"
  cp "$WORK_DIR/out/short.mp4" "$OUT_DIR/short.mp4"
  ffprobe -v quiet -print_format json -show_format -show_streams "$OUT_DIR/short.mp4" > "$OUT_DIR/ffprobe.json" || true
  for t in 5 15 27 38; do
    ffmpeg -y -loglevel error -ss "$t" -i "$OUT_DIR/short.mp4" -frames:v 1 "$OUT_DIR/frames/frame_${t}s.png" || true
  done
fi

# Archive agent-generated source code for side-by-side diffing
cp "$WORK_DIR/index.html" "$OUT_DIR/agent_index.html" 2>/dev/null || true
if [ -d "$WORK_DIR/compositions" ]; then
  cp -r "$WORK_DIR/compositions" "$OUT_DIR/agent_compositions" 2>/dev/null || true
fi

P5_END_UTC="$(now_utc)"
P5_END_EP="$(now_epoch)"
P5_DUR="$(elapsed_s "$P5_START_EP" "$P5_END_EP")"

RUN_END_UTC="$(now_utc)"
RUN_END_EP="$(now_epoch)"
DOOR_DUR="$(elapsed_s "$RUN_START_EP" "$RUN_END_EP")"

STRATA_VER="$(strata --version 2>&1 | head -n 1 || echo unknown)"
OPENCODE_VER="$(opencode --version 2>&1 | head -n 1 || echo unknown)"

python3 - "$OUT_DIR/phase_timestamps.json" \
  "$RUN_ID" "$LABEL" "$(hostname)" "$STRATA_VER" "$OPENCODE_VER" \
  "$STRATA_FAMILY/$STRATA_MODEL" "$STRATA_CTX" "$STRATA_KV" "$WEIGHTS_CACHED" \
  "$RUN_START_UTC" "$RUN_END_UTC" "$DOOR_DUR" \
  "$P1_START_UTC" "$P1_END_UTC" "$P1_DUR" \
  "$P2_START_UTC" "$P2_END_UTC" "$P2_DUR" \
  "$P3_START_UTC" "$P3_END_UTC" "$P3_DUR" \
  "$P4_START_UTC" "$P4_END_UTC" "$P4_DUR" \
  "$P5_START_UTC" "$P5_END_UTC" "$P5_DUR" \
  "$AGENT_EXIT" "$AGENT_RENDERED" "$POST_CHECK_EXIT" <<'PY'
import json, sys
from pathlib import Path

a = sys.argv[1:]
out = {
    "run_id": a[1],
    "label": a[2],
    "hostname": a[3],
    "strata_version": a[4],
    "opencode_version": a[5],
    "model": a[6],
    "context": a[7],
    "kv_format": a[8],
    "weights_cached_before_run": a[9] == "true",
    "run_start_utc": a[10],
    "run_end_utc": a[11],
    "door_to_door_s": float(a[12]),
    "agent_exit_code": int(a[28]),
    "agent_rendered_mp4": a[29] == "true",
    "post_check_exit_code": int(a[30]),
    "phases": {
        "phase_1_env_setup": {"start_utc": a[13], "end_utc": a[14], "duration_s": float(a[15])},
        "phase_2_strata_ready": {"start_utc": a[16], "end_utc": a[17], "duration_s": float(a[18])},
        "phase_3_connect_check": {"start_utc": a[19], "end_utc": a[20], "duration_s": float(a[21])},
        "phase_4_agent_run": {"start_utc": a[22], "end_utc": a[23], "duration_s": float(a[24])},
        "phase_5_verification": {"start_utc": a[25], "end_utc": a[26], "duration_s": float(a[27])},
    },
}
Path(a[0]).write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
PY

python3 "$REPO_ROOT/scripts/build_report.py" --out-dir "$OUT_DIR"
echo "==> Full evidence saved in: $OUT_DIR"
