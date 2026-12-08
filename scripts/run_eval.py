"""Eval harness: run RFPs through a published Dify app, save raw outputs, and score saved runs offline.

  python scripts/run_eval.py run  --app stage3 --rfp eval/rfps/03-*.pdf [--runs 3] [--config NAME] [--sleep 5]
  python scripts/run_eval.py run  --app stage3 --all
  python scripts/run_eval.py run  --app stage6 --name stage6-roswell \
      --input requirements=eval/fixtures/stage6-roswell-requirements.json --input draft=eval/fixtures/stage6-roswell-draft.txt
  python scripts/run_eval.py score [--runs-dir eval/results/runs] [--pack firm-packs/meridian] [--out eval/results/summary.md]

`run` needs DIFY_BASE_URL and DIFY_<APP>_KEY (e.g. DIFY_STAGE3_KEY, DIFY_STAGE2_GROQ_KEY) in .env. It saves one JSON per
(config, RFP, run number) under eval/results/runs/ (gitignored), and SKIPS any that already exist, so an interrupted or
quota-limited batch resumes where it stopped. `score` makes no API calls (replay): re-run it after changing the scoring.
Answer keys for requirement extraction: eval/answer-keys/<rfp-stem>.json (see eval/answer-keys/README.md).
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import glob
import json
import os
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cobalt_basilisk import evalkit  # noqa: E402
from cobalt_basilisk.dify_client import DifyError, run_workflow  # noqa: E402

RUNS = ROOT / "eval/results/runs"
CACHE = ROOT / ".cache/rfp-text"
KEYS = ROOT / "eval/answer-keys"


def load_env(path=ROOT / ".env"):
    if Path(path).exists():
        for line in Path(path).read_text().splitlines():
            line = line.split("#", 1)[0].strip()
            if "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def rfp_text(pdf: Path) -> str:
    CACHE.mkdir(parents=True, exist_ok=True)
    if pdf.suffix == ".txt":  # plain-text inputs (e.g. eval/fixtures/*.txt) are used as-is
        return pdf.read_text()
    cached = CACHE / (pdf.stem + ".txt")
    if cached.exists():
        return cached.read_text()
    import pdfplumber  # imported late so `score` needs no PDF library
    with pdfplumber.open(pdf) as doc:
        text = "\n".join(page.extract_text() or "" for page in doc.pages)
    cached.write_text(text)
    return text


# ---------------------------------------------------------------- run

def cmd_run(a):
    load_env()
    key = os.environ["DIFY_" + a.app.upper().replace("-", "_") + "_KEY"]
    config = a.config or a.app
    if a.input:  # multi-input apps (e.g. Stage 6): one job built from NAME=FILE pairs
        pairs = dict(x.split("=", 1) for x in a.input)
        label = a.name or Path(next(iter(pairs.values()))).stem
        jobs = [(label, {n: Path(f).read_text() for n, f in pairs.items()}, pairs)]
    else:
        pdfs = sorted(ROOT.glob("eval/rfps/*.pdf")) if a.all else [Path(p) for p in a.rfp]
        jobs = [(pdf.stem, {"rfp_text": rfp_text(pdf)}, None) for pdf in pdfs]
    if not jobs:
        sys.exit("give --rfp FILE..., --all, or --input NAME=FILE ...")
    out_dir = RUNS / config
    out_dir.mkdir(parents=True, exist_ok=True)
    for label, inputs, files in jobs:
        for k in range(1, a.runs + 1):
            path = out_dir / f"{label}__run{k}.json"
            if path.exists() and "error" not in json.loads(path.read_text()):
                print(f"skip   {path.name} (exists)")
                continue
            rec = {"config": config, "app": a.app, "rfp": label, "run": k,
                   "chars": sum(len(v) for v in inputs.values()),
                   "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
            if files:
                rec["inputs"] = files
            try:
                data = run_workflow(key, inputs, timeout=a.timeout, retries=a.retries)
                rec.update(outputs=data.get("outputs"), elapsed=data.get("elapsed_time"), tokens=data.get("total_tokens"))
                print(f"ok     {path.name}  {rec['elapsed']}s  {rec['tokens']} tokens")
            except DifyError as e:
                rec["error"] = str(e)[:500]
                print(f"FAILED {path.name}: {rec['error'][:160]}")
                if "limit" in rec["error"].lower() or "quota" in rec["error"].lower():
                    path.write_text(json.dumps(rec, indent=2))
                    sys.exit("Looks like a quota limit; stopping so the rest can resume later.")
            path.write_text(json.dumps(rec, indent=2))
            time.sleep(a.sleep)


# ---------------------------------------------------------------- score

def pct(x):
    return "n/a" if x is None else f"{100 * x:.0f}%"


def median(ok, field):
    """Median of a run field, rounded for the table: whole seconds or whole tokens."""
    vals = [r[field] for r in ok if r.get(field)]
    return f"{statistics.median(vals):.0f}" if vals else "n/a"


def mean_or_none(xs):
    xs = [x for x in xs if x is not None]
    return statistics.mean(xs) if xs else None


def cmd_score(a):
    pack = evalkit.Pack(a.pack)
    groups = collections.defaultdict(list)  # (config, rfp) -> run records
    for f in sorted(glob.glob(str(Path(a.runs_dir) / "*" / "*.json"))):
        rec = json.loads(Path(f).read_text())
        if "config" not in rec:  # a record_demo.py pipeline log (e.g. final-full), not a run_eval.py run
            continue
        groups[(rec["config"], rec["rfp"])].append(rec)
    if not groups:
        sys.exit(f"no runs under {a.runs_dir}")

    lines = ["# Eval summary (generated by scripts/run_eval.py score; heuristic checks, see evalkit.py)", ""]
    lines += ["| config | RFP | runs ok/total | sections | planted gaps flagged | bad citations | unsupported NOT ON FILE "
              "| status agreement | median s | median tokens |", "|---|---|---|---|---|---|---|---|---|---|"]
    detail = []
    s6 = []  # Stage 6 compliance runs get their own table
    for (config, rfp), recs in sorted(groups.items()):
        ok = [r for r in recs if "error" not in r and r.get("outputs")]
        if any("compliance" in r["outputs"] for r in ok) or rfp.startswith("stage6"):
            s6.append((config, rfp, recs, ok))
            continue
        scored = [evalkit.score_run(r["outputs"], pack) for r in ok if "assembly_map" in r["outputs"]]
        rows = [evalkit.parse_assembly_map(r["outputs"])[0] for r in ok if "assembly_map" in r["outputs"]]
        if scored:
            fl = sum(s["planted_flagged"] for s in scored)
            ap = sum(s["planted_applicable"] for s in scored)
            cons = evalkit.consistency(rows)
            lines.append(
                f"| {config} | {rfp} | {len(ok)}/{len(recs)} | {statistics.mean(s['sections'] for s in scored):.0f} "
                f"| {fl}/{ap} ({pct(fl / ap if ap else None)}) | {sum(len(s['bad_citations']) for s in scored)} "
                f"| {sum(len(s['unsupported_not_on_file']) for s in scored)} | {pct(cons.get('status_agreement'))} "
                f"| {median(ok, 'elapsed')} "
                f"| {median(ok, 'tokens')} |")
            for r, s in zip(ok, scored):
                missed = [f"{p['name']} ({p['section']})" for p in s["planted_detail"] if not p["flagged"]]
                detail.append(f"- **{config} / {rfp} / run {r['run']}**: statuses {s['status_counts']}; "
                              f"parse failures {s['parse_failures']}; "
                              f"bad citations {s['bad_citations'] or 'none'}; "
                              f"unusable references cited {s['unusable_references_cited'] or 'none'}; "
                              f"planted gaps missed: {missed or 'none'}")
        else:  # Stage 2 / baseline style outputs
            keyf = KEYS / f"{rfp}.json"
            key = json.loads(keyf.read_text()) if keyf.exists() else None
            if key and ok and all(r.get("app") == "baseline" for r in ok):  # a proposal draft, not a list
                cv = [evalkit.score_coverage(r["outputs"], key) for r in ok]
                extra = (f"key items addressed in the draft {pct(mean_or_none(c['coverage'] for c in cv))}, "
                         f"mandatory {pct(mean_or_none(c['mandatory_coverage'] for c in cv))} "
                         f"(addressed, not checked for compliance)")
                sc = []
            else:
                sc = [evalkit.score_requirements(r["outputs"], key) for r in ok] if key else []
                extra = None
            extra = extra or (f"recall {pct(mean_or_none(s['recall'] for s in sc))}, mandatory recall "
                     f"{pct(mean_or_none(s['mandatory_recall'] for s in sc))}, precision "
                     f"{pct(mean_or_none(s['precision'] for s in sc))}" if sc else "no answer key yet")
            lines.append(f"| {config} | {rfp} | {len(ok)}/{len(recs)} | n/a | n/a | n/a | n/a | n/a "
                         f"| {median(ok, 'elapsed')} "
                         f"| {median(ok, 'tokens')} |")
            detail.append(f"- **{config} / {rfp}**: extraction vs key: {extra}")
    if s6:
        lines += ["", "## Stage 6 compliance checks", "",
                  "| config | input | runs ok/total | status match | verbatim quotes | guardrail notes | parse errors "
                  "| status agreement | median s | median tokens |", "|---|---|---|---|---|---|---|---|---|---|"]
        for config, rfp, recs, ok in s6:
            expf = ROOT / "eval/fixtures" / f"{rfp}.expected.json"
            exp = json.loads(expf.read_text()) if expf.exists() else None
            draft_path = (ok[0].get("inputs", {}).get("draft") if ok else None) or (exp or {}).get("draft")
            draft = (ROOT / draft_path).read_text() if draft_path and (ROOT / draft_path).exists() else ""
            sc = [evalkit.score_compliance(r["outputs"], exp, draft) for r in ok]
            def tot(k):
                n = sum(x[k][0] for x in sc); d = sum(x[k][1] for x in sc)
                return f"{n}/{d} ({pct(n / d if d else None)})" if d else "n/a"
            agree = evalkit.compliance_agreement([x["statuses"] for x in sc])
            lines.append(f"| {config} | {rfp} | {len(ok)}/{len(recs)} | {tot('status_match')} | {tot('quotes')} "
                         f"| {tot('guardrail')} | {sum(x['parse_errors'] for x in sc)} | {pct(agree)} "
                         f"| {median(ok, 'elapsed')} "
                         f"| {median(ok, 'tokens')} |")
            for r, x in zip(ok, sc):
                detail.append(f"- **{config} / {rfp} / run {r['run']}**: statuses {x['statuses']}; "
                              f"wrong: {x['wrong'] or 'none'}; quotes not in draft: {x['bad_quotes'] or 'none'}")
    lines += ["", "## Per-run detail", ""] + detail
    text = "\n".join(lines) + "\n"
    Path(a.out).write_text(text)
    print(text)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--app", required=True, help="stage3 | stage3-hybrid | stage6 | stage2 | stage2-groq | baseline (maps to DIFY_<APP>_KEY)")
    r.add_argument("--rfp", nargs="*", default=[])
    r.add_argument("--input", action="append", default=[], metavar="NAME=FILE",
                   help="send FILE's text as workflow input NAME (repeatable; replaces --rfp, e.g. for stage6)")
    r.add_argument("--name", help="label for --input runs (default: first file's stem)")
    r.add_argument("--all", action="store_true")
    r.add_argument("--runs", type=int, default=1)
    r.add_argument("--config", help="label for the results folder (default: app name)")
    r.add_argument("--sleep", type=float, default=5.0, help="seconds between calls")
    r.add_argument("--timeout", type=int, default=600)
    r.add_argument("--retries", type=int, default=1)
    r.set_defaults(fn=cmd_run)
    s = sub.add_parser("score")
    s.add_argument("--runs-dir", default=str(RUNS))
    s.add_argument("--pack", default=str(ROOT / "firm-packs/meridian"))
    s.add_argument("--out", default=str(ROOT / "eval/results/summary.md"))
    s.set_defaults(fn=cmd_score)
    a = p.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
