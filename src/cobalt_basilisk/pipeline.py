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
import re
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import evalkit
from .dify_client import DifyError, extract_json, run_workflow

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
    Stage(4, "DRAFT", "Draft", "STAGE4", "Library text reused as written; the model drafts only the sections that need it."),
    Stage(5, "FORMS", "Forms and sign-offs", None, "Everything a person must complete, sign, price or supply: from the map, the draft and the RFP."),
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


def app_root() -> Path:
    """Where bundled files live: the repo when run from source, the unpacked bundle when frozen by PyInstaller."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parents[2]


def demo_dir() -> Path:
    """Recorded demo takes shipped with the app (replay needs no keys and no network)."""
    return app_root() / "eval" / "replays"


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
            "stage3_key": "DIFY_STAGE3_HYBRID_KEY", "stage4_key": "DIFY_STAGE4_KEY", "stage6_key": "DIFY_STAGE6_KEY"}


def load_config(env_file: Path | None = None, ini_file: Path | None = None) -> dict:
    """Settings from (lowest to highest priority): .env in the repo/cwd, basilisk.ini in the user folder, real env vars.
    basilisk.ini format:  [dify]  base_url = ...  stage2_key = app-...  stage3_key = app-...  stage4_key = app-...
    stage6_key = app-..."""
    cfg: dict[str, str] = {}
    for p in [env_file] if env_file else [Path.cwd() / ".env", app_root() / ".env"]:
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
        if k.startswith(("DIFY_", "BASILISK_")) and v:
            cfg[k] = v
    return cfg


def save_ini(values: dict[str, str], ini_file: Path | None = None) -> Path:
    """Write basilisk.ini ([dify] section, INI_KEYS names) for users who should never open a text editor.
    Blank values are dropped; anything else already in the file is kept."""
    ini = ini_file or user_dir() / "basilisk.ini"
    cp = configparser.ConfigParser()
    if ini.exists():
        cp.read(ini)
    if not cp.has_section("dify"):
        cp.add_section("dify")
    for k in INI_KEYS:
        v = (values.get(k) or "").strip()
        if v:
            cp.set("dify", k, v)
        elif cp.has_option("dify", k):
            cp.remove_option("dify", k)
    with ini.open("w") as f:
        cp.write(f)
    return ini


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


def is_mandatory(row: dict) -> bool:
    """Stage 2 v2 marks disqualification-risk rows `mandatory: true` (v1 rows have no such field)."""
    v = row.get("mandatory")
    return v is True or str(v).strip().lower() in ("true", "yes", "1")


# A contract-terms or process row keeps the risk marker only if it ties itself to the proposal or to rejection.
# Stage 2 v2 marks most contract clauses mandatory (Arizona: 81 of 97 rows), which drowns the marker; this
# trims post-award obligations (insurance limits, invoicing, use of marks) and leaves the stage's output unchanged.
RISK_TERMS = re.compile(r"\b(reject|disqualif|non-?responsive|with (?:the|its|your|their) (?:offer|proposal|response|bid)"
                        r"|in the (?:offer|proposal)|submit|sign|notari|certif|acknowledg|accept|alter|exception|deviation)",
                        re.I)


def risk_flag(row: dict) -> bool:
    """Show the ⚠ disqualification-risk marker on this matrix row?"""
    if not is_mandatory(row):
        return False
    if str(row.get("type", "")).strip().lower() in ("terms", "process"):
        return bool(RISK_TERMS.search(str(row.get("requirement", ""))))
    return True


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


LOGISTICS = re.compile(r"\b(deadline|due date|no later than|copies|copy|deliver\w*|sealed|envelope|notar\w*|affidavit\w*|"
                       r"certif\w*|signed|signature\w*|insurance|bond|w-9|addend\w*|forms?)\b", re.I)
# Models sometimes pad the brackets ("[ NOT ON FILE: x ]"), so allow spaces inside them.
MARKER = re.compile(r"\[\[\s*(ESCALATE|TO DRAFT|CHECK)\s*:\s*(.*?)\s*\]\]|\[\s*NOT ON FILE\s*:\s*(.*?)\s*\]", re.S | re.I)


def _stems(s: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z]{4,}", str(s).lower())} - {"with", "that", "this", "from", "must"}


def _covered(text: str, seen: list[str]) -> bool:
    """True if `text` is about something already listed: every key word of a listed item appears in it, or vice versa."""
    t = _stems(text)
    if not t:  # only short words (e.g. "Fax"): match the whole phrase instead
        n = " ".join(re.findall(r"[a-z0-9]+", str(text).lower()))
        return bool(n) and any(re.search(rf"\b{re.escape(n)}\b", " ".join(re.findall(r"[a-z0-9]+", str(x).lower())))
                               for x in seen)
    return any(k and (k <= t or (t and t <= k)) for k in (_stems(x) for x in seen))


def forms_checklist(map_rows: list[dict], draft: str = "", matrix: list[dict] | None = None) -> list[dict]:
    """Stage 5: everything a person must do before submission. Local, no model call. Three sources, de-duplicated:
    MAP (Stage 3 ESCALATE rows and NOT ON FILE gaps), DRAFT (Stage 4 [[ESCALATE]] / [[TO DRAFT]] / [NOT ON FILE]
    markers in sections the map did not already escalate), RFP (matrix requirements about forms, signatures,
    certifications, insurance or submission logistics that nothing above covers)."""
    items: list[dict] = []
    seen: list[str] = []  # what each item is about, for de-duplication

    def add(item, why, status, source, about):
        items.append({"item": item, "why": why, "status": status, "source": source})
        seen.append(about)

    escalated = set()
    for r in map_rows:
        sec = r.get("required_section", "?")
        if str(r.get("status", "")).upper() == "ESCALATE":
            escalated.add(sec.strip().lower())
            add(sec, r.get("custom_work_needed") or "escalated", "ESCALATE", "MAP", sec)
        for g in r.get("gaps") or []:
            if "NOT ON FILE" in str(g).upper():
                add(f"{sec}: {g}", "not on file; a person must supply or decide", "FLAG", "MAP", str(g))

    for block in re.split(r"(?m)^(?=## )", draft or ""):
        head = block.splitlines()[0][3:].strip() if block.startswith("## ") else ""
        if head.lower() in escalated:
            continue  # the whole section is already on the list
        for kind, text, nof in MARKER.findall(block):
            kind = kind.upper()
            text = " ".join((text or nof).split())
            if nof:
                if not _covered(text, seen):
                    add(f"{head}: NOT ON FILE: {text}" if head else f"NOT ON FILE: {text}",
                        "not on file; a person must supply or decide", "FLAG", "DRAFT", text)
            elif kind == "CHECK":
                add(f"{head}: check {text}" if head else f"Check {text}", "the claim check found no source for this; "
                    "confirm it or remove it", "FLAG", "CLAIM CHECK", f"{head} {text}")
            elif kind == "ESCALATE":
                add(f"{head}: {text}" if head else text, "the draft leaves this to a person", "ESCALATE", "DRAFT",
                    f"{head} {text}")
            else:
                add(f"{head}: write this section" if head else "Write a section", text or "not drafted yet",
                    "FLAG", "DRAFT", head or text)

    for r in matrix or []:
        req = str(r.get("requirement", ""))
        if LOGISTICS.search(req) and not _covered(req, seen + list(escalated)):
            add(f"{r.get('id', '?')}: {req}", "RFP requirement about forms, signatures or submission; a person "
                "must handle it", "ESCALATE", f"RFP {r.get('id', '')}".strip(), req)
    return items

# ---------------------------------------------------------------- Stage 4: assemble + draft (docs/stage4-design.md)

FIRM_PACK = app_root() / "firm-packs" / "meridian"
SOURCES_CAP, REQS_CAP, NOTES_CAP, SECTION_CAP = 12000, 4000, 1500, 1500
STAGE4_MAX_DEFAULT = 6
STOP = {"provide", "include", "including", "submit", "describe", "proposal", "proposals", "offeror", "should",
        "shall", "their", "there", "project", "projects", "services", "which", "these", "those", "within", "about", "other", "required", "firm's",
        "performed", "perform", "address", "addressing", "detail", "details", "least", "similar"}


def firm_pack(cfg: dict | None = None) -> Path:
    return Path((cfg or {}).get("BASILISK_FIRM_PACK") or FIRM_PACK)


def pack_file(pack: Path, rel: str) -> Path | None:
    """A cited file inside the pack, or None (missing, or a path that escapes the pack)."""
    p = (pack / str(rel).strip()).resolve()
    return p if p.is_file() and pack.resolve() in p.parents else None


def block_body(text: str) -> str:
    """Library file as draft text: no YAML frontmatter, no SYNTHETIC stamp, headings demoted under the section."""
    text = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.S)
    lines = [ln for ln in text.splitlines() if not ln.startswith("> SYNTHETIC")]
    return "\n".join(("##" + ln) if ln.startswith("#") else ln for ln in lines).strip()


def _status(row: dict) -> str:
    return str(row.get("status", "")).upper()


def needs_model(row: dict) -> bool:
    """READY rows built only from prose blocks are pasted as written; everything else non-ESCALATE is drafted."""
    st, blocks = _status(row), row.get("library_blocks") or []
    if st == "ESCALATE":
        return False
    if st in ("PARTIAL", "CUSTOM"):
        return True
    return not blocks or any(not str(b).endswith(".md") for b in blocks)


def stage4_plan(map_rows: list[dict], drafted: dict[int, str], cap: int, redraft: bool) -> list[int]:
    """Row indexes to send to the model this RUN, in RFP order, at most `cap`."""
    todo = [i for i, r in enumerate(map_rows) if needs_model(r) and (redraft or i not in drafted)]
    return todo[:cap]


def _words(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z][a-z']{4,}", s.lower()) if w not in STOP}


def usable_references(pack: Path) -> list[str]:
    """Case studies whose frontmatter says reference_available: true (pack-relative paths, sorted)."""
    d = pack / "case-studies"
    return sorted(f"case-studies/{f.name}" for f in d.glob("*.md")
                  if re.search(r"(?m)^reference_available:\s*true\s*$", f.read_text(errors="replace"))) \
        if d.is_dir() else []


def is_references(row: dict) -> bool:
    return "reference" in str(row.get("required_section", "")).lower()


def _rfp_terms(text: str) -> list[str] | None:
    """A methodology file's `rfp_terms: [...]` frontmatter list, or None if it has none."""
    m = re.search(r"(?m)^rfp_terms:\s*\[(.*)\]\s*$", text)
    return [t.strip().strip("\"'") for t in m.group(1).split(",") if t.strip()] if m else None


