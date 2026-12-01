"""Minimal client for published Dify workflow apps (blocking mode)."""
from __future__ import annotations

import os
import time

import requests


class DifyError(RuntimeError):
    pass


def run_workflow(app_key: str, inputs: dict, *, base_url: str | None = None,
                 user: str = "basilisk", timeout: int = 300, retries: int = 2) -> dict:
    """POST /workflows/run to a published app; return the response's data block."""
    base = (base_url or os.environ["DIFY_BASE_URL"]).rstrip("/")
    body = {"inputs": inputs, "response_mode": "blocking", "user": user}
    headers = {"Authorization": f"Bearer {app_key}"}
    for attempt in range(retries + 1):
        r = requests.post(f"{base}/workflows/run", json=body, headers=headers, timeout=timeout)
        if r.status_code == 429 or r.status_code >= 500:
            time.sleep(2 ** attempt * 3)
            continue
        if not r.ok:
            raise DifyError(f"{r.status_code}: {r.text[:500]}")
        data = r.json()["data"]
        # "partial-succeeded" = finished, but some node needed retries (e.g. Groq 429s); outputs are complete.
        if data.get("status") not in ("succeeded", "partial-succeeded"):
            raise DifyError(f"workflow {data.get('status')}: {data.get('error')}")
        return data
    raise DifyError(f"gave up after {retries + 1} attempts: {r.status_code} {r.text[:200]}")


def extract_json(text: str):
    """Parse JSON from model output, tolerating <think>...</think> blocks and ``` fences."""
    import json
    import re

    text = text.split("</think>")[-1].strip()
    try:
        return json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", text))
    except json.JSONDecodeError:
        # prose before or after the JSON (e.g. a heading line): take the fenced block, else the outer {...}
        fenced = re.search(r"```(?:json)?\s*(.*?)\s*```", text, re.S)
        if fenced:
            return json.loads(fenced.group(1))
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end < start:
            raise
        return json.loads(text[start:end + 1])
