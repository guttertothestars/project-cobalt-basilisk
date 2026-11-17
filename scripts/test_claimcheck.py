"""Test the Stage 4 claim check on saved drafts with KNOWN inventions (check-only mode: draft_text filled, no redraft).

    python scripts/test_claimcheck.py            # 7 sections: 5 with known inventions + 2 clean controls

Each saved draft is a run log in eval/replays/. The claim check gets the same sources the drafter had (section_inputs).
Results: eval/results/claimcheck/<run>.json. A known invention counts as caught if any reported claim matches its pattern;
every other reported claim is printed for a person to judge (false alarm or a real catch we did not know about).
Cost: about 3K Groq tokens per section.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cobalt_basilisk import pipeline as P  # noqa: E402

# (saved draft, section, known inventions as {label: regex}); empty dict = clean control
CASES = [
    ("full-v3", "Profile of the Firm", {"fourth service line": r"four service lines|related consulting"}),
    ("full-v3", "Project Approach and Methodology", {"on-site support promise": r"on.site support"}),
    ("rule9-a", "Profile of the Firm", {"fourth service line": r"four service lines|related consulting"}),
    ("rule9-a", "Project Approach and Methodology",
     {"registrar staffing": r"registrar reviews are staffed|same partner lead and a consultant"}),
    ("rule9-b", "Project Approach and Methodology",
     {"registrar staffing roles": r"inventory specialist|systems analyst"}),
    ("rule9-b", "Profile of the Firm", {}),
    ("rule9-b", "References", {}),
]


def main() -> None:
    cfg = P.load_config()
    key = cfg.get("DIFY_STAGE4_KEY")
    if not key:
        sys.exit("DIFY_STAGE4_KEY missing")
    out_dir = ROOT / "eval/results/claimcheck"
    out_dir.mkdir(parents=True, exist_ok=True)
    results, caught, known, alarms, tokens = [], 0, 0, 0, 0
    for run, section, inventions in CASES:
        r = P.Replay(ROOT / f"eval/replays/roswell-7-{run}.json")
        s = r.session()
        for n in (2, 3, 4):
            s.apply(n, r.next_result(n)["outputs"])
        i = next(i for i in s.drafted if s.map_rows[i].get("required_section") == section)
        inputs = P.section_inputs(s.map_rows[i], s.matrix, P.firm_pack(cfg), [])
        inputs["draft_text"] = s.drafted[i]
        data = P._run_paced(key, inputs, cfg, progress=print, expect=4000)
        found = P.parse_unsupported((data.get("outputs") or {}).get("unsupported"))
        tokens += data.get("total_tokens") or 0
        hits = {lab: any(re.search(rx, f["claim"] + " " + f["why"], re.I) for f in found) for lab, rx in inventions.items()}
        other = [f for f in found if not any(re.search(rx, f["claim"] + " " + f["why"], re.I) for rx in inventions.values())]
        caught += sum(hits.values())
        known += len(hits)
        alarms += len(other)
        results.append({"run": run, "section": section, "tokens": data.get("total_tokens"), "known": hits,
                        "reported": found, "other": other})
        print(f"\n== {run} / {section}  ({data.get('total_tokens')} tokens)")
        for lab, ok in hits.items():
            print(f"   known invention [{lab}]: {'CAUGHT' if ok else 'MISSED'}")
        for f in other:
            print(f"   other: \"{f['claim']}\" ({f['why']})")
    summary = {"caught": caught, "known": known, "other_claims": alarms, "tokens": tokens}
    (out_dir / "results.json").write_text(json.dumps({"summary": summary, "cases": results}, indent=2))
    print(f"\nCaught {caught}/{known} known inventions; {alarms} other claims to judge; {tokens} tokens.")
    print(f"Saved {out_dir.relative_to(ROOT) / 'results.json'}")


if __name__ == "__main__":
    main()
