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
    assert set(inp) == {"section", "sources", "requirements", "notes", "draft_text"} and inp["draft_text"] == ""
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


def test_forms_checklist_merges_map_draft_and_rfp_without_duplicates():
    rows = [{"required_section": "Letter of Transmittal", "status": "ESCALATE", "custom_work_needed": "sign it",
             "gaps": []},
            {"required_section": "Cost", "status": "ESCALATE", "custom_work_needed": "price it",
             "gaps": ["NOT ON FILE: travel policy"]},
            {"required_section": "References", "status": "PARTIAL", "gaps": []},
            {"required_section": "Personnel", "status": "PARTIAL", "gaps": []}]
    draft = ("## Letter of Transmittal\n\n[[ESCALATE: sign it]]\n\n"
             "## Cost\n\n[[ESCALATE: price it]]\n\n- NOT ON FILE: travel policy\n\n"
             "## References\n\nLarkspur [SOURCE: x]. [[ESCALATE: Provide one more client reference]]\n\n"
             "## Personnel\n\n[[TO DRAFT: résumés for each person]] [NOT ON FILE: travel policy] [NOT ON FILE: fax]\n")
    matrix = [{"id": "R1", "requirement": "Submit a Letter of Transmittal signed by an authorized representative."},
              {"id": "R2", "requirement": "Describe the firm's experience."},
              {"id": "R8", "requirement": "Proposals are due no later than 2:00 PM; submit five copies."}]
    items = P.forms_checklist(rows, draft, matrix)
    got = [(i["source"], i["status"], i["item"]) for i in items]
    assert got == [
        ("MAP", "ESCALATE", "Letter of Transmittal"),
        ("MAP", "ESCALATE", "Cost"),
        ("MAP", "FLAG", "Cost: NOT ON FILE: travel policy"),
        ("DRAFT", "ESCALATE", "References: Provide one more client reference"),
        ("DRAFT", "FLAG", "Personnel: write this section"),
        ("DRAFT", "FLAG", "Personnel: NOT ON FILE: fax"),          # travel policy already listed from the map
        ("RFP R8", "ESCALATE", "R8: Proposals are due no later than 2:00 PM; submit five copies."),
    ]  # R1 is covered by the transmittal row; R2 is not a forms/logistics requirement


def test_forms_checklist_reads_padded_markers():
    draft = "## Approach\n\nText [ NOT ON FILE: registrar staffing ] and [[ ESCALATE : confirm visits ]]\n"
    items = P.forms_checklist([{"required_section": "Approach", "status": "PARTIAL", "gaps": []}], draft, [])
    assert [i["item"] for i in items] == ["Approach: NOT ON FILE: registrar staffing", "Approach: confirm visits"]


def test_session_refreshes_forms_when_draft_arrives():
    s = P.Session(map_rows=[{"required_section": "References", "status": "PARTIAL", "gaps": []}])
    s.refresh_forms()
    assert s.forms == []
    s.apply(4, {"draft": "## References\n\n[[ESCALATE: one more reference]]\n", "sections": []})
    assert [i["source"] for i in s.forms] == ["DRAFT"]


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


def test_stage6_sources_only_for_drafted_sections_and_deduplicated():
    chunk = ("## Profile\n\nFounded 2013 [SOURCE: firm.yaml]. Ohio [SOURCE: firm.yaml; SOURCE: library/form-answers.md]\n\n"
             "## Approach\n\nPasted text\n\n[SOURCE: library/methodology-sem-planning.md]\n\n"
             "## References\n\nLarkspur [ SOURCE: case-studies/larkspur-valley-sem-plan.md ]\n")
    src = P.stage6_sources(chunk, {"profile", "references"}, PACK)
    import re
    assert re.findall(r"(?m)^SOURCE: (.*)", src) == ["firm.yaml", "library/form-answers.md",
                                                       "case-studies/larkspur-valley-sem-plan.md"]
    assert "SYNTHETIC" not in src and "reference_available" not in src  # stamp and frontmatter stripped
    assert P.stage6_sources(chunk, set(), PACK) == ""  # nothing drafted: v1 behaviour


