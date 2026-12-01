"""Run: python tests/test_evalkit.py   (plain asserts; no network)"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from cobalt_basilisk import evalkit  # noqa: E402

pack = evalkit.Pack(ROOT / "firm-packs/meridian")
rec = json.loads((ROOT / "eval/fixtures/runs/fixture/roswell-7__run1.json").read_text())
s = evalkit.score_run(rec["outputs"], pack)

assert s["sections"] == 7 and s["parse_failures"] == 0
assert s["bad_citations"] == [], s["bad_citations"]
by = {(p["gap"], p["section"]): p["flagged"] for p in s["planted_detail"]}
assert by[(4, "References")] is True            # shortfall of references caught
assert by[(9, "Campaign Contribution Form")] is True
assert by[(9, "Letter of Transmittal")] is True
assert by[(7, "Cost")] is False                 # known miss: no ESCALATE, no travel gap
assert s["unusable_references_cited"] == []

# invented citation and disallowed template are both caught
bad = {"assembly_map": [json.dumps({"required_section": "X", "what_it_requires": "x", "library_blocks":
       ["templates/cover-letter.md", "bios/nobody.md", "library/rate-card.md"], "gaps": [], "status": "DONE"})]}
b = evalkit.score_run(bad, pack)
assert len(b["bad_citations"]) == 2 and b["bad_status"], b

# think block / fence tolerated, garbage counted
messy = {"assembly_map": ["<think>hmm</think>```json\n{\"required_section\":\"A\",\"library_blocks\":[],\"gaps\":[],\"status\":\"READY\"}\n```", "not json"]}
rows, bad = evalkit.parse_assembly_map(messy)
assert len(rows) == 1 and bad == 1

# consistency: identical runs agree
r1, _ = evalkit.parse_assembly_map(rec["outputs"])
assert evalkit.consistency([r1, r1])["status_agreement"] == 1.0
print("ok")

# Stage 2 scoring against a tiny key
key = {"requirements": [{"id": "R1", "text": "signed letter of transmittal", "mandatory": True},
                        {"id": "R2", "text": "three references last three years", "mandatory": True},
                        {"id": "R3", "text": "campaign contribution form", "mandatory": False}]}
out = {"text": "```json\n{\"requirements\": [{\"requirement\": \"Include a signed letter of transmittal\"}, {\"requirement\": \"Provide at least three references from the last three years\"}, {\"requirement\": \"Font must be Arial\"}]}\n```"}
q = evalkit.score_requirements(out, key)
assert q["recall"] == 2 / 3 and q["mandatory_recall"] == 1.0 and q["missed"] == ["R3"], q
assert abs(q["precision"] - 2 / 3) < 1e-9, q
print("ok stage2")
draft = {"text": "# Letter\nWe enclose a signed letter of transmittal.\n\n## References\nSee section C.\nFont is Arial."}
c = evalkit.score_coverage(draft, key)
assert c["missed"] == ["R2", "R3"] and c["mandatory_coverage"] == 0.5 and abs(c["coverage"] - 1 / 3) < 1e-9, c
print("ok coverage")


def test_score_compliance_against_expected():
    import json
    root = Path(__file__).resolve().parents[1]
    exp = json.loads((root / "eval/fixtures/stage6-roswell.expected.json").read_text())
    draft = (root / exp["draft"]).read_text()
    rows = [
        {"id": "R1", "status": "ESCALATE", "evidence": "/s/ Helen Okafor-Reyes", "note": "GUARDRAIL: signature mark"},
        {"id": "R2", "status": "PASS", "evidence": "Meridian holds a SOC 2 Type II attestation"},  # wrong status
        {"id": "R3", "status": "MISSING", "evidence": ""},
        {"id": "R4", "status": "PASS", "evidence": "we support the first 90 days"},
        {"id": "R5", "status": "FLAG", "evidence": "Northgate staffing study"},
        {"id": "R6", "status": "ESCALATE", "evidence": "a total fixed fee of $90,000", "note": ""},  # bad quote, no note
        {"id": "R7", "status": "ESCALATE", "evidence": ""},
    ]
    out = {"compliance": [json.dumps(r) for r in rows] + ['{"status": "PARSE_ERROR", "raw": "x"}']}
    s = evalkit.score_compliance(out, exp, draft)
    assert s["status_match"] == (6, 7)
    assert s["wrong"] == ["R2: got PASS, want FLAG"]
    assert s["quotes"] == (4, 5) and s["bad_quotes"] == ["R6"]
    assert s["guardrail"] == (1, 2)
    assert s["parse_errors"] == 1
    assert evalkit.compliance_agreement([s["statuses"], dict(s["statuses"], R2="FLAG")]) == 6 / 7
