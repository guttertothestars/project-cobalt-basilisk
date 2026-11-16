"""Pipeline state for the GUI: stages, config, Dify calls, output parsing, and the run log (record + replay).

No tkinter here, so it can be tested headless. The GUI owns the human gates; this module just knows
what each stage needs, how to call it, how to read its output, and how to write/replay a JSON run log.
"""
from __future__ import annotations

import configparser
import datetime as dt
import json
import os
import platform
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import evalkit
from .dify_client import extract_json, run_workflow

# ---------------------------------------------------------------- stages


@dataclass(frozen=True)
class Stage:
    n: int
    name: str
    title: str
    app: str | None        # env-var stem: DIFY_<APP>_KEY; None = local step, no model call
    blurb: str


STAGES = [
    Stage(1, "INTAKE", "Load the RFP", None, "Load a text, PDF or Word RFP. Check the extracted text looks complete."),
    Stage(2, "MATRIX", "Compliance matrix", "STAGE2", "Extract every requirement the firm must meet."),
    Stage(3, "MAP", "Assembly map", "STAGE3_HYBRID", "Map each required section to library blocks; flag gaps."),
    Stage(4, "DRAFT", "Draft", None, "Stage 4 drafting is not built yet: load or paste the draft to check."),
    Stage(5, "FORMS", "Forms and sign-offs", None, "Everything a person must complete, sign or price (from the map)."),
    Stage(6, "CHECK", "Compliance check", "STAGE6", "Check the draft against every requirement: PASS / FLAG / MISSING / ESCALATE."),
]

# status -> LED colour group used by the GUI
LED = {
    "READY": "ok", "PASS": "ok",
    "PARTIAL": "warn", "FLAG": "warn",
    "CUSTOM": "bad", "MISSING": "bad", "PARSE_ERROR": "bad",
    "ESCALATE": "human",
}

# ---------------------------------------------------------------- config


def user_dir() -> Path:
    """Per-user folder for basilisk.ini and run logs (outside the repo)."""
    system = platform.system()
    if system == "Windows":
        base = Path(os.environ.get("APPDATA", Path.home()))
    elif system == "Darwin":
        base = Path.home() / "Library/Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
    d = base / "basilisk"
    d.mkdir(parents=True, exist_ok=True)
    return d


INI_KEYS = {"base_url": "DIFY_BASE_URL", "stage2_key": "DIFY_STAGE2_KEY",
            "stage3_key": "DIFY_STAGE3_HYBRID_KEY", "stage6_key": "DIFY_STAGE6_KEY"}


def load_config(env_file: Path | None = None, ini_file: Path | None = None) -> dict:
    """Settings from (lowest to highest priority): .env in the repo/cwd, basilisk.ini in the user folder, real env vars.
    basilisk.ini format:  [dify]  base_url = ...  stage2_key = app-...  stage3_key = app-...  stage6_key = app-..."""
    cfg: dict[str, str] = {}
    for p in [env_file] if env_file else [Path.cwd() / ".env", Path(__file__).resolve().parents[2] / ".env"]:
        if p and p.exists():
            for line in p.read_text().splitlines():
                line = line.split("#", 1)[0].strip()
                if "=" in line:
                    k, v = line.split("=", 1)
                    if v.strip():
                        cfg[k.strip()] = v.strip()
            break
    ini = ini_file or user_dir() / "basilisk.ini"
    if ini.exists():
        cp = configparser.ConfigParser()
        cp.read(ini)
        if cp.has_section("dify"):
            for k, env in INI_KEYS.items():
                if cp.get("dify", k, fallback="").strip():
                    cfg[env] = cp.get("dify", k).strip()
    for k, v in os.environ.items():
        if k.startswith("DIFY_") and v:
            cfg[k] = v
    return cfg


def missing_keys(cfg: dict) -> list[str]:
    need = ["DIFY_BASE_URL"] + [f"DIFY_{s.app}_KEY" for s in STAGES if s.app]
    return [k for k in need if not cfg.get(k)]

# ---------------------------------------------------------------- inputs


def read_document(path: Path) -> str:
    """Text from .txt/.md, .pdf (pdfplumber) or .docx (python-docx). Scanned PDFs are out of scope."""
    suffix = path.suffix.lower()
    if suffix in (".txt", ".md", ".json"):
        return path.read_text(errors="replace")
    if suffix == ".pdf":
        try:
            import pdfplumber
        except ImportError as e:
            raise RuntimeError("Reading PDFs needs pdfplumber (pip install pdfplumber).") from e
        with pdfplumber.open(path) as doc:
            return "\n".join(page.extract_text() or "" for page in doc.pages)
    if suffix == ".docx":
        try:
            import docx
        except ImportError as e:
            raise RuntimeError("Reading .docx needs python-docx (pip install python-docx).") from e
        return "\n".join(p.text for p in docx.Document(str(path)).paragraphs)
    raise RuntimeError(f"Unsupported file type: {suffix} (use .txt, .pdf or .docx)")

# ---------------------------------------------------------------- output parsing


def parse_matrix(outputs: dict) -> list[dict]:
    """Stage 2 output -> rows with id, requirement, source."""
    raw = outputs.get("requirements")
    data = extract_json(raw) if isinstance(raw, str) else raw
    reqs = data.get("requirements", []) if isinstance(data, dict) else (data or [])
    rows = []
    for i, r in enumerate(reqs):
        r = r if isinstance(r, dict) else {"requirement": str(r)}
        rows.append(dict(r, id=r.get("id") or f"R{i + 1}"))
    return rows


