"""Export a saved run log to an .xlsx tracker and a .docx draft (no network, no tokens).

    python scripts/export_run.py eval/replays/uapb-8-rule11-f.json [--out exports/]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cobalt_basilisk.export import export_session  # noqa: E402
from cobalt_basilisk.pipeline import Session  # noqa: E402


def load(path: Path) -> Session:
    log = json.loads(path.read_text())
    s = Session(rfp_name=log.get("rfp_name", ""), rfp_text=log.get("rfp_text", ""), draft=log.get("draft", ""),
                mode="replay")
    for ev in log.get("events", []):
        if ev.get("kind") == "result":
            s.apply(ev["stage"], ev["outputs"])
    return s


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("log", type=Path, nargs="+", help="run log(s) to export")
    ap.add_argument("--out", type=Path, default=ROOT / "exports", help="output folder (default: exports/)")
    a = ap.parse_args()
    for p in a.log:
        out = a.out / p.stem if len(a.log) > 1 else a.out
        for f in export_session(load(p), out, source=p.name):
            print(f)


if __name__ == "__main__":
    main()
