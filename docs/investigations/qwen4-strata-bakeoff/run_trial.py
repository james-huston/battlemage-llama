#!/usr/bin/env python3
"""One timed chat completion against a direct OpenAI-compatible engine."""
from __future__ import annotations

import argparse
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROMPT = (HERE / "PROMPT.md").read_text(encoding="utf-8")
# Extract the fenced user prompt body between the first ```` blocks after the header
_start = PROMPT.find("````\n")
_end = PROMPT.find("\n````", _start + 5)
USER_PROMPT = PROMPT[_start + 5 : _end].strip()


def chat(base: str, model: str, max_tokens: int, timeout: float, api_key: str | None, no_thinking: bool = False):
    url = base.rstrip("/") + "/v1/chat/completions"
    body = {
        "model": model,
        "messages": [{"role": "user", "content": USER_PROMPT}],
        "max_tokens": max_tokens,
        "temperature": 1.0,
        "top_p": 0.95,
        "stream": False,
    }
    if no_thinking:
        body["chat_template_kwargs"] = {"enable_thinking": False}
        body["reasoning_effort"] = "none"
    data = json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    if api_key:
        req.add_header("Authorization", f"Bearer {api_key}")
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode()
            status = resp.status
    except urllib.error.HTTPError as e:
        raw = e.read().decode(errors="replace")
        status = e.code
        t1 = time.perf_counter()
        return {
            "ok": False,
            "http_status": status,
            "wall_s": t1 - t0,
            "error": raw[:2000],
        }
    t1 = time.perf_counter()
    payload = json.loads(raw) if raw.strip() else {}
    msg = (payload.get("choices") or [{}])[0].get("message") or {}
    return {
        "ok": status == 200,
        "http_status": status,
        "wall_s": t1 - t0,
        "usage": payload.get("usage"),
        "timings": payload.get("timings"),
        "finish_reason": (payload.get("choices") or [{}])[0].get("finish_reason"),
        "content": msg.get("content") or "",
        "reasoning_content": msg.get("reasoning_content") or "",
        "raw": payload,
    }


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--base", default="http://127.0.0.1:11434")
    p.add_argument("--model", default="qwen4-35b-a3b")
    p.add_argument("--max-tokens", type=int, default=4096)
    p.add_argument("--timeout", type=float, default=600.0)
    p.add_argument("--api-key", default="")
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--warmup", action="store_true", help="tiny preload request only")
    p.add_argument("--no-thinking", action="store_true", help="ask chat template to skip thinking")
    args = p.parse_args()

    if args.warmup:
        url = args.base.rstrip("/") + "/v1/chat/completions"
        body = json.dumps(
            {
                "model": args.model,
                "messages": [{"role": "user", "content": "Reply with OK"}],
                "max_tokens": 16,
            }
        ).encode()
        req = urllib.request.Request(url, data=body, method="POST")
        req.add_header("Content-Type", "application/json")
        if args.api_key:
            req.add_header("Authorization", f"Bearer {args.api_key}")
        t0 = time.perf_counter()
        with urllib.request.urlopen(req, timeout=args.timeout) as resp:
            resp.read()
        print(f"warmup ok in {time.perf_counter() - t0:.1f}s")
        return 0

    if args.out is None:
        raise SystemExit("--out is required unless --warmup")
    result = chat(args.base, args.model, args.max_tokens, args.timeout, args.api_key or None, no_thinking=args.no_thinking)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(
        f"wrote {args.out}  wall={result['wall_s']:.1f}s  http={result.get('http_status')}  "
        f"finish={result.get('finish_reason')}  chars={len(result.get('content') or '')}"
    )
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
