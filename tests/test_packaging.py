"""Packaging helpers: settings saved without a text editor, bundled files found, self-test passes from source."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from cobalt_basilisk import pipeline as P  # noqa: E402


def test_save_ini_round_trip_and_blank_removes(tmp_path):
    ini = tmp_path / "basilisk.ini"
    P.save_ini({"base_url": " https://api.dify.ai/v1 ", "stage2_key": "app-two", "stage6_key": "app-six"}, ini)
    cfg = P.load_config(env_file=tmp_path / "none.env", ini_file=ini)
    assert cfg["DIFY_BASE_URL"] == "https://api.dify.ai/v1" and cfg["DIFY_STAGE2_KEY"] == "app-two"
    P.save_ini({"base_url": "https://api.dify.ai/v1", "stage2_key": "", "stage6_key": "app-six"}, ini)
    cfg = P.load_config(env_file=tmp_path / "none.env", ini_file=ini)
    assert "DIFY_STAGE2_KEY" not in cfg and cfg["DIFY_STAGE6_KEY"] == "app-six"


def test_bundled_paths_resolve_from_source():
    assert P.app_root() == Path(__file__).resolve().parents[1]
    assert (P.FIRM_PACK / "firm.yaml").exists()
    assert (P.demo_dir() / "roswell-7-cc.json").exists()


def test_selftest_from_source():
    pytest.importorskip("openpyxl")
    from cobalt_basilisk.gui import selftest
    r = selftest()
    assert r["ok"] and not r["frozen"] and r["demos"] > 0