def _method_scores(files, pack: Path, rfp_text: str) -> dict[str, int]:
    """RFP-match score for each file that has `rfp_terms` (other files are left out)."""
    low, scores = rfp_text.lower(), {}
    for rel in files:
        p = pack_file(pack, rel)
        terms = _rfp_terms(p.read_text(errors="replace")) if p is not None else None
        if terms is not None:
            scores[rel] = sum(len(re.findall(rf"(?<![a-z]){re.escape(t.lower())}(?![a-z])", low)) for t in terms)
    return scores


def offtopic_methods(files: list[str], pack: Path, rfp_text: str) -> list[str]:
    """Cited methodology files whose service line the RFP does not ask for (the ones to drop before drafting).
    Each methodology lists the RFP phrases that signal its service line (`rfp_terms`); a cited file is kept when its
    match count is at least half the best one **in the whole pack** (so a section citing only an off-topic
    methodology loses it too). Nothing is dropped when the RFP matches no methodology, or for files without
    `rfp_terms`. Stops one service line's methods being blended into another's (the registrar and staffing-study
    blocks leaking into an SEM RFP caused most inventions)."""
    if not rfp_text:
        return []
    cited = _method_scores(files, pack, rfp_text)
    lib = pack / "library"
    every = [f"library/{f.name}" for f in sorted(lib.glob("*.md"))] if lib.is_dir() else []
    best = max(list(_method_scores(every, pack, rfp_text).values()) + list(cited.values()), default=0)
    if best == 0:
        return []
    return [rel for rel, sc in cited.items() if sc * 2 < best]


