---
name: hyperframes-cli
description: Run HyperFrames lint, check, snapshot, and render CLI commands in headless Linux environments.
---

# HyperFrames CLI Skill

Use the locally installed `hyperframes` binary via `npx hyperframes <command>` inside the project directory.

## Commands

| Step | Command | Purpose |
| :--- | :--- | :--- |
| Lint only | `npx hyperframes lint --json` | Fast static contract check on `index.html` and timelines |
| Full gate | `npx hyperframes check --json` | Runs lint + headless browser runtime + layout + overlap + motion + contrast audit |
| Visual check | `npx hyperframes snapshot --at 5,15,27,38` | Captures PNG frames under `.hyperframes/artifacts/snapshots/` |
| Final render | `npx hyperframes render --quality looks -o out/short.mp4` | Renders deterministic 1080x1920 30fps MP4 via FFmpeg |

## Required Autonomous Loop

1. Write the complete 4-scene vertical composition in `index.html` matching `SHORT_SCRIPT.md`.
2. Run `npx hyperframes check --json`.
3. Inspect the JSON output carefully:
   - Fix EVERY error (`errors` must be `0`).
   - Fix contrast warnings (use the reported `suggestedColor` or `#F8FAFC` / `#06080C`) and any layout overlap or overflow warnings.
   - Re-run `npx hyperframes check --json` until clean.
4. Run `mkdir -p out && npx hyperframes render --quality looks -o out/short.mp4`.
5. Confirm `out/short.mp4` exists and is non-empty (`ls -lh out/short.mp4`).
6. Do NOT launch `preview` or `open` in headless benchmark runs.
