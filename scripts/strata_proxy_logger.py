#!/usr/bin/env python3
"""
Transparent zero-overhead HTTP/SSE proxy between OpenCode (:8081) and Strata (:8080).

Records exact per-turn LLM inference metrics to JSONL:
  - turn_index, ts_start_utc, t_start_rel_s, t_end_rel_s
  - ttft_ms (time to first SSE chunk / response byte)
  - total_s, decode_s, decode_tok_s
  - prompt_tokens, cached_tokens, completion_tokens, stream_chunks
  - tool_calls_count, finish_reason, http_status

Control endpoints on the proxy:
  - POST /_bench/reset   -> resets turn counter + monotonic clock + truncates log
  - GET  /_bench/health  -> returns {"ok": true}
"""

from __future__ import annotations

import argparse
import datetime as dt
import http.client
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict, Optional
from urllib.parse import urlsplit


def now_utc_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


class ProxyState:
    def __init__(self, upstream_host: str, upstream_port: int, log_path: Path) -> None:
        self.upstream_host = upstream_host
        self.upstream_port = upstream_port
        self.log_path = log_path
        self.lock = threading.Lock()
        self.t0 = time.monotonic()
        self.turn_index = 0
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.log_path.write_text("", encoding="utf-8")

    def reset(self) -> None:
        with self.lock:
            self.t0 = time.monotonic()
            self.turn_index = 0
            self.log_path.write_text("", encoding="utf-8")

    def next_turn(self) -> int:
        with self.lock:
            self.turn_index += 1
            return self.turn_index

    def append_record(self, rec: Dict[str, Any]) -> None:
        with self.lock:
            with self.log_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(rec) + "\n")


def extract_usage(obj: Dict[str, Any]) -> Dict[str, Optional[int]]:
    usage = obj.get("usage")
    if not isinstance(usage, dict):
        return {}
    prompt_tokens = usage.get("prompt_tokens") or usage.get("input_tokens")
    completion_tokens = usage.get("completion_tokens") or usage.get("output_tokens")
    cached_tokens = None
    details = usage.get("prompt_tokens_details") or usage.get("input_tokens_details")
    if isinstance(details, dict):
        cached_tokens = details.get("cached_tokens")
    if cached_tokens is None:
        cached_tokens = usage.get("cache_read_input_tokens")
    return {
        "prompt_tokens": prompt_tokens,
        "cached_tokens": cached_tokens,
        "completion_tokens": completion_tokens,
    }


