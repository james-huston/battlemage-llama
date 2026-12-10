#!/usr/bin/env python3
"""Extract Python from a model reply and run its __main__ self-test."""
from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path

FENCE_RE = re.compile(r"```(?:python|py)\s*\n(.*?)```", re.IGNORECASE | re.DOTALL)


def extract_python(text: str) -> str | None:
    m = FENCE_RE.search(text)
    if m:
        return m.group(1).strip() + "\n"
    # Raw script fallback
    if "class LRUTTLCache" in text and "if __name__" in text:
        return text.strip() + "\n"
    return None


def score(text: str, timeout: float = 30.0) -> tuple[bool, str]:
    code = extract_python(text)
    if not code:
        return False, "no extractable python (missing ```python fence or LRUTTLCache)"
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
        f.write(code)
        path = f.name
    try:
        proc = subprocess.run(
            [sys.executable, path],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return False, f"self-test timed out after {timeout:g}s"
    finally:
        Path(path).unlink(missing_ok=True)
    if proc.returncode == 0:
        return True, "self-test exit 0"
    err = (proc.stderr or proc.stdout or "").strip().splitlines()
    tail = err[-3:] if err else ["(no output)"]
    return False, f"exit {proc.returncode}: " + " | ".join(tail)


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("path", type=Path, help="assistant reply text or JSON with message.content")
    p.add_argument("--timeout", type=float, default=30.0)
    args = p.parse_args()
    raw = args.path.read_text(encoding="utf-8")
    if args.path.suffix == ".json":
        import json

        data = json.loads(raw)
        content = ""
        reasoning = ""
        if isinstance(data, dict):
            # Prefer run_trial.py flattened fields, then OpenAI-shaped payload.
            content = data.get("content") or ""
            reasoning = data.get("reasoning_content") or ""
            if isinstance(data.get("raw"), dict):
                msg = (data["raw"].get("choices") or [{}])[0].get("message") or {}
                content = content or msg.get("content") or ""
                reasoning = reasoning or msg.get("reasoning_content") or ""
            if not content and "choices" in data:
                msg = data["choices"][0].get("message") or {}
                content = msg.get("content") or ""
                reasoning = reasoning or msg.get("reasoning_content") or ""
            raw = "\n\n".join(x for x in (content, reasoning) if x)
    ok, detail = score(raw, timeout=args.timeout)
    print(("PASS" if ok else "FAIL") + ": " + detail)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
