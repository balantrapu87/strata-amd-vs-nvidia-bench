# Strata Benchmark: AMD R9700 (32 GB) vs. NVIDIA L4 (Google AI Pro)

An apples-to-apples, real-world coding-agent benchmark pitting **Strata** (`Meta Muse-Glimmer 1.5 30B` + `DFlash-2`) on a local **AMD Radeon AI PRO R9700 (32 GB, HIP)** against **NVIDIA L4 (24 GB, CUDA)** via **Google AI Pro (Colab)**.

Instead of a synthetic `tok/s` prompt, both machines clone this exact repository, launch the exact same **Muse-Glimmer 1.5 (`UD-Q4_K_XL`)** model via **Strata**, connect **OpenCode**, and execute the **exact same prompt, skills, and starter workspace** to code, lint (`hyperframes check`), and render a `<1 minute` vertical **HyperFrames** MP4 video about themselves.

## What Gets Measured & Timestamped

Every run writes a full evidence bundle into `results/<run_id>/`:

1. **`phase_timestamps.json`** — Exact UTC start/end timestamps and elapsed seconds for:
   - `phase_1_env_setup_s`: Node 22+, FFmpeg, Chromium deps, OpenCode (`opencode-ai`), Strata latest, HyperFrames `0.10.80` + headless Chrome
   - `phase_2_strata_ready_s`: Strata engine + model download/load until `/v1/models` returns `200` (tags `weights_cached: true|false`)
   - `phase_3_connect_check_s`: `strata connect opencode` + built-in prompt/tool-call verification
   - `phase_4_agent_wall_s`: Exact wall-clock time of `opencode run` from prompt start to finished `out/short.mp4`
   - `phase_5_verify_s`: Independent `npx hyperframes check --json`, `ffprobe` inspection, and 4 frame snapshots
2. **`turns.jsonl`** — Captured by a transparent zero-overhead local HTTP proxy (`:8081 -> :8080`):
   - Per-turn `ttft_ms`, `decode_s`, `decode_tok_s`, `prompt_tokens`, `cached_tokens` (KV prefix cache hits), `completion_tokens`, `tool_calls`, `finish_reason`
3. **`gpu_telemetry.jsonl`** — Synchronized 250 ms hardware telemetry:
   - **AMD R9700:** Auto-selects the largest-VRAM `/sys/class/drm/card*` (never the iGPU) for VRAM, GTT, GPU util, board power (W), temp (C), cumulative **Wh**, and host RAM
   - **NVIDIA Colab:** Polls `nvidia-smi` for GPU name, VRAM, GPU util, power (W), temp (C), cumulative **Wh**, and host RAM
4. **`agent_console.log`** — Full terminal transcript with `[YYYY-MM-DD HH:MM:SS UTC | +MM:SS.s]` timestamps on every line (ready for side-by-side screen recordings)
5. **`short.mp4` + `frames/*.png`** — The finished video built by the coding agent + 4 sampled PNG frames (`5s`, `15s`, `27s`, `38s`)
6. **`REPORT.md` & `summary.json`** — Side-by-side scorecard printed at the end of the run

---

## Pinned Apples-to-Apples Settings

Strata's auto-planner picks different quantizations by VRAM (`UD-Q6_K_XL` on 32 GB vs. `GSQ-RCO-IQ3_S` on 24 GB). To keep both GPUs strictly apples-to-apples, `scripts/run_benchmark.sh` pins the exact same launch parameters on both machines:

- **Engine:** Strata (`v0.2.44+`, latest release via official `install.sh`)
- **Model:** `--family glimmer --model UD-Q4_K_XL` (`Muse-Glimmer-1.5-30B-UD-Q4_K_XL.gguf`, 14.61 GiB) + **DFlash-2** drafter (1.53 GiB)
- **Context & KV:** `--context 64k --kv int8 --vision off --parallel 1`
- **Coding Agent:** OpenCode (`opencode-ai`, non-interactive `opencode run ... < /dev/null`)
- **Video Engine:** HyperFrames (`0.10.80`) + GSAP (`3.15.0`)
- **Task:** [PROMPT.md](./PROMPT.md) + [SHORT_SCRIPT.md](./SHORT_SCRIPT.md) (`1080x1920`, `30 fps`, `42s`)

---

## Quick Start

### 1. Run on AMD R9700 (`ai-pc` / Linux)

```bash
git clone https://github.com/balantrapu87/strata-amd-vs-nvidia-bench.git
cd strata-amd-vs-nvidia-bench
./scripts/run_benchmark.sh --label amd-r9700
```

### 2. Run on NVIDIA L4 (Google Colab / Google AI Pro)

Open [colab/run_on_colab_l4.ipynb](./colab/run_on_colab_l4.ipynb) in Google Colab (Runtime -> Change runtime type -> **L4 GPU**), or run directly in a Colab cell:

```bash
!nvidia-smi
!git clone https://github.com/balantrapu87/strata-amd-vs-nvidia-bench.git
%cd strata-amd-vs-nvidia-bench
!bash ./scripts/run_benchmark.sh --label nvidia-colab-l4
```

### Optional Overrides

```bash
# Override model quant or context size (must match on both rigs for fair comparison)
STRATA_MODEL=UD-Q4_K_XL STRATA_CTX=64k ./scripts/run_benchmark.sh --label amd-r9700

# Skip Phase 1 tooling install if already bootstrapped
./scripts/run_benchmark.sh --label amd-r9700 --skip-setup
```

---

## Repository Layout

```text
├── README.md
├── PROMPT.md                     # Exact prompt fed verbatim to OpenCode on both GPUs
├── SHORT_SCRIPT.md               # Exact 42-second video script both agents must build
├── AGENTS.md                     # Shared benchmark contract
├── colab/
│   └── run_on_colab_l4.ipynb     # One-click Colab notebook for L4 / A100 / G4
├── starter/                      # Clean empty HyperFrames project copied fresh per run
│   ├── AGENTS.md
│   ├── hyperframes.json
│   ├── meta.json
│   ├── package.json              # Pinned hyperframes@0.10.80
│   ├── index.html                # Minimal 1080x1920 42s skeleton
│   ├── .agents/skills/           # Pinned HyperFrames skills (identical on both machines)
│   └── .opencode/skills/         # Mirror for OpenCode native skill discovery
├── scripts/
│   ├── setup_env.sh              # Installs Node 22+, FFmpeg, Chrome libs, Strata, OpenCode, HyperFrames
│   ├── strata_proxy_logger.py    # Transparent HTTP/SSE proxy logging exact per-turn metrics
│   ├── telemetry_sampler.py      # 250ms AMD sysfs / NVIDIA nvidia-smi telemetry collector
│   ├── ts_tee.py                 # UTC + elapsed [+MM:SS.s] terminal timestamp wrapper
│   └── run_benchmark.sh          # Unified single-command runner for both AMD and Colab
└── results/                      # Per-run evidence bundles (gitignored)
```