def parse_map(outputs: dict) -> list[dict]:
    rows, _ = evalkit.parse_assembly_map(outputs)
    return rows


def parse_check(outputs: dict) -> list[dict]:
    rows, bad = evalkit.parse_compliance(outputs)
    return rows + [{"id": "?", "status": "PARSE_ERROR", "fix": "a batch came back unreadable; re-run"}] * bad


def forms_checklist(map_rows: list[dict]) -> list[dict]:
    """Stage 5 stub: what a person must do, from the assembly map (no model call)."""
    items = []
    for r in map_rows:
        sec = r.get("required_section", "?")
        if str(r.get("status", "")).upper() == "ESCALATE":
            items.append({"item": sec, "why": r.get("custom_work_needed") or "escalated", "status": "ESCALATE"})
        for g in r.get("gaps") or []:
            if "NOT ON FILE" in str(g).upper():
                items.append({"item": f"{sec}: {g}", "why": "not on file; a person must supply or decide", "status": "FLAG"})
    return items

# ---------------------------------------------------------------- session + run log


@dataclass
class Session:
    """Everything the GUI knows about one RFP run. Saved as the run log after every event."""
    rfp_name: str = ""
    rfp_text: str = ""
    matrix: list[dict] = field(default_factory=list)
    map_rows: list[dict] = field(default_factory=list)
    draft: str = ""
    forms: list[dict] = field(default_factory=list)
    check: list[dict] = field(default_factory=list)
    approved: dict[int, str] = field(default_factory=dict)  # stage -> APPROVE | ESCALATE
    events: list[dict] = field(default_factory=list)
    mode: str = "live"
    log_path: Path | None = None

    # --- run log
    def _now(self) -> str:
        return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")

    def record(self, stage: int, kind: str, **data) -> None:
        self.events.append({"stage": stage, "kind": kind, "ts": self._now(), **data})
        self.save()

    def to_json(self) -> dict:
        return {"basilisk_run_log": 1, "mode": self.mode, "rfp_name": self.rfp_name, "rfp_text": self.rfp_text,
                "draft": self.draft, "approved": {str(k): v for k, v in self.approved.items()}, "events": self.events}

    def save(self) -> None:
        if self.mode != "live":
            return  # replays never overwrite the log they came from
        if self.log_path is None:
            stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
            safe = "".join(c if c.isalnum() else "-" for c in (self.rfp_name or "rfp"))[:40]
            self.log_path = user_dir() / "runs" / f"{stamp}_{safe}.json"
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.log_path.write_text(json.dumps(self.to_json(), indent=2))

    # --- applying results (same code path for live and replay)
    def apply(self, stage: int, outputs: dict) -> None:
        if stage == 2:
            self.matrix = parse_matrix(outputs)
        elif stage == 3:
            self.map_rows = parse_map(outputs)
            self.forms = forms_checklist(self.map_rows)
        elif stage == 6:
            self.check = parse_check(outputs)

    def stage_inputs(self, stage: int) -> dict:
        if stage in (2, 3):
            return {"rfp_text": self.rfp_text}
        if stage == 6:
            return {"requirements": json.dumps({"requirements": self.matrix}), "draft": self.draft}
        raise ValueError(f"stage {stage} has no model call")


def call_stage(stage: int, session: Session, cfg: dict, replay: "Replay | None" = None) -> dict:
    """Run one model stage. Live: call Dify. Replay: return the next recorded result for that stage.
    Returns {"outputs", "elapsed", "tokens", "replayed"}. Blocking: run it on a worker thread."""
    if replay is not None:
        ev = replay.next_result(stage)
        time.sleep(min(2.0, replay.delay))  # let the reels spin; replays are otherwise instant
        return {"outputs": ev["outputs"], "elapsed": ev.get("elapsed"), "tokens": ev.get("tokens"), "replayed": True}
    st = STAGES[stage - 1]
    key = cfg.get(f"DIFY_{st.app}_KEY")
    if not key or not cfg.get("DIFY_BASE_URL"):
        raise RuntimeError(f"No Dify key for stage {stage} (DIFY_{st.app}_KEY). Add it to .env or basilisk.ini.")
    data = run_workflow(key, session.stage_inputs(stage), base_url=cfg["DIFY_BASE_URL"], timeout=900, retries=1)
    return {"outputs": data.get("outputs") or {}, "elapsed": data.get("elapsed_time"),
            "tokens": data.get("total_tokens"), "replayed": False}


class Replay:
    """Plays back a saved run log: each stage call returns that stage's next recorded result, in order."""

    def __init__(self, path: Path, delay: float = 1.2):
        self.path = Path(path)
        self.log = json.loads(self.path.read_text())
        if "basilisk_run_log" not in self.log:
            raise ValueError(f"{path} is not a Basilisk run log")
        self.delay = delay
        self._cursor: dict[int, int] = {}

    def results(self, stage: int) -> list[dict]:
        return [e for e in self.log["events"] if e["stage"] == stage and e["kind"] == "result"]

    def next_result(self, stage: int) -> dict:
        res = self.results(stage)
        if not res:
            raise RuntimeError(f"This run log has no recorded result for stage {stage}.")
        i = self._cursor.get(stage, 0)
        self._cursor[stage] = i + 1
        return res[min(i, len(res) - 1)]  # past the end: repeat the last one

    def session(self) -> Session:
        return Session(rfp_name=self.log.get("rfp_name", ""), rfp_text=self.log.get("rfp_text", ""),
                       draft=self.log.get("draft", ""), mode="replay")