def test_merge_checks_unsupported_demotes_pass():
    a = [{"id": "R2", "status": "PASS"}]
    b = [{"id": "R2", "status": "PASS", "note": "GUARDRAIL: x | UNSUPPORTED: four service lines (firm.yaml)"}]
    m = P.merge_checks([a, b])[0]
    assert m["status"] == "FLAG" and m["note"] == "GUARDRAIL: x | UNSUPPORTED: four service lines (firm.yaml)"


def test_claim_check_markers_reach_stage5():
    items = P.parse_unsupported('[{"claim": "four service lines", "why": "firm.yaml lists three"}, {"claim": " "}]')
    assert items == [{"claim": "four service lines", "why": "firm.yaml lists three"}]
    assert P.parse_unsupported("not json")[0]["claim"].startswith("(claim check output unreadable")
    draft = "## Profile\n\nWe offer four service lines [SOURCE: firm.yaml].\n\n" + P.check_markers(items) + "\n"
    forms = P.forms_checklist([{"required_section": "Profile", "status": "READY", "gaps": []}], draft, [])
    assert [(f["source"], f["status"]) for f in forms] == [("CLAIM CHECK", "FLAG")]
    assert "four service lines" in forms[0]["item"] and "firm.yaml lists three" in forms[0]["item"]


def test_stage4_result_replays():
    s = P.Session(map_rows=ROWS)
    s.apply(4, {"draft": "## X\n\nbody\n", "sections": [{"index": 2, "section": "Profile", "text": "T"}]})
    assert s.draft == "## X\n\nbody\n" and s.drafted == {2: "T"}


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)


METHODS = ["library/methodology-sem-planning.md", "library/methodology-registrar-ops-review.md",
           "library/methodology-enrollment-staffing-study.md"]
SEM_RFP = "Address plan development and initial implementation of a strategic enrollment plan. Provide staff resumes."


def test_offtopic_methods_keeps_only_the_rfps_service_line():
    assert sorted(P.offtopic_methods(["firm.yaml"] + METHODS, PACK, SEM_RFP)) == sorted(METHODS[1:])
    # nothing dropped: no RFP text, or an RFP that matches none of them
    assert P.offtopic_methods(METHODS, PACK, "") == []
    # a section citing ONLY an off-topic methodology loses it too (compared with the best match in the whole pack)
    assert P.offtopic_methods(METHODS[1:2], PACK, SEM_RFP) == METHODS[1:2]
    assert P.offtopic_methods(METHODS[:1], PACK, SEM_RFP) == []
    assert P.offtopic_methods(METHODS, PACK, "Provide janitorial services.") == []
    # an RFP asking for two service lines keeps both
    both = "Develop a strategic enrollment plan and conduct a staffing study of enrollment offices (staffing levels)."
    assert P.offtopic_methods(METHODS, PACK, both) == ["library/methodology-registrar-ops-review.md"]


def test_section_inputs_drops_offtopic_methods_with_a_note():
    row = {"required_section": "Project Approach", "status": "PARTIAL", "what_it_requires": "plan development",
           "library_blocks": METHODS, "custom_work_needed": "Integrate.", "gaps": []}
    inp = P.section_inputs(row, MATRIX, PACK, [], SEM_RFP)
    assert "SOURCE: library/methodology-sem-planning.md" in inp["sources"]
    assert "registrar-ops-review" not in inp["sources"] and "staffing-study" not in inp["sources"]
    assert "Not sent:" in inp["notes"] and "NOT ON FILE" in inp["notes"]
    # without RFP text (the claim-check test rebuilding old inputs) every cited file is still sent
    old = P.section_inputs(row, MATRIX, PACK, [])
    assert all(f"SOURCE: {m}" in old["sources"] for m in METHODS) and "Not sent" not in old["notes"]


def test_parse_unsupported_ignores_bare_markers():
    raw = json.dumps([{"claim": "[NOT ON FILE: internal process review]", "why": "not in sources"},
                      {"claim": "[[ESCALATE: third reference]].", "why": "x"},
                      {"claim": "contact details held by Meridian", "why": "source does not say so"}])
    assert [c["claim"] for c in P.parse_unsupported(raw)] == ["contact details held by Meridian"]


