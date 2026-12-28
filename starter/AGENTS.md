# HyperFrames Composition Workspace

This workspace is a [HyperFrames](https://hyperframes.heygen.com) vertical short (`1080x1920`, `30 fps`, `42s`) built from HTML, CSS, SVG, and deterministic GSAP animations.

## Skills — Read First
Read both bundled skills before writing code:
- `.opencode/skills/hyperframes/SKILL.md` (render contract, timeline rules, layout/contrast rules)
- `.opencode/skills/hyperframes-cli/SKILL.md` (check, snapshot, and render CLI commands)

## Commands
```bash
npx hyperframes check --json                           # lint + runtime + layout + motion + contrast gate
npx hyperframes snapshot --at 5,15,27,38               # render PNG frames to inspect visually
npx hyperframes render --quality looks -o out/short.mp4 # render deterministic MP4
```

## Non-Negotiable Contract
1. Root container `#root` must declare `data-composition-id="main" data-width="1080" data-height="1920" data-fps="30" data-duration="42"`.
2. Every timed scene element must have `class="clip"`, `id="..."`, `data-start="<sec>"`, and `data-duration="<sec>"`.
3. Register ONE paused GSAP root timeline AFTER adding all tweens:
   ```js
   window.__timelines = window.__timelines || {};
   const tl = gsap.timeline({ paused: true });
   // ... add tweens anchored at absolute scene start times ...
   window.__timelines["main"] = tl;
   ```
4. Never tween `display`, `visibility`, or `autoAlpha` on a `.clip` container itself; animate inner child elements instead.
5. Do not combine CSS `transform` with GSAP transforms on the same element. Animate `x`, `y`, `scale`, `opacity`, `strokeDashoffset`, or numeric proxy objects — never `left`/`top`/`width`/`height` for motion.
6. Only deterministic logic: NO `Date.now()`, NO `Math.random()`, NO `setTimeout`/`setInterval`, NO `repeat: -1`, NO runtime `fetch()`.
7. Use bundled/system-safe sans-serif and monospace fonts (`Inter`, `system-ui`, `sans-serif`, `JetBrains Mono`, `monospace`). Keep all visible copy inside the 8% broadcast safe box (`padding: 154px 86px`) with high contrast (`>= 4.5:1`).
8. Always run `npx hyperframes check --json` and fix every error before running `npx hyperframes render --quality looks -o out/short.mp4`.