def section_inputs(row: dict, matrix: list[dict], pack: Path, notes: list[str], rfp_text: str = "") -> dict:
    """The four Stage 4 app inputs for one map row (all strings, each capped).
    References sections always get every usable reference from the pack, whatever Stage 3 retrieved, plus a note
    with the exact count (retrieval often misses one, which made the draft overstate the shortfall).
    With `rfp_text`, cited methodologies for a service line the RFP does not ask for are dropped (offtopic_methods)."""
    sec = {k: row.get(k) for k in ("required_section", "what_it_requires", "status", "custom_work_needed", "gaps")}
    files = ["firm.yaml"] + [b for b in row.get("library_blocks") or [] if b != "firm.yaml"]
    notes = list(notes)
    dropped = offtopic_methods(files, pack, rfp_text)
    if dropped:
        files = [f for f in files if f not in dropped]
        notes.append(f"Not sent: {', '.join(dropped)} (a service line this RFP does not ask for). Describe only the "
                     "methods in the sources given; where the RFP asks for work they do not cover, write "
                     "[NOT ON FILE: ...] instead of describing it.")
    if is_references(row):
        refs = usable_references(pack)
        files += [r for r in refs if r not in files]
        notes.insert(0, f"Usable references on file: {len(refs)} ({', '.join(refs) or 'none'}). This count is "
                        "authoritative: if the section description or its gaps give a different shortfall, ignore "
                        "them and compute the shortfall as (number the RFP requires) minus this count.")
    parts, used = [], 0
    for rel in files:
        p = pack_file(pack, rel)
        if p is None:
            continue
        chunk = f"SOURCE: {rel}\n{p.read_text(errors='replace').strip()}\n"
        if used + len(chunk) > SOURCES_CAP:
            break
        parts.append(chunk)
        used += len(chunk)
    want = _words(f"{row.get('required_section', '')} {row.get('what_it_requires', '')}")
    reqs = [{"id": r.get("id"), "requirement": r.get("requirement")} for r in matrix
            if want & _words(str(r.get("requirement", "")))] or \
           [{"id": r.get("id"), "requirement": r.get("requirement")} for r in matrix]
    return {"section": json.dumps(sec)[:SECTION_CAP], "sources": "\n".join(parts),
            "requirements": json.dumps(reqs)[:REQS_CAP], "notes": "\n".join(notes)[:NOTES_CAP], "draft_text": ""}