def test_pasted_rows_skip_offtopic_methods_with_a_marker():
    row = {"required_section": "Project Approach", "status": "READY", "what_it_requires": "plan development",
           "library_blocks": METHODS[:1] + METHODS[2:], "custom_work_needed": "none", "gaps": []}
    d = P.assemble_draft([row], {}, PACK, SEM_RFP)
    assert "Strategic enrollment management" in d and "Workload baseline" not in d
    assert '[NOT ON FILE: left out the "Enrollment services and staffing study" methodology' in d
    items = P.forms_checklist([row], d)
    assert any("staffing study" in i["item"] and i["source"] == "DRAFT" for i in items)
    # without RFP text every cited block is pasted, as before
    assert "Workload baseline" in P.assemble_draft([row], {}, PACK)


def test_parse_unsupported_ignores_wrapped_markers_and_marker_text():
    section = "Discovery ... [NOT ON FILE: internal process review]\nResume: [NOT ON FILE: full resume for A]"
    raw = json.dumps([{"claim": "Resume: [NOT ON FILE: full resume for A]", "why": "no resume"},
                      {"claim": "internal process review", "why": "not in sources"},
                      {"claim": "We run focus groups [NOT ON FILE: survey tool] with every client", "why": "x"}])
    assert [c["claim"] for c in P.parse_unsupported(raw, section)] == [
        "We run focus groups [NOT ON FILE: survey tool] with every client"]


def test_checklist_dedupes_short_word_gaps():
    rows = [{"required_section": "Profile", "status": "READY", "library_blocks": [], "gaps": ["NOT ON FILE: Fax"]}]
    items = P.forms_checklist(rows, "## Profile\n\nFax: [NOT ON FILE: Fax]\n")
    assert len([i for i in items if "Fax" in i["item"]]) == 1


def test_section_requirements_ignore_filler_verbs():
    row = {"required_section": "Project Approach and Methodology", "status": "PARTIAL",
           "what_it_requires": "Describe how data analysis and plan development will be performed.",
           "library_blocks": [], "custom_work_needed": "x", "gaps": []}
    matrix = [{"id": "R4", "requirement": "Detail the Project Approach and Methodology: data analysis, plan development."},
              {"id": "R5", "requirement": "Provide at least three references for similar contracts performed within the last three years."}]
    assert [r["id"] for r in json.loads(P.section_inputs(row, matrix, PACK, [])["requirements"])] == ["R4"]


def test_parse_unsupported_ignores_marker_table_rows_and_gap_admissions():
    raw = json.dumps([
        {"claim": "Discovery | [NOT ON FILE: start date] – [NOT ON FILE: end date]", "why": "no dates"},
        {"claim": "Specific experience with land-grant institutions is not documented in the source files", "why": "x"},
        {"claim": "We have no additional commitments that would limit capacity", "why": "no source"}])
    assert [c["claim"] for c in P.parse_unsupported(raw)] == ["We have no additional commitments that would limit capacity"]


def test_parse_unsupported_ignores_gap_admission_wordings():
    # uapb-8-d (2026-11-23): four true admissions the drafter wrote in its own words, plus two real inventions
    raw = json.dumps([
        {"claim": "the specific list of ongoing engagements is not documented in the provided files", "why": "x"},
        {"claim": "The policy does not list an aggregate limit of $2,000,000; that information is not on file", "why": "x"},
        {"claim": "Automobile liability coverage is not documented in the available insurance summary", "why": "x"},
        {"claim": "Coverage that meets Arkansas statutory requirements is not shown in the source files", "why": "x"},
        {"claim": "The KPI framework and selection process are not detailed in the available excerpts", "why": "x"},
        {"claim": "Our current client roster occupies a portion of that capacity", "why": "not in sources"},
        {"claim": "Travel costs are not provided by the client", "why": "x"}])
    assert [c["claim"] for c in P.parse_unsupported(raw)] == [
        "Our current client roster occupies a portion of that capacity", "Travel costs are not provided by the client"]
