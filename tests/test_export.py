"""Export: a saved replay becomes an .xlsx tracker and a .docx draft with highlighted markers (no network)."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

openpyxl = pytest.importorskip("openpyxl")
docx = pytest.importorskip("docx")

from cobalt_basilisk import export as X  # noqa: E402
from cobalt_basilisk.pipeline import Session  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
LOG = ROOT / "eval" / "replays" / "uapb-8-rule11-f.json"


def _session(path=LOG) -> Session:
    spec = importlib.util.spec_from_file_location("export_run", ROOT / "scripts" / "export_run.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.load(path)


def test_xlsx_sheets_and_verdict_join(tmp_path):
    s = _session()
    xlsx, _ = X.export_session(s, tmp_path, source=LOG.name)
    wb = openpyxl.load_workbook(xlsx)
    assert wb.sheetnames == ["Compliance matrix", "Assembly map", "Checklist"]
    m = wb["Compliance matrix"]
    assert m.max_row - 1 == len(s.matrix) and m.freeze_panes == "A2"
    verdicts = {c["id"]: c["status"] for c in s.check}
    for row in m.iter_rows(min_row=2, values_only=True):
        assert row[4] == verdicts.get(row[0], "")  # Stage 6 verdict joined by requirement ID
        assert row[9] is None and row[10] is None  # Owner / Done left blank for the team
    esc = next(r for r in m.iter_rows(min_row=2) if r[4].value == "ESCALATE")
    assert esc[4].fill.fgColor.rgb.endswith(X.RED)
    assert wb["Assembly map"].max_row - 1 == len(s.map_rows)
    assert wb["Checklist"].max_row - 1 == len(s.forms)


def test_docx_banner_markers_and_tables(tmp_path):
    s = _session()
    _, path = X.export_session(s, tmp_path, source=LOG.name)
    d = docx.Document(path)
    text = "\n".join(p.text for p in d.paragraphs)
    assert "NOT FOR SUBMISSION" in text and LOG.name in text
    assert "**" not in text  # bold markup turned into real bold
    red = [r.text for p in d.paragraphs for r in p.runs if r.font.highlight_color == docx.enum.text.WD_COLOR_INDEX.RED]
    yellow = [r.text for p in d.paragraphs for r in p.runs
              if r.font.highlight_color == docx.enum.text.WD_COLOR_INDEX.YELLOW]
    assert any(t.startswith("[[CHECK:") for t in red) and any(t.startswith("[[ESCALATE:") for t in red)
    assert any(t.startswith("[NOT ON FILE:") for t in yellow)
    assert len(d.tables) == 1 and len(d.tables[0].columns) == 5  # F's Schedule table, separator row dropped
    headings = [p.text for p in d.paragraphs if p.style.name.startswith("Heading")]
    assert "Current and Projected Workload" in headings


def test_partial_session_exports(tmp_path):
    """Export works mid-run (Stage 2 only): blank verdicts, a placeholder draft, no crash."""
    log = json.loads(LOG.read_text())
    s = Session(rfp_name="x.pdf", mode="replay")
    s.apply(2, next(e for e in log["events"] if e["stage"] == 2 and e["kind"] == "result")["outputs"])
    xlsx, d = X.export_session(s, tmp_path)
    assert xlsx.name == "x-compliance.xlsx"
    assert all(r[4] in ("", None) for r in openpyxl.load_workbook(xlsx)["Compliance matrix"].iter_rows(min_row=2, values_only=True))
    assert "No draft yet" in "\n".join(p.text for p in docx.Document(d).paragraphs)


def test_matrix_risk_column_from_v2_mandatory(tmp_path):
    s = X.Session(rfp_name="x.pdf", matrix=[
        {"id": "R1", "requirement": "Deliver by 2 PM", "source": "1.4", "type": "submission", "mandatory": True},
        {"id": "R2", "requirement": "Describe experience", "source": "5.2", "mandatory": "false"},
        {"id": "R3", "requirement": "v1 row, no field", "source": "2"}])
    assert [r[1] for r in X.matrix_rows(s)] == ["⚠", "", ""]


def test_risk_flag_trims_post_award_terms():
    from cobalt_basilisk.pipeline import risk_flag
    t = lambda req: {"requirement": req, "type": "terms", "mandatory": True}  # noqa: E731
    assert not risk_flag(t("Maintain Commercial Automobile Liability insurance of $1,000,000"))
    assert not risk_flag(t("Email all invoices referencing Contract number to Accounting"))
    assert risk_flag(t("Unconditionally accept all requirements without taking exception"))
    assert risk_flag(t("Submit any requests for changes to terms with the Offer under Tab 11"))
    assert risk_flag({"requirement": "Maintain insurance", "type": "submission", "mandatory": True})