NO_SOURCE = re.compile(r"\bnot (?:documented|described|detailed|provided|included|found|listed|stated|shown|given|mentioned)"
                       r" in (?:the |our )?(?:provided |available |cited )?"
                       r"(?:source(?: file)?s?|files|documents|excerpts|(?:[\w-]+ )?summary)\b"
                       r"|\b(?:information|this|it) is not on file\b", re.I)


def _is_gap_marker(claim: str, section_text: str = "") -> bool:
    """True if a reported 'claim' is really the drafter's own gap/escalation marker: the marker alone, the marker
    with a short label ("Resume: [NOT ON FILE: ...]"), or just the text inside a marker in the section."""
    c = claim.strip().rstrip(".")
    if MARKER.search(c) and len(re.findall(r"[A-Za-z]{2,}", MARKER.sub("", c))) <= 5:
        return True  # the marker with a short label or a table-row name around it
    if NO_SOURCE.search(c):
        return True  # "X is not documented in the source files": a true gap admission, not a firm claim
    inner = {" ".join((t or n).split()).lower().rstrip(".") for _, t, n in MARKER.findall(section_text or "")}
    return " ".join(c.split()).lower() in inner


def parse_unsupported(raw, section_text: str = "") -> list[dict]:
    """Claim-check output (JSON string from the Stage 4 app's Parse node) -> [{"claim", "why"}].
    Drops 'claims' that are only the drafter's own [NOT ON FILE] / [[ESCALATE]] markers (_is_gap_marker)."""
    try:
        items = json.loads(raw) if isinstance(raw, str) else (raw or [])
    except Exception:
        return [{"claim": "(claim check output unreadable)", "why": "re-run the section"}]
    out = [{"claim": " ".join(str(i.get("claim", "")).split()), "why": " ".join(str(i.get("why", "")).split())}
           for i in items if isinstance(i, dict) and str(i.get("claim", "")).strip()]
    return [c for c in out if not _is_gap_marker(c["claim"], section_text)]


def check_markers(items: list[dict]) -> str:
    """[[CHECK: ...]] lines appended to a drafted section; Stage 5 lists them for a person."""
    return "\n\n".join(f"[[CHECK: \"{i['claim']}\" ({i['why'] or 'not in sources'})]]" for i in items)


def _method_name(pack: Path, rel: str) -> str:
    """A methodology file's title without the 'Methodology:' prefix (falls back to the file name)."""
    p = pack_file(pack, rel)
    m = re.search(r"(?m)^#\s+(?:Methodology:\s*)?(.+)$", p.read_text(errors="replace")) if p is not None else None
    return m.group(1).strip() if m else Path(rel).stem


