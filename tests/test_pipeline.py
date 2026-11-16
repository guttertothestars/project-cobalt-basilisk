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
