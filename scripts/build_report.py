#!/usr/bin/env python3
"""Aggregate phase timestamps, proxy turn metrics, GPU telemetry, and video checks into summary.json + REPORT.md."""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path
from typing import Any, Dict, List, Optional


def load_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def load_jsonl(path: Path) -> List[Dict[str, Any]]:
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except Exception:
            continue
    return rows


def med(vals: List[float]) -> Optional[float]:
    return round(statistics.median(vals), 2) if vals else None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    phases = load_json(out_dir / "phase_timestamps.json")
    gpu = load_json(out_dir / "gpu_summary.json")
    turns = load_jsonl(out_dir / "turns.jsonl")
    check = load_json(out_dir / "post_check.json")
    ffprobe = load_json(out_dir / "ffprobe.json")
    connect_check = load_json(out_dir / "strata_connect_check.json")

    ttfts = [t["ttft_ms"] for t in turns if isinstance(t.get("ttft_ms"), (int, float))]
    tok_s = [t["decode_tok_s"] for t in turns if isinstance(t.get("decode_tok_s"), (int, float))]
    prompt_toks = [t["prompt_tokens"] for t in turns if isinstance(t.get("prompt_tokens"), int)]
    cached_toks = [t["cached_tokens"] for t in turns if isinstance(t.get("cached_tokens"), int)]
    comp_toks = [t["completion_tokens"] for t in turns if isinstance(t.get("completion_tokens"), int)]
    tool_calls = sum(int(t.get("tool_calls_count") or 0) for t in turns)
    llm_wait_s = round(sum(float(t.get("total_s") or 0.0) for t in turns), 2)

    video_stream: Dict[str, Any] = {}
    for st in ffprobe.get("streams") or []:
        if st.get("codec_type") == "video":
            video_stream = st
            break
    fmt = ffprobe.get("format") or {}

    check_errors = None
    check_warnings = None
    if isinstance(check, dict) and check:
        if isinstance(check.get("errors"), list):
            check_errors = len(check["errors"])
        elif isinstance(check.get("errorCount"), int):
            check_errors = check["errorCount"]
        elif isinstance(check.get("summary"), dict):
            check_errors = check["summary"].get("errors")
            check_warnings = check["summary"].get("warnings")
        if check_warnings is None and isinstance(check.get("warnings"), list):
            check_warnings = len(check["warnings"])

    summary = {
        "run_id": phases.get("run_id"),
        "label": phases.get("label"),
        "hostname": phases.get("hostname"),
        "strata_version": phases.get("strata_version"),
        "opencode_version": phases.get("opencode_version"),
        "model": phases.get("model"),
        "context": phases.get("context"),
        "kv_format": phases.get("kv_format"),
        "weights_cached_before_run": phases.get("weights_cached_before_run"),
        "gpu": gpu,
        "phases": phases.get("phases", {}),
        "door_to_door_s": phases.get("door_to_door_s"),
        "connect_check_ok": connect_check.get("ok"),
        "agent_turns": {
            "total_turns": len(turns),
            "total_tool_calls": tool_calls,
            "total_llm_wait_s": llm_wait_s,
            "median_ttft_ms": med(ttfts),
            "max_ttft_ms": round(max(ttfts), 1) if ttfts else None,
            "median_decode_tok_s": med(tok_s),
            "peak_decode_tok_s": round(max(tok_s), 2) if tok_s else None,
            "total_prompt_tokens": sum(prompt_toks) if prompt_toks else None,
            "max_prompt_tokens": max(prompt_toks) if prompt_toks else None,
            "total_cached_tokens": sum(cached_toks) if cached_toks else None,
            "total_completion_tokens": sum(comp_toks) if comp_toks else None,
        },
        "deliverable": {
            "agent_exit_code": phases.get("agent_exit_code"),
            "agent_rendered_mp4": phases.get("agent_rendered_mp4"),
            "mp4_size_bytes": int(fmt["size"]) if fmt.get("size") else None,
            "video_duration_s": round(float(fmt["duration"]), 2) if fmt.get("duration") else None,
            "video_width": video_stream.get("width"),
            "video_height": video_stream.get("height"),
            "video_fps": video_stream.get("r_frame_rate"),
            "post_check_exit_code": phases.get("post_check_exit_code"),
            "post_check_errors": check_errors,
            "post_check_warnings": check_warnings,
        },
    }

    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    p = summary["phases"]
    at = summary["agent_turns"]
    dv = summary["deliverable"]

    lines = [
        f"# Benchmark Report: `{summary['label']}` (`{summary['run_id']}`)",
        "",
        "## Hardware & Stack",
        f"- **GPU:** `{gpu.get('gpu_name', 'unknown')}` (`{gpu.get('vendor', 'unknown')}`, `{gpu.get('vram_total_gb')} GB` VRAM)",
        f"- **Strata:** `{summary['strata_version']}` | **Model:** `{summary['model']}` (`ctx={summary['context']}`, `kv={summary['kv_format']}`)",
        f"- **OpenCode:** `{summary['opencode_version']}` | **Weights Cached Before Run:** `{summary['weights_cached_before_run']}`",
        "",
        "## Phase Timestamps (UTC)",
        "| Phase | Start (UTC) | End (UTC) | Duration (s) |",
        "| :--- | :--- | :--- | ---: |",
    ]
    for key, title in (
        ("phase_1_env_setup", "1. Environment Setup"),
        ("phase_2_strata_ready", "2. Strata Model Ready"),
        ("phase_3_connect_check", "3. OpenCode Connect & Check"),
        ("phase_4_agent_run", "4. OpenCode Agent Build + Render"),
        ("phase_5_verification", "5. Independent Verification"),
    ):
        ph = p.get(key) or {}
        lines.append(
            f"| {title} | `{ph.get('start_utc', '-')}` | `{ph.get('end_utc', '-')}` | **{ph.get('duration_s', '-')}** |"
        )

    lines += [
        f"| **Door-to-Door Total** | `{phases.get('run_start_utc', '-')}` | `{phases.get('run_end_utc', '-')}` | **{summary.get('door_to_door_s', '-')}** |",
        "",
        "## Coding Agent & LLM Telemetry (Phase 4)",
        f"- **Total LLM Turns:** `{at['total_turns']}` | **Total Tool Calls:** `{at['total_tool_calls']}`",
        f"- **Time in LLM Inference:** `{at['total_llm_wait_s']}s` (out of `{p.get('phase_4_agent_run', {}).get('duration_s')}s` wall clock)",
        f"- **Median TTFT:** `{at['median_ttft_ms']} ms` (Max: `{at['max_ttft_ms']} ms`)",
        f"- **Median Decode Speed:** `{at['median_decode_tok_s']} tok/s` (Peak: `{at['peak_decode_tok_s']} tok/s`)",
        f"- **Tokens:** Prompt `{at['total_prompt_tokens']}` (Max ctx: `{at['max_prompt_tokens']}`, Cached: `{at['total_cached_tokens']}`) | Completion `{at['total_completion_tokens']}`",
        "",
        "## GPU & Energy Telemetry (Phase 4)",
        f"- **Peak VRAM:** `{gpu.get('peak_vram_gb')} GB` / `{gpu.get('vram_total_gb')} GB` | **Peak Host RAM:** `{gpu.get('peak_host_ram_gb')} GB`",
        f"- **Avg GPU Util:** `{gpu.get('avg_gpu_util_pct')}%` | **Avg / Peak Power:** `{gpu.get('avg_power_w')} W` / `{gpu.get('peak_power_w')} W`",
        f"- **Total GPU Energy (Phase 4):** `{gpu.get('total_energy_wh')} Wh` | **Peak Temp:** `{gpu.get('peak_temp_c')} C`",
        "",
        "## Video Deliverable Audit",
        f"- **OpenCode Exit Code:** `{dv['agent_exit_code']}` | **Agent Rendered `out/short.mp4`:** `{dv['agent_rendered_mp4']}`",
        f"- **Video Spec:** `{dv['video_width']}x{dv['video_height']}` @ `{dv['video_fps']} fps` | **Duration:** `{dv['video_duration_s']}s` | **Size:** `{dv['mp4_size_bytes']}` bytes",
        f"- **Independent `hyperframes check`:** exit `{dv['post_check_exit_code']}` | errors `{dv['post_check_errors']}` | warnings `{dv['post_check_warnings']}`",
        "",
    ]

    report_text = "\n".join(lines)
    (out_dir / "REPORT.md").write_text(report_text, encoding="utf-8")
    print(report_text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