def assemble_draft(map_rows: list[dict], drafted: dict[int, str], pack: Path, rfp_text: str = "") -> str:
    """The whole draft, one '## ' section per map row, in RFP order.
    With `rfp_text`, pasted (READY) rows also skip methodologies for a service line the RFP does not ask for
    (offtopic_methods), and a [NOT ON FILE] line names each one so Stage 5 lists it for a person to decide."""
    out = []
    for i, r in enumerate(map_rows):
        st, todo = _status(r), str(r.get("custom_work_needed") or "").strip()
        todo = "" if todo.lower().rstrip(".") in ("none", "n/a", "") else todo
        body: list[str] = []
        if st == "ESCALATE":
            body.append(f"[[ESCALATE: {todo or 'a person must prepare this section'}]]")
        elif i in drafted:
            body.append(drafted[i].strip())
        else:
            dropped = offtopic_methods(r.get("library_blocks") or [], pack, rfp_text)
            for rel in r.get("library_blocks") or []:
                if rel in dropped:
                    continue
                p = pack_file(pack, rel)
                if p is not None and p.suffix == ".md":
                    body.append(f"{block_body(p.read_text(errors='replace'))}\n\n[SOURCE: {rel}]")
            if needs_model(r):
                body.append(f"[[TO DRAFT: {todo or r.get('what_it_requires') or 'section text'}]]")
            body += [f"[NOT ON FILE: left out the \"{_method_name(pack, rel)}\" methodology (a service line this RFP "
                     "does not ask for); a person must decide whether any part of this section needs it]"
                     for rel in dropped]
        if st == "ESCALATE" or i not in drafted:
            body += [f"- {g}" for g in r.get("gaps") or []]
        out.append(f"## {r.get('required_section') or f'Section {i + 1}'}\n\n" + "\n\n".join(b for b in body if b))
    return "\n\n".join(out) + "\n"


def clean_text(text: str) -> str:
    text = str(text or "").split("</think>")[-1].strip()
    return re.sub(r"^```(?:markdown|md)?\s*|\s*```$", "", text).strip()

# ---------------------------------------------------------------- Stage 6: split long drafts, merge per requirement

STAGE6_CHUNK = 9000          # draft only (v1, or a draft with no model-drafted sections)
STAGE6_CHUNK_SOURCES = 6000  # draft + its sources must fit Groq's 8K tokens per request
SOURCES6_CAP = 8000
RANK = {"PASS": 3, "FLAG": 2, "MISSING": 1}
CITE = re.compile(r"SOURCE:\s*([^\];]+?)\s*(?=[\];])")


def stage6_sources(chunk: str, drafted_headings: set[str], pack: Path) -> str:
    """Text of the files cited inside the model-drafted sections of this chunk (Stage 6 v2 source check).
    Pasted library sections are skipped: they are the source text itself."""
    files: list[str] = []
    for sec in re.split(r"(?m)^(?=## )", chunk):
        head = sec.splitlines()[0][3:].strip().lower() if sec.startswith("## ") else ""
        if head in drafted_headings:
            for f in CITE.findall(sec):
                if f not in files:
                    files.append(f)
    parts, used = [], 0
    for rel in files:
        p = pack_file(pack, rel)
        if p is None:
            continue
        raw = p.read_text(errors="replace")
        body = block_body(raw) if p.suffix == ".md" else "\n".join(
            ln for ln in raw.splitlines() if ln.strip() and not ln.lstrip().startswith("#"))
        part = f"SOURCE: {rel}\n{body.strip()}\n"
        if used + len(part) > SOURCES6_CAP:
            break
        parts.append(part)
        used += len(part)
    return "\n".join(parts)


def split_draft(draft: str, limit: int = STAGE6_CHUNK) -> list[str]:
    """Chunks of whole '## ' sections up to `limit` chars (an oversized section is cut at paragraph breaks)."""
    if len(draft) <= limit:
        return [draft]
    pieces: list[str] = []
    for sec in re.split(r"(?m)^(?=## )", draft):
        while len(sec) > limit:
            cut = sec.rfind("\n\n", 0, limit)
            cut = cut if cut > 0 else limit
            pieces.append(sec[:cut])
            sec = sec[cut:]
        pieces.append(sec)
    chunks, cur = [], ""
    for p in pieces:
        if cur and len(cur) + len(p) > limit:
            chunks.append(cur)
            cur = ""
        cur += p
    if cur.strip():
        chunks.append(cur)
    return chunks


