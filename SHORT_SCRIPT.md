# Short Video Script: Strata on AMD R9700 vs. NVIDIA (Google AI Pro)

- **Format:** Vertical `1080x1920`, `30 fps`, **42 seconds** total (`data-duration="42"`)
- **Theme:** Obsidian dark editorial (`#06080C` ground, `#F8FAFC` crisp white type, `#00E5A3` emerald for AMD R9700, `#30A2FF` sky blue for NVIDIA / A100, `#FFB020` amber for warnings/L4 tradeoff, `#FF3B5C` crimson for hard limits/errors)
- **Safe Margins:** Keep all text and graphics strictly inside the 8% broadcast safe area (`x: 86px..994px`, `y: 154px..1766px`). Zero overlapping labels, zero clipped cards, WCAG AA contrast.

---

## Scene 1 (`0.0s` – `10.0s`) — HOOK: Owned vs. Rented
- **On-Screen Headline:** `AMD R9700` vs `GOOGLE AI PRO`
- **Key Copy / Beats:**
  - `0.5s`: Kicker pill `STRATA ENGINE · MUSE GLIMMER 1.5`
  - `1.2s`: Main tension title: `$1,300 LOCAL AMD` vs `$20/MO CLOUD NVIDIA`
  - `3.5s`: Split spec comparison cards slam in:
    - Left (Emerald `#00E5A3`): **AMD R9700** · `32 GB VRAM` · `OWNED`
    - Right (Amber `#FFB020`): **COLAB L4** · `24 GB VRAM` · `200 CU / MO`
  - `7.0s`: Punchline stamp: `WE REQUESTED A100 -> GOT L4`

## Scene 2 (`10.0s` – `22.0s`) — THE BANDWIDTH TRAP
- **On-Screen Headline:** `THE BANDWIDTH TRAP`
- **Key Copy / Beats:**
  - `10.5s`: Formula badge: `SPEED LIMIT = BANDWIDTH / MODEL SIZE`
  - `12.5s`: Animated horizontal bar race (starting from `0` and growing smoothly with GSAP):
    - **Colab L4 (24 GB):** `300 GB/s` (`~19 tok/s` raw dense ceiling) — Amber `#FFB020`
    - **AMD R9700 (32 GB):** `640 GB/s` (`~41 tok/s` raw dense ceiling · **2.1x faster**) — Emerald `#00E5A3`
    - **Colab A100 (40 GB, if available):** `1,555 GB/s` (`~99 tok/s` raw dense ceiling) — Sky Blue `#30A2FF`
  - `18.5s`: Callout badge: `MUSE GLIMMER 1.5 (14.6 GiB) + DFLASH-2 (1.5 GiB)`

## Scene 3 (`22.0s` – `34.0s`) — THE HIDDEN CLOUD TAX
- **On-Screen Headline:** `WHAT BENCHMARKS HIDE`
- **Key Copy / Beats:**
  - `22.5s`: Top panel — **Colab Ephemeral Reset**: animated progress bar cycling `DOWNLOADING 16.1 GiB WEIGHTS...` + `200 CU` fuel gauge draining (`~1.7 CU/hr on L4`, `~8 CU/hr on A100`)
  - `27.5s`: Bottom panel — **Local AMD R9700**: `NVME WARM LOAD · UNLIMITED HOURS · 32 GB HEADROOM` with an active glowing status dot
  - `31.0s`: Engineering insight strip: `RAW TOK/S != REAL AGENT SPEED`

## Scene 4 (`34.0s` – `42.0s`) — META PAYOFF & CTA
- **On-Screen Headline:** `WHO ACTUALLY WON?`
- **Key Copy / Beats:**
  - `34.5s`: Reveal stamp (scale-pop animation): `THIS VIDEO WAS CODED BY AN AI AGENT`
  - `36.8s`: Subline: `SAME STRATA ENGINE · SAME OPENCODE PROMPT · SAME HYPERFRAMES REPO`
  - `38.8s`: Bold emerald CTA pill: `WATCH THE FULL SHOWDOWN ->`
  - `40.0s` – `42.0s`: Clean hold on final frame (zero flicker, full readability).
