---
name: hyperframes
description: Build deterministic HTML + CSS + SVG + GSAP videos in HyperFrames and verify them cleanly before rendering to MP4.
---

# HyperFrames Composition Skill (Autonomous Benchmark Mode)

HyperFrames renders HTML compositions to MP4 by deterministically seeking a paused GSAP timeline frame-by-frame in headless Chromium.

## Core Contract (`npx hyperframes check --json`)

1. **Root declaration:** `#root` MUST define `data-composition-id="main"`, `data-width="1080"`, `data-height="1920"`, `data-fps="30"`, and `data-duration="42"`.
2. **Timed clips:** Every timed scene container MUST have:
   - `id="<unique-id>"`
   - `class="clip"`
   - `data-start="<seconds>"`
   - `data-duration="<seconds>"`
   - `data-track-index="0"` (non-overlapping sequential scenes share track `0`).
3. **One paused root timeline:** Register the timeline on `window.__timelines["main"]` AFTER adding all tweens:
   ```js
   window.__timelines = window.__timelines || {};
   const tl = gsap.timeline({ paused: true });
   // Place every scene's tweens at absolute seconds matching its data-start:
   // e.g. Scene 1 (0..10s): tl.fromTo("#s1-title", { opacity: 0, y: 30 }, { opacity: 1, y: 0, duration: 0.6, ease: "power3.out" }, 0.4);
   // e.g. Scene 2 (10..22s): tl.fromTo("#s2-bar-amd", { scaleX: 0 }, { scaleX: 1, duration: 1.2, ease: "expo.out" }, 12.5);
   window.__timelines["main"] = tl;
   ```
4. **Never animate `.clip` visibility:** Never tween `display`, `visibility`, or `autoAlpha` on a `.clip` element itself — HyperFrames controls `.clip` visibility automatically from `data-start` and `data-duration`. Animate child elements inside the `.clip`.
5. **Transforms & GPU-safe properties:** Do NOT put a CSS `transform` on an element that GSAP also transforms. Use GSAP `x`, `y`, `scale`, `scaleX`, `opacity`, or SVG `strokeDashoffset` / proxy counter objects (`onUpdate`). Avoid animating `left`, `top`, `width`, or `height`.
6. **Strictly deterministic:** NO `Date.now()`, NO `Math.random()`, NO `setTimeout`, NO `setInterval`, NO `requestAnimationFrame`, NO `repeat: -1`, and NO runtime `fetch()`. Use finite `repeat: N` if looping.
7. **Continuous motion (no static holds):** Every scene should reveal elements progressively over its duration and keep subtle purposeful motion (bars growing, gauges draining, counters ticking, badges popping) so `sweep_static` never triggers.
8. **Broadcast safe frame & contrast:**
   - Keep all text and graphics inside the 8% safe zone (`padding: 154px 86px` on `1080x1920`).
   - Maintain WCAG AA contrast (`>= 4.5:1` for body text, `>= 3:1` for large bold display type) against `#06080C` / `#111520` surfaces. Use `#F8FAFC` or `#CBD5E1` for light text on dark backgrounds; use `#06080C` dark ink on bright `#00E5A3` or `#FFB020` pills.
   - Zero overlapping text blocks and zero overflowing cards.
9. **Autonomous mode:** Do NOT ask questions, do NOT propose storylines, do NOT run usage/telemetry commands, and do NOT stop at a preview server. Build all scenes, pass `npx hyperframes check --json` with 0 errors, and render directly to `out/short.mp4`.
