#!/usr/bin/env python3
"""
Cross-platform synchronized GPU + Host RAM + Power telemetry sampler (250 ms).

- AMD Linux: automatically picks the discrete /sys/class/drm/card* with the
  largest mem_info_vram_total (never polls a 2 GB iGPU by mistake).
- NVIDIA Linux (Colab L4/A100/G4): polls nvidia-smi.
- Writes JSONL samples and writes a final summary JSON on SIGTERM/SIGINT.
Zero external dependencies (Python 3 stdlib only).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import signal
import shutil
import statistics
import subprocess
import time
from pathlib import Path
from typing import Any, Dict, List, Optional


STOP = False


def handle_stop(signum: int, frame: Any) -> None:
    global STOP
    STOP = True


def now_utc_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def read_host_ram_gb() -> Optional[float]:
    try:
        info: Dict[str, int] = {}
        for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0].endswith(":"):
                info[parts[0][:-1]] = int(parts[1])
        total_kb = info.get("MemTotal")
        avail_kb = info.get("MemAvailable")
        if total_kb and avail_kb is not None:
            return round((total_kb - avail_kb) / (1024 * 1024), 3)
    except Exception:
        pass
    return None


def find_best_amd_card() -> Optional[Path]:
    best_dev: Optional[Path] = None
    best_vram = -1
    for card in sorted(Path("/sys/class/drm").glob("card[0-9]*")):
        if "-" in card.name:
            continue
        dev = card / "device"
        vram_file = dev / "mem_info_vram_total"
        vendor_file = dev / "vendor"
        if not vram_file.exists():
            continue
        try:
            vendor = vendor_file.read_text(encoding="utf-8").strip().lower() if vendor_file.exists() else ""
            if vendor and vendor != "0x1002":
                continue
            vram_bytes = int(vram_file.read_text(encoding="utf-8").strip())
            if vram_bytes > best_vram:
                best_vram = vram_bytes
                best_dev = dev
        except Exception:
            continue
    return best_dev


def read_int(path: Path) -> Optional[int]:
    try:
        return int(path.read_text(encoding="utf-8").strip())
    except Exception:
        return None


def sample_amd(dev: Path) -> Dict[str, Any]:
    out: Dict[str, Any] = {"vendor": "amd", "gpu_name": "AMD discrete GPU"}
    vram_used = read_int(dev / "mem_info_vram_used")
    vram_total = read_int(dev / "mem_info_vram_total")
    gtt_used = read_int(dev / "mem_info_gtt_used")
    busy = read_int(dev / "gpu_busy_percent")
    if vram_used is not None:
        out["vram_gb"] = round(vram_used / (1024**3), 3)
    if vram_total is not None:
        out["vram_total_gb"] = round(vram_total / (1024**3), 3)
    if gtt_used is not None:
        out["gtt_gb"] = round(gtt_used / (1024**3), 3)
    if busy is not None:
        out["gpu_util_pct"] = busy

    hwmon_root = dev / "hwmon"
    if hwmon_root.exists():
        for h in sorted(hwmon_root.glob("hwmon*")):
            for pfile in ("power1_average", "power1_input"):
                val = read_int(h / pfile)
                if val is not None and val > 0:
                    out["power_w"] = round(val / 1_000_000.0, 2)
                    break
            for tfile in ("temp2_input", "temp1_input"):
                val = read_int(h / tfile)
                if val is not None and val > 0:
                    out["temp_c"] = round(val / 1000.0, 1)
                    break
            break
    return out


def sample_nvidia() -> Dict[str, Any]:
    out: Dict[str, Any] = {"vendor": "nvidia"}
    try:
        res = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.used,memory.total,utilization.gpu,power.draw,temperature.gpu",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        if res.returncode == 0 and res.stdout.strip():
            line = res.stdout.strip().splitlines()[0]
            parts = [p.strip() for p in line.split(",")]
            if len(parts) >= 6:
                out["gpu_name"] = parts[0]
                out["vram_gb"] = round(float(parts[1]) / 1024.0, 3)
                out["vram_total_gb"] = round(float(parts[2]) / 1024.0, 3)
                out["gpu_util_pct"] = float(parts[3])
                if parts[4] not in ("", "N/A", "[N/A]"):
                    out["power_w"] = round(float(parts[4]), 2)
                if parts[5] not in ("", "N/A", "[N/A]"):
                    out["temp_c"] = round(float(parts[5]), 1)
    except Exception:
        pass
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, help="Output JSONL path")
    parser.add_argument("--summary", required=True, help="Output summary JSON path")
    parser.add_argument("--interval-ms", type=int, default=250)
    args = parser.parse_args()

    signal.signal(signal.SIGTERM, handle_stop)
    signal.signal(signal.SIGINT, handle_stop)

    has_nvidia = shutil.which("nvidia-smi") is not None
    amd_dev = None if has_nvidia else find_best_amd_card()
    if has_nvidia:
        probe = sample_nvidia()
        if "vram_total_gb" not in probe:
            has_nvidia = False
            amd_dev = find_best_amd_card()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path = Path(args.summary)
    summary_path.parent.mkdir(parents=True, exist_ok=True)

    samples: List[Dict[str, Any]] = []
    t0 = time.monotonic()
    prev_t = t0
    energy_wh = 0.0
    interval_s = max(0.05, args.interval_ms / 1000.0)

    with out_path.open("w", encoding="utf-8", buffering=1) as fh:
        while not STOP:
            now = time.monotonic()
            dt_s = max(0.0, now - prev_t)
            prev_t = now

            if has_nvidia:
                rec = sample_nvidia()
            elif amd_dev is not None:
                rec = sample_amd(amd_dev)
            else:
                rec = {"vendor": "unknown"}

            if isinstance(rec.get("power_w"), (int, float)) and dt_s > 0:
                energy_wh += (rec["power_w"] * dt_s) / 3600.0

            rec["ts_utc"] = now_utc_iso()
            rec["t_rel_s"] = round(now - t0, 3)
            rec["host_ram_gb"] = read_host_ram_gb()
            rec["energy_wh"] = round(energy_wh, 5)
            samples.append(rec)
            fh.write(json.dumps(rec) + "\n")

            sleep_for = interval_s - (time.monotonic() - now)
            if sleep_for > 0 and not STOP:
                time.sleep(min(sleep_for, 0.25))

    def peak(key: str) -> Optional[float]:
        vals = [s[key] for s in samples if isinstance(s.get(key), (int, float))]
        return round(max(vals), 3) if vals else None

    def mean(key: str) -> Optional[float]:
        vals = [s[key] for s in samples if isinstance(s.get(key), (int, float))]
        return round(statistics.mean(vals), 2) if vals else None

    summary = {
        "vendor": samples[0].get("vendor", "unknown") if samples else "unknown",
        "gpu_name": samples[0].get("gpu_name", "unknown") if samples else "unknown",
        "vram_total_gb": peak("vram_total_gb"),
        "samples": len(samples),
        "duration_s": round(time.monotonic() - t0, 2),
        "peak_vram_gb": peak("vram_gb"),
        "peak_gtt_gb": peak("gtt_gb"),
        "peak_host_ram_gb": peak("host_ram_gb"),
        "avg_gpu_util_pct": mean("gpu_util_pct"),
        "avg_power_w": mean("power_w"),
        "peak_power_w": peak("power_w"),
        "peak_temp_c": peak("temp_c"),
        "total_energy_wh": round(energy_wh, 4),
    }
    summary_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
