#!/usr/bin/env python3
"""Prefix every stdout/stderr line with UTC wall-clock and elapsed [+MM:SS.s] timestamps."""

from __future__ import annotations

import argparse
import datetime as dt
import sys
import time


def fmt_elapsed(sec: float) -> str:
    mins = int(sec // 60)
    rem = sec - mins * 60
    return f"+{mins:02d}:{rem:04.1f}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--log", required=True, help="Output log file path")
    parser.add_argument("--t0", type=float, default=None, help="Optional monotonic/epoch start")
    args = parser.parse_args()

    t0 = time.monotonic()
    with open(args.log, "w", encoding="utf-8", buffering=1) as fh:
        for raw in sys.stdin:
            now_utc = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
            elapsed = fmt_elapsed(time.monotonic() - t0)
            line = f"[{now_utc} UTC | {elapsed}] {raw}"
            sys.stdout.write(line)
            sys.stdout.flush()
            fh.write(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
