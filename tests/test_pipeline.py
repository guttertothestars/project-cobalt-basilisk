"""Headless tests for the GUI's pipeline module (no tkinter, no network)."""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from cobalt_basilisk import pipeline  # noqa: E402


def test_parse_matrix_fenced_and_ids():
    raw = '<think>x</think>```json\n{"requirements": [{"requirement": "A", "source": "p1"}, "B"]}\n```'
    rows = pipeline.parse_matrix({"requirements": raw})
    assert [r["id"] for r in rows] == ["R1", "R2"] and rows[1]["requirement"] == "B"


def test_forms_checklist_from_map():
    rows = [{"required_section": "Cost", "status": "ESCALATE", "custom_work_needed": "price it",
             "gaps": ["NOT ON FILE: travel policy", "NOT FOUND IN EXCERPTS: x"]},
            {"required_section": "Profile", "status": "READY", "gaps": []}]
    items = pipeline.forms_checklist(rows)
    assert [i["status"] for i in items] == ["ESCALATE", "FLAG"]


def test_record_then_replay_roundtrip(tmp_path, monkeypatch=None):
    os.environ["XDG_DATA_HOME"] = str(tmp_path)  # user_dir() on Linux
    s = pipeline.Session(rfp_name="t.txt", rfp_text="RFP", draft="D")
    out2 = {"requirements": json.dumps({"requirements": [{"requirement": "A"}]})}
    s.apply(2, out2)
    s.record(2, "result", outputs=out2, elapsed=1, tokens=10, replayed=False)
    s.record(2, "decision", decision="APPROVE")
    assert s.log_path and s.log_path.exists()
    rp = pipeline.Replay(s.log_path, delay=0)
    rs = rp.session()
    assert rs.mode == "replay" and rs.rfp_text == "RFP"
    got = pipeline.call_stage(2, rs, {}, rp)
    assert got["replayed"] and pipeline.parse_matrix(got["outputs"])[0]["id"] == "R1"
    assert pipeline.Session(mode="replay").stage_inputs(6)["draft"] == ""


def test_stage6_inputs_carry_ids():
    s = pipeline.Session(draft="D")
    s.matrix = [{"id": "R1", "requirement": "A"}]
    body = json.loads(s.stage_inputs(6)["requirements"])
    assert body["requirements"][0]["id"] == "R1"


def test_config_ini_overrides_env(tmp_path):
    env = tmp_path / ".env"
    env.write_text("DIFY_BASE_URL=https://a\nDIFY_STAGE2_KEY=app-env\n")
    ini = tmp_path / "basilisk.ini"
    ini.write_text("[dify]\nstage2_key = app-ini\nstage6_key = app-six\n")
    saved = {k: os.environ.pop(k) for k in list(os.environ) if k.startswith("DIFY_")}
    try:
        cfg = pipeline.load_config(env, ini)
    finally:
        os.environ.update(saved)
    assert cfg["DIFY_STAGE2_KEY"] == "app-ini" and cfg["DIFY_STAGE6_KEY"] == "app-six"
    assert "DIFY_STAGE3_HYBRID_KEY" in pipeline.missing_keys(cfg)


PACK = ROOT / "firm-packs/meridian"


def test_certification_guard_flags_soc2_pass():
    draft = (ROOT / "eval/fixtures/stage6-roswell-draft.txt").read_text()
    rows = [{"id": "R2", "status": "PASS", "evidence": "Meridian was founded in 2013", "fix": "none", "note": ""},
            {"id": "R4", "status": "PASS", "evidence": "Phase 1, data analysis", "fix": "none", "note": ""}]
    out = {r["id"]: r for r in pipeline.certification_guard(rows, draft, PACK)}
    assert out["R2"]["status"] == "FLAG" and "SOC 2" in out["R2"]["note"]
    assert out["R4"]["status"] == "PASS"  # other sections untouched


def test_certification_guard_unmatched_claim_gets_cert_row():
    rows = [{"id": "R1", "status": "PASS", "evidence": "not in the draft"}]
    out = pipeline.certification_guard(rows, "## Security\n\nWe are ISO 27001 certified [SOURCE: firm.yaml].", PACK)
    assert out[0]["status"] == "PASS" and out[-1]["id"] == "CERT" and out[-1]["status"] == "FLAG"


def test_certification_guard_ignores_held_negated_and_markers():
    draft = ("## Profile\n\nTwo staff hold the Certified Enrollment Management Professional credential.\n"
             "It does not claim any third-party security audit or attestation.\n"
             "[[ESCALATE: confirm whether a SOC 2 report is required]]\n")
    assert pipeline.uncited_certifications(draft, PACK) == []