def make_handler(state: ProxyState):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def do_GET(self) -> None:
            if self.path == "/_bench/health":
                body = json.dumps({"ok": True}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self._forward("GET")

        def do_POST(self) -> None:
            if self.path == "/_bench/reset":
                state.reset()
                body = json.dumps({"reset": True, "ts_utc": now_utc_iso()}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self._forward("POST")

        def do_DELETE(self) -> None:
            self._forward("DELETE")

        def do_PUT(self) -> None:
            self._forward("PUT")

        def _forward(self, method: str) -> None:
            length = int(self.headers.get("Content-Length", "0") or "0")
            req_body = self.rfile.read(length) if length > 0 else b""
            is_inference = method == "POST" and any(
                k in self.path for k in ("/chat/completions", "/completions", "/responses", "/messages")
            )

            is_stream = False
            req_model = None
            if is_inference and req_body:
                try:
                    payload = json.loads(req_body.decode("utf-8"))
                    if isinstance(payload, dict):
                        is_stream = bool(payload.get("stream"))
                        req_model = payload.get("model")
                        if is_stream and "/chat/completions" in self.path:
                            so = payload.get("stream_options")
                            if not isinstance(so, dict):
                                payload["stream_options"] = {"include_usage": True}
                            elif "include_usage" not in so:
                                so["include_usage"] = True
                            req_body = json.dumps(payload).encode("utf-8")
                except Exception:
                    pass

            fwd_headers = {}
            for k, v in self.headers.items():
                lk = k.lower()
                if lk in ("host", "content-length", "connection", "transfer-encoding", "accept-encoding"):
                    continue
                fwd_headers[k] = v
            fwd_headers["Host"] = f"{state.upstream_host}:{state.upstream_port}"
            fwd_headers["Accept-Encoding"] = "identity"
            if req_body or method in ("POST", "PUT"):
                fwd_headers["Content-Length"] = str(len(req_body))

            t_start = time.monotonic()
            ts_start_utc = now_utc_iso()
            turn_idx = state.next_turn() if is_inference else 0

            conn = http.client.HTTPConnection(state.upstream_host, state.upstream_port, timeout=600)
            try:
                conn.request(method, self.path, body=req_body, headers=fwd_headers)
                resp = conn.getresponse()
            except Exception as exc:
                err_body = json.dumps({"error": f"proxy_upstream_error: {exc}"}).encode("utf-8")
                self.send_response(502)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(err_body)))
                self.end_headers()
                self.wfile.write(err_body)
                if is_inference:
                    state.append_record(
                        {
                            "turn_index": turn_idx,
                            "ts_start_utc": ts_start_utc,
                            "t_start_rel_s": round(t_start - state.t0, 3),
                            "path": self.path,
                            "http_status": 502,
                            "error": str(exc),
                        }
                    )
                return

            resp_ct = resp.getheader("Content-Type", "")
            is_sse = "text/event-stream" in resp_ct.lower() or is_stream

            self.send_response(resp.status, resp.reason)
            for hk, hv in resp.getheaders():
                lhk = hk.lower()
                if lhk in ("transfer-encoding", "connection", "keep-alive"):
                    continue
                if is_sse and lhk == "content-length":
                    continue
                self.send_header(hk, hv)
            if is_sse:
                self.send_header("Connection", "close")
            self.end_headers()

            t_first_token: Optional[float] = None
            stream_chunks = 0
            usage_seen: Dict[str, Optional[int]] = {}
            finish_reason: Optional[str] = None
            tool_call_indices = set()
            tool_calls_count = 0

            if is_sse:
                while True:
                    line = resp.readline()
                    if not line:
                        break
                    now = time.monotonic()
                    self.wfile.write(line)
                    self.wfile.flush()

                    if is_inference and line.startswith(b"data:"):
                        data_str = line[5:].strip()
                        if data_str and data_str != b"[DONE]":
                            try:
                                evt = json.loads(data_str.decode("utf-8", errors="ignore"))
                                if isinstance(evt, dict):
                                    u = extract_usage(evt)
                                    if u:
                                        usage_seen.update({k: v for k, v in u.items() if v is not None})
                                    choices = evt.get("choices")
                                    if isinstance(choices, list) and choices:
                                        c0 = choices[0]
                                        if c0.get("finish_reason"):
                                            finish_reason = c0["finish_reason"]
                                        delta = c0.get("delta") or {}
                                        if delta.get("content") or delta.get("reasoning_content") or delta.get("tool_calls"):
                                            if t_first_token is None:
                                                t_first_token = now
                                            stream_chunks += 1
                                        for tc in delta.get("tool_calls") or []:
                                            if isinstance(tc, dict):
                                                tool_call_indices.add(tc.get("index", len(tool_call_indices)))
                            except Exception:
                                pass
                tool_calls_count = len(tool_call_indices)
            else:
                raw_resp = resp.read()
                t_first_token = time.monotonic()
                self.wfile.write(raw_resp)
                self.wfile.flush()
                if is_inference and raw_resp:
                    try:
                        obj = json.loads(raw_resp.decode("utf-8", errors="ignore"))
                        if isinstance(obj, dict):
                            usage_seen = extract_usage(obj)
                            choices = obj.get("choices")
                            if isinstance(choices, list) and choices:
                                c0 = choices[0]
                                finish_reason = c0.get("finish_reason")
                                msg = c0.get("message") or {}
                                tool_calls_count = len(msg.get("tool_calls") or [])
                    except Exception:
                        pass

            t_end = time.monotonic()
            conn.close()

            if is_inference:
                total_s = max(0.001, t_end - t_start)
                ttft_s = max(0.0, (t_first_token - t_start)) if t_first_token is not None else total_s
                decode_s = max(0.001, t_end - t_first_token) if t_first_token is not None else total_s
                comp_toks = usage_seen.get("completion_tokens")
                decode_tok_s = round(comp_toks / decode_s, 2) if comp_toks and decode_s > 0.01 else None

                state.append_record(
                    {
                        "turn_index": turn_idx,
                        "ts_start_utc": ts_start_utc,
                        "t_start_rel_s": round(t_start - state.t0, 3),
                        "t_end_rel_s": round(t_end - state.t0, 3),
                        "path": self.path,
                        "model": req_model,
                        "stream": is_stream,
                        "http_status": resp.status,
                        "ttft_ms": round(ttft_s * 1000.0, 1),
                        "total_s": round(total_s, 3),
                        "decode_s": round(decode_s, 3),
                        "prompt_tokens": usage_seen.get("prompt_tokens"),
                        "cached_tokens": usage_seen.get("cached_tokens"),
                        "completion_tokens": comp_toks,
                        "stream_chunks": stream_chunks,
                        "decode_tok_s": decode_tok_s,
                        "tool_calls_count": tool_calls_count,
                        "finish_reason": finish_reason,
                    }
                )

    return Handler


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--listen-host", default="127.0.0.1")
    parser.add_argument("--listen-port", type=int, default=8081)
    parser.add_argument("--upstream", default="http://127.0.0.1:8080")
    parser.add_argument("--log", required=True, help="Output turns.jsonl path")
    args = parser.parse_args()

    parsed = urlsplit(args.upstream)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 8080
    state = ProxyState(host, port, Path(args.log))
    server = ThreadingHTTPServer((args.listen_host, args.listen_port), make_handler(state))
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