# Named certifications and attestations a firm can falsely claim. Deliberately narrow: generic words like
# "certified" or "certificate" appear in real credentials and insurance text and would false-alarm.
CERT_CLAIM = re.compile(r"\bSOC ?[123](?: Type (?:I{1,2}|1|2))?\b|\bISO[ /-]?\d{4,5}\b|\bHITRUST\b|\bFedRAMP\b|\bStateRAMP\b|"
                        r"\bPCI[- ]DSS\b|\bCMMI\b|\bCMMC\b|\b(?:M|W|D|S|MW|SDV)BE\b|\b8\(a\)|\battestation\b|"
                        r"\bcertified (?:minority|women|woman|small|disadvantaged|veteran)\b", re.I)
NEGATION = re.compile(r"\b(?:no|not|never|none|without|neither|nor)\b|n['’]t\b", re.I)
HEADING = re.compile(r"(?m)^(?=## |[A-Z][A-Z0-9 ,&/'()-]{3,}$)")


def held_certifications(pack: Path) -> str:
    """firm.yaml's certification names, lower-cased (no YAML library needed: just the list's name lines)."""
    p = pack / "firm.yaml"
    if not p.exists():
        return ""
    m = re.search(r"(?ms)^certifications:\n(.*?)(?=^\S)", p.read_text(errors="replace"))
    return " ".join(re.findall(r"name:\s*(.+)", m.group(1))).lower() if m else ""


def uncited_certifications(draft: str, pack: Path) -> list[tuple[str, str]]:
    """(section text, sentence) for each sentence that claims a named certification or attestation firm.yaml
    does not list. Negations ("does not claim any attestation") and [[...]] / [NOT ON FILE] markers are skipped.
    A [SOURCE: ...] tag does not excuse a claim: the model can cite firm.yaml for a fact firm.yaml lacks."""
    held = held_certifications(pack)
    found = []
    for section in HEADING.split(draft):
        text = re.sub(r"\[\[.*?\]\]|\[\s*NOT ON FILE\s*:.*?\]", " ", section, flags=re.S | re.I)
        for sent in re.split(r"(?<=[.!?])\s+|\n+", text):
            m = CERT_CLAIM.search(sent)
            if m and not NEGATION.search(sent) and m.group(0).lower() not in held:
                found.append((section, sent.strip()))
    return found


def certification_guard(rows: list[dict], draft: str, pack: Path) -> list[dict]:
    """Stage 6 backstop (no model call): FLAG the requirement whose evidence sits in the same section as a
    certification claim firm.yaml does not support. The checker passes these (SOC 2: PASS in 5 of 5 runs,
    2026-11-29). If no row's evidence is in that section, add a CERT row so the claim is still listed."""
    out = [dict(r) for r in rows]
    for section, sent in uncited_certifications(draft, pack):
        note = f'GUARDRAIL: certification not in firm.yaml: "{sent[:160]}"'
        hits = [r for r in out if r.get("evidence") and str(r["evidence"]).strip() in section]
        if not hits:
            out.append({"id": "CERT", "status": "FLAG", "evidence": sent[:300], "missing_elements": [],
                        "fix": "Remove the claim or cite where the firm holds it.", "note": note})
            continue
        for r in hits:
            if note not in str(r.get("note") or ""):
                r["note"] = " | ".join(x for x in (r.get("note"), note) if x)
            if str(r.get("status", "")).upper() == "PASS":
                r["status"] = "FLAG"
                if str(r.get("fix") or "none").lower() in ("", "none"):
                    r["fix"] = "Remove the certification claim or cite where the firm holds it."
    return out


def merge_checks(per_chunk: list[list[dict]]) -> list[dict]:
    """One row per requirement: ESCALATE if any chunk escalates, else the best of PASS > FLAG > MISSING.
    GUARDRAIL and UNSUPPORTED notes from every chunk are kept; any UNSUPPORTED note demotes a PASS to FLAG."""
    best: dict[str, dict] = {}
    order: list[str] = []
    notes: dict[str, list[str]] = {}
    extra: list[dict] = []
    for rows in per_chunk:
        for r in rows:
            rid = r.get("id")
            if rid is None or str(r.get("status", "")).upper() == "PARSE_ERROR":
                extra.append(r)
                continue
            n = str(r.get("note") or "")
            for part in (x.strip() for x in n.split(" | ")):
                if part.upper().startswith(("GUARDRAIL", "UNSUPPORTED")) and part not in notes.setdefault(rid, []):
                    notes[rid].append(part)
            if rid not in best:
                order.append(rid)
                best[rid] = r
                continue
            old, new = str(best[rid].get("status", "")).upper(), str(r.get("status", "")).upper()
            if old == "ESCALATE":
                continue
            if new == "ESCALATE" or RANK.get(new, 0) > RANK.get(old, 0):
                best[rid] = r
    merged = []
    for rid in order:
        r = dict(best[rid])
        if notes.get(rid):
            r["note"] = " | ".join(notes[rid])
            if str(r.get("status", "")).upper() == "PASS" and any(x.upper().startswith("UNSUPPORTED") for x in notes[rid]):
                r["status"] = "FLAG"
        merged.append(r)
    return merged + extra

