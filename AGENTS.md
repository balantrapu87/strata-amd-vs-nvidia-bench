# Benchmark Workspace Rules

This repository benchmarks identical coding-agent video generation across AMD R9700 (HIP) and NVIDIA Colab L4 (CUDA) using Strata + OpenCode + HyperFrames.

- Follow `starter/AGENTS.md` and the HyperFrames skills under `.opencode/skills/` (mirrored in `.agents/skills/`).
- Work strictly inside the current workspace directory.
- Do not invent runtime benchmark numbers; use only the verified hardware facts written in `SHORT_SCRIPT.md`.
- Always gate completion on `npx hyperframes check --json` (0 errors) followed by `npx hyperframes render --quality looks -o out/short.mp4`.
