"""Stage 4 assembly/drafting plan and Stage 6 split/merge (offline; no Dify calls)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cobalt_basilisk import pipeline as P  # noqa: E402

PACK = P.FIRM_PACK
ROWS = [
    {"required_section": "Letter of Transmittal", "status": "ESCALATE", "library_blocks": [],
     "custom_work_needed": "A person must write and sign it.", "gaps": []},
    {"required_section": "Project Approach", "status": "READY", "what_it_requires": "data analysis",
     "library_blocks": ["library/methodology-sem-planning.md"], "custom_work_needed": "none", "gaps": []},
    {"required_section": "Profile of the Firm", "status": "READY", "what_it_requires": "size and history",
     "library_blocks": ["firm.yaml"], "custom_work_needed": "none", "gaps": []},
    {"required_section": "References", "status": "PARTIAL", "what_it_requires": "three references",
     "library_blocks": ["case-studies/larkspur-valley-sem-plan.md", "../../.env"],
     "custom_work_needed": "Supply one more reference.", "gaps": ["NOT FOUND IN EXCERPTS: third reference"]},
]
MATRIX = [{"id": "R1", "requirement": "Provide three references for similar contracts."},
          {"id": "R2", "requirement": "Describe the firm's size and history."}]


def test_plan_skips_ready_prose_and_escalate():
    assert P.stage4_plan(ROWS, {}, 4, redraft=False) == [2, 3]
    assert P.stage4_plan(ROWS, {2: "x"}, 4, redraft=False) == [3]
    assert P.stage4_plan(ROWS, {2: "x"}, 4, redraft=True) == [2, 3]
    assert P.stage4_plan(ROWS, {}, 1, redraft=False) == [2]


def test_assembly_reuses_library_and_marks_placeholders():
    d = P.assemble_draft(ROWS, {2: "We are Meridian [SOURCE: firm.yaml]."}, PACK)
    assert [ln for ln in d.splitlines() if ln.startswith("## ")] == [
        "## Letter of Transmittal", "## Project Approach", "## Profile of the Firm", "## References"]
    assert "[[ESCALATE: A person must write and sign it.]]" in d
    assert "[SOURCE: library/methodology-sem-planning.md]" in d
    assert "SYNTHETIC" not in d and "last_reviewed" not in d  # stamp and frontmatter stripped
    assert "We are Meridian [SOURCE: firm.yaml]." in d
    assert "[[TO DRAFT: Supply one more reference.]]" in d and "- NOT FOUND IN EXCERPTS: third reference" in d
    assert "TO DRAFT: none" not in d


def test_section_inputs_only_send_pack_files_and_matching_requirements():
    inp = P.section_inputs(ROWS[3], MATRIX, PACK, ["R1 [FLAG]: add a third reference"])
    assert set(inp) == {"section", "sources", "requirements", "notes"}
    assert "SOURCE: firm.yaml" in inp["sources"] and "SOURCE: case-studies/larkspur-valley-sem-plan.md" in inp["sources"]
    assert ".env" not in inp["sources"]  # paths escaping the pack are ignored
    assert [r["id"] for r in json.loads(inp["requirements"])] == ["R1"]
    assert "third reference" in inp["notes"]
    assert all(len(v) <= P.SOURCES_CAP for v in inp.values())


def test_references_get_every_usable_reference_and_exact_count():
    refs = P.usable_references(PACK)
    assert refs == ["case-studies/larkspur-valley-sem-plan.md", "case-studies/northgate-staffing-study.md"]
    inp = P.section_inputs(ROWS[3], MATRIX, PACK, [])  # map cited only Larkspur
    assert "SOURCE: case-studies/northgate-staffing-study.md" in inp["sources"]
    assert inp["sources"].count("SOURCE: case-studies/larkspur-valley-sem-plan.md") == 1
    assert inp["notes"].startswith("Usable references on file: 2 ")
    other = P.section_inputs(ROWS[1], MATRIX, PACK, [])
    assert "northgate" not in other["sources"] and other["notes"] == ""


def test_clean_text_strips_think_and_fences():
    assert P.clean_text("<think>hmm</think>\n```markdown\nBody\n```") == "Body"


def test_split_draft_keeps_sections_whole():
    secs = [f"## S{i}\n\n" + "x" * 3000 + "\n\n" for i in range(5)]
    chunks = P.split_draft("".join(secs), limit=7000)
    assert "".join(chunks) == "".join(secs)
    assert all(len(c) <= 7000 for c in chunks) and len(chunks) == 3
    assert P.split_draft("short") == ["short"]


def test_merge_checks_escalate_wins_then_best_status():
    a = [{"id": "R1", "status": "MISSING"}, {"id": "R2", "status": "PASS"},
         {"id": "R3", "status": "FLAG", "note": "GUARDRAIL: price"}]
    b = [{"id": "R1", "status": "FLAG"}, {"id": "R2", "status": "ESCALATE"},
         {"id": "R3", "status": "PASS", "note": "GUARDRAIL: signature"}, {"id": None, "status": "PARSE_ERROR"}]
    m = {r["id"]: r for r in P.merge_checks([a, b])}
    assert m["R1"]["status"] == "FLAG" and m["R2"]["status"] == "ESCALATE" and m["R3"]["status"] == "PASS"
    assert m["R3"]["note"] == "GUARDRAIL: price | GUARDRAIL: signature"
    assert None in m  # parse errors are kept


def test_stage4_result_replays():
    s = P.Session(map_rows=ROWS)
    s.apply(4, {"draft": "## X\n\nbody\n", "sections": [{"index": 2, "section": "Profile", "text": "T"}]})
    assert s.draft == "## X\n\nbody\n" and s.drafted == {2: "T"}


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
