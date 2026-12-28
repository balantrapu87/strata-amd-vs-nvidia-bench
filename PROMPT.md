Read `AGENTS.md`, `SHORT_SCRIPT.md`, and the HyperFrames skills in `.opencode/skills/hyperframes/SKILL.md` and `.opencode/skills/hyperframes-cli/SKILL.md`.

Your task is to build and render the complete 42-second vertical (1080x1920, 30fps) motion-graphics short video described in `SHORT_SCRIPT.md` inside this HyperFrames workspace.

Strict autonomous execution rules (NO stops, NO questions):
1. Do NOT ask clarifying questions, do NOT propose multiple storylines, and do NOT stop at a preview server.
2. Do NOT run telemetry/usage commands or open any browser/desktop app.
3. Implement all 4 scenes cleanly in `index.html` (or modular `compositions/*.html` referenced via `data-composition-src`) using crisp editorial typography, obsidian dark palette (`#06080C`), animated GSAP counters/bars/reveals, 8% broadcast safe margins, and deterministic paused timelines registered on `window.__timelines`.
4. After editing, run `npx hyperframes check --json` and fix EVERY error (and any contrast or overlap warnings) until `npx hyperframes check --json` passes with 0 errors.
5. Render the final video to `out/short.mp4` using:
   `npx hyperframes render --quality looks -o out/short.mp4`
6. Verify `out/short.mp4` exists and is non-empty, then finish with a concise summary of what you built and the check/render results.
