"""Record a real (live) pipeline run as a GUI run log, for the presentation's replay fallback.

Uses the same pipeline code as the GUI, so the log replays exactly like one recorded in the GUI:
    PYTHONPATH=src python3 -m cobalt_basilisk --replay eval/replays/roswell-7-demo.json

Examples:
    # The whole pipeline: matrix, map, Stage 4 draft (built from the map), compliance check
    python scripts/record_demo.py --rfp eval/fixtures/roswell-7.txt --stages 2 3 4 6
    # Or in pieces (appends to the same log); --draft checks a given draft instead of drafting one
    python scripts/record_demo.py --rfp eval/fixtures/roswell-7.txt --stages 2 3
    python scripts/record_demo.py --resume eval/replays/roswell-7-demo.json --draft eval/fixtures/stage6-roswell-draft.txt --stages 6
    # Final eval: reuse a saved Stage 2 eval run as the matrix (no Stage 2 call), then run 3, 4, 6
    python scripts/record_demo.py --rfp eval/rfps/02-uapb-a215.pdf --out eval/results/runs/final-full/02-uapb-a215__run1.json \
        --matrix eval/results/runs/final-stage2/02-uapb-a215__run1.json --stages 3 4 6

Only model results and inputs are recorded; the presenter makes the APPROVE / REVISE / ESCALATE calls live.
Each stage costs real free-tier quota (Stage 3 on roswell-7 is about 15K Groq tokens).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cobalt_basilisk.pipeline import Session, call_stage, load_config, read_document  # noqa: E402


def resume(path: Path) -> Session:
    log = json.loads(path.read_text())
    s = Session(rfp_name=log.get("rfp_name", ""), rfp_text=log.get("rfp_text", ""), draft=log.get("draft", ""),
                events=log.get("events", []), log_path=path)
    for ev in s.events:  # rebuild matrix / map / check from the recorded results
        if ev["kind"] == "result":
            s.apply(ev["stage"], ev["outputs"])
    return s


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rfp", type=Path, help="RFP file (.txt/.pdf/.docx); starts a new log")
    ap.add_argument("--resume", type=Path, help="existing run log to append to")
    ap.add_argument("--draft", type=Path, help="a ready-made draft for Stage 6 (instead of running Stage 4)")
    ap.add_argument("--matrix", type=Path, help="a saved Stage 2 run (eval/results/runs/<config>/<rfp>__runN.json) "
                    "to use as the matrix instead of calling Stage 2; saves one Gemini request")
    ap.add_argument("--stages", type=int, nargs="+", default=[2, 3, 4, 6], choices=[2, 3, 4, 6])
    ap.add_argument("--out", type=Path, help="log path (default eval/replays/<rfp stem>-demo.json)")
    a = ap.parse_args()
    if bool(a.rfp) == bool(a.resume):
        sys.exit("give exactly one of --rfp or --resume")

    if a.resume:
        s = resume(a.resume)
    else:
        out = a.out or ROOT / "eval/replays" / f"{a.rfp.stem}-demo.json"
        if out.exists():
            sys.exit(f"{out} exists; use --resume to append or --out to pick another name")
        out.parent.mkdir(parents=True, exist_ok=True)
        text = read_document(a.rfp)
        s = Session(rfp_name=a.rfp.name, rfp_text=text, log_path=out)
        s.record(1, "input", file=a.rfp.name, chars=len(text))

    if a.draft:
        s.draft = read_document(a.draft)
        s.record(4, "input", file=a.draft.name, chars=len(s.draft))

    if a.matrix:
        if 2 in a.stages:
            sys.exit("--matrix replaces Stage 2; drop 2 from --stages")
        saved = json.loads(a.matrix.read_text())
        if "error" in saved or not saved.get("outputs"):
            sys.exit(f"{a.matrix} is a failed run: {saved.get('error', 'no outputs')[:200]}")
        if not str(saved.get("app", "")).startswith("stage2"):
            sys.exit(f"{a.matrix} is a {saved.get('app')} run, not stage2")
        if Path(s.rfp_name).stem != saved.get("rfp"):
            sys.exit(f"{a.matrix} is for {saved.get('rfp')}, but this log's RFP is {s.rfp_name}")
        s.apply(2, saved["outputs"])
        s.record(2, "result", outputs=saved["outputs"], elapsed=saved.get("elapsed"), tokens=saved.get("tokens"),
                 replayed=True, source=str(a.matrix.resolve().relative_to(ROOT)))
        print(f"Stage 2 from {a.matrix.name}: {len(s.matrix)} rows (no model call)")

    cfg = load_config()
    for n in a.stages:
        if n == 4 and not s.map_rows:
            sys.exit("Stage 4 needs a recorded Stage 3 map")
        if n == 6 and not s.draft:
            sys.exit("Stage 6 needs a draft: run Stage 4 or pass --draft")
        if n == 6 and not s.matrix:
            sys.exit("Stage 6 needs a recorded Stage 2 matrix")
        print(f"Stage {n} ...", flush=True)
        try:
            r = call_stage(n, s, cfg, progress=lambda m: print("   " + m, flush=True))
        except Exception as e:  # noqa: BLE001
            print(f"Stage {n} FAILED: {e}\nLog so far: {s.log_path}")
            sys.exit(1)
        s.apply(n, r["outputs"])
        s.record(n, "result", outputs=r["outputs"], elapsed=r["elapsed"], tokens=r["tokens"], replayed=False)
        rows = {2: len(s.matrix), 3: len(s.map_rows), 4: len(s.drafted), 6: len(s.check)}[n]
        print(f"Stage {n} done: {r['elapsed'] or 0:.0f}s, {r['tokens']} tokens, {rows} rows")
    print(f"Log: {s.log_path}")


if __name__ == "__main__":
    main()
