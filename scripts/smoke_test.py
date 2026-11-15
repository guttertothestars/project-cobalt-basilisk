"""Call the Stage 2 (or baseline) Dify app with one RFP and print the outputs.

Usage: python scripts/smoke_test.py eval/rfps/03-enmu-roswell-rfp-02-21.pdf [stage2|baseline|stage2-groq]
Needs DIFY_BASE_URL and DIFY_STAGE2_KEY / DIFY_BASELINE_KEY in the environment (.env).
Dify input variable expected: rfp_text (paragraph).
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pdfplumber  # noqa: E402

from cobalt_basilisk.dify_client import run_workflow  # noqa: E402


def load_env(path=".env"):
    p = Path(path)
    if p.exists():
        for line in p.read_text().splitlines():
            line = line.split("#", 1)[0].strip()
            if "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def main():
    load_env()
    pdf = sys.argv[1]
    which = sys.argv[2] if len(sys.argv) > 2 else "stage2"
    key = os.environ["DIFY_" + which.upper().replace("-", "_") + "_KEY"]  # e.g. stage2-groq -> DIFY_STAGE2_GROQ_KEY
    with pdfplumber.open(pdf) as doc:
        text = "\n".join(page.extract_text() or "" for page in doc.pages)
    print(f"{pdf}: {len(text)} chars extracted", file=sys.stderr)
    data = run_workflow(key, {"rfp_text": text})
    print(json.dumps(data.get("outputs"), indent=2))
    print(f"elapsed={data.get('elapsed_time')}s tokens={data.get('total_tokens')}", file=sys.stderr)


if __name__ == "__main__":
    main()