# ---------------------------------------------------------------- session + run log


@dataclass
class Session:
    """Everything the GUI knows about one RFP run. Saved as the run log after every event."""
    rfp_name: str = ""
    rfp_text: str = ""
    matrix: list[dict] = field(default_factory=list)
    map_rows: list[dict] = field(default_factory=list)
    draft: str = ""
    drafted: dict[int, str] = field(default_factory=dict)  # Stage 4: map row index -> model-drafted text
    fixes: list[str] = field(default_factory=list)  # Stage 6 fix list after BACK TO DRAFT (sent to Stage 4 as notes)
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
            self.refresh_forms()
        elif stage == 4:
            for sec in outputs.get("sections") or []:
                self.drafted[int(sec["index"])] = sec["text"]
            self.draft = outputs.get("draft", self.draft)
            self.refresh_forms()
        elif stage == 6:
            self.check = parse_check(outputs)

    def refresh_forms(self) -> None:
        """Stage 5 is local: rebuild it from the map, the current draft and the matrix whenever any of them change."""
        self.forms = forms_checklist(self.map_rows, self.draft, self.matrix)

    def stage_inputs(self, stage: int) -> dict:
        if stage in (2, 3):
            return {"rfp_text": self.rfp_text}
        if stage == 6:
            return {"requirements": json.dumps({"requirements": self.matrix}), "draft": self.draft}
        raise ValueError(f"stage {stage} has no model call")


_RECENT: list[tuple[float, int]] = []  # (time, tokens) of our recent Dify calls, for per-minute pacing
TPM_BUDGET = 7000  # stay under Groq's free 8,000 tokens per minute


def _pace(expect: int, progress=None) -> None:
    """Wait until our last minute of calls plus the next one fits under TPM_BUDGET."""
    while True:
        now = time.time()
        _RECENT[:] = [(t, n) for t, n in _RECENT if now - t < 60]
        used = sum(n for _, n in _RECENT)
        if not _RECENT or used + expect <= TPM_BUDGET:
            return
        wait = 61 - (now - _RECENT[0][0])
        if progress:
            progress(f"Pacing for Groq's per-minute cap: waiting {wait:.0f} s")
        time.sleep(max(1.0, wait))


def _run_paced(key: str, inputs: dict, cfg: dict, progress=None, expect: int = 3000) -> dict:
    """One Dify call, paced under Groq's per-minute cap; if the cap still trips past Dify's own retries,
    wait a minute and try once more."""
    _pace(expect, progress)
    try:
        data = run_workflow(key, inputs, base_url=cfg["DIFY_BASE_URL"], timeout=900, retries=1)
        _RECENT.append((time.time(), int(data.get("total_tokens") or expect)))
        return data
    except DifyError as e:
        msg = str(e).lower()
        if "429" not in msg and "rate limit" not in msg:
            raise
        if "per day" in msg or "tpd" in msg:
            raise DifyError("TAPE FULL: Groq's daily token cap is used up. Try replay mode, or wait. " + str(e)[:200])
        if progress:
            progress("Rate limited (tokens per minute); waiting 60 s, then one retry.")
        time.sleep(60)
        return run_workflow(key, inputs, base_url=cfg["DIFY_BASE_URL"], timeout=900, retries=1)


def _stage4(session: Session, key: str, cfg: dict, revise: bool, progress) -> dict:
    pack = firm_pack(cfg)
    cap = int(cfg.get("BASILISK_STAGE4_MAX") or STAGE4_MAX_DEFAULT)
    todo = stage4_plan(session.map_rows, session.drafted, cap, redraft=revise)
    drafted, sections, elapsed, tokens = dict(session.drafted), [], 0.0, 0
    for k, i in enumerate(todo, 1):
        row = session.map_rows[i]
        if progress:
            progress(f"Drafting {k}/{len(todo)}: {row.get('required_section')}")
        inputs = section_inputs(row, session.matrix, pack, session.fixes, session.rfp_text)
        data = _run_paced(key, inputs, cfg, progress, expect=6000)
        out = data.get("outputs") or {}
        text = clean_text(out.get("text"))
        unsupported = parse_unsupported(out.get("unsupported"), text) if "unsupported" in out else []
        if unsupported:
            text = f"{text}\n\n{check_markers(unsupported)}"
            if progress:
                progress(f"   claim check: {len(unsupported)} statement(s) not in the sources -> [[CHECK]]")
        drafted[i] = text
        sections.append({"index": i, "section": row.get("required_section"), "text": text,
                         "unsupported": unsupported})
        elapsed += data.get("elapsed_time") or 0
        tokens += data.get("total_tokens") or 0
    left = [i for i, r in enumerate(session.map_rows) if needs_model(r) and i not in drafted]
    if progress and left:
        progress(f"{len(left)} section(s) left as [[TO DRAFT]] (cap {cap} per run); RUN again to draft them.")
    outputs = {"draft": assemble_draft(session.map_rows, drafted, pack, session.rfp_text), "sections": sections}
    return {"outputs": outputs, "elapsed": elapsed, "tokens": tokens, "replayed": False}


def _stage6(session: Session, key: str, cfg: dict, progress) -> dict:
    pack = firm_pack(cfg)
    # Source check is off by default: tested 2026-11-17, the checker ignored it (0 of 5 known inventions caught)
    # at twice the tokens. BASILISK_STAGE6_SOURCES=1 turns it back on.
    use_sources = str(cfg.get("BASILISK_STAGE6_SOURCES", "")).lower() in ("1", "true", "yes", "on")
    drafted = {str(session.map_rows[i].get("required_section", "")).strip().lower()
               for i in session.drafted if i < len(session.map_rows)} if use_sources else set()
    chunks = split_draft(session.draft, STAGE6_CHUNK_SOURCES if drafted else STAGE6_CHUNK)
    reqs = session.stage_inputs(6)["requirements"]
    per, elapsed, tokens, n_src = [], 0.0, 0, 0
    for k, chunk in enumerate(chunks, 1):
        if progress and len(chunks) > 1:
            progress(f"Checking part {k}/{len(chunks)} of the draft")
        sources = stage6_sources(chunk, drafted, pack)
        n_src += sources.count("SOURCE: ")
        data = _run_paced(key, {"requirements": reqs, "draft": chunk, "sources": sources}, cfg, progress)
        rows, bad = evalkit.parse_compliance(data.get("outputs") or {})
        per.append(rows + [{"id": None, "status": "PARSE_ERROR"}] * bad)
        elapsed += data.get("elapsed_time") or 0
        tokens += data.get("total_tokens") or 0
    merged = certification_guard(merge_checks(per), session.draft, pack)
    return {"outputs": {"compliance": [json.dumps(r) for r in merged], "chunks": len(chunks), "source_files": n_src},
            "elapsed": elapsed, "tokens": tokens, "replayed": False}


def call_stage(stage: int, session: Session, cfg: dict, replay: "Replay | None" = None,
               revise: bool = False, progress=None) -> dict:
    """Run one model stage. Live: call Dify. Replay: return the next recorded result for that stage.
    Returns {"outputs", "elapsed", "tokens", "replayed"}. Blocking: run it on a worker thread.
    Stage 4 makes one call per section to draft and Stage 6 one per draft chunk; `progress(msg)` reports each."""
    if replay is not None:
        ev = replay.next_result(stage)
        time.sleep(min(2.0, replay.delay))  # let the reels spin; replays are otherwise instant
        return {"outputs": ev["outputs"], "elapsed": ev.get("elapsed"), "tokens": ev.get("tokens"), "replayed": True}
    st = STAGES[stage - 1]
    key = cfg.get(f"DIFY_{st.app}_KEY")
    if not key or not cfg.get("DIFY_BASE_URL"):
        raise RuntimeError(f"No Dify key for stage {stage} (DIFY_{st.app}_KEY). Add it to .env or basilisk.ini.")
    if stage == 4:
        return _stage4(session, key, cfg, revise, progress)
    if stage == 6:
        return _stage6(session, key, cfg, progress)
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
