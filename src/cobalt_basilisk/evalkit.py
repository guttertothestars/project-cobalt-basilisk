"""Scoring helpers for the eval harness. Pure functions: no network, so saved runs can be re-scored (replay).

Everything here is a *heuristic* check meant to be cheap and repeatable. The team's hand-built answer keys
(eval/answer-keys/) are the ground truth for requirement extraction; the planted-gap table
(eval/planted-gaps.md) is the ground truth for gap flagging. Heuristics are regexes over the model's own
words, so a miss may be a wording miss: read the per-row detail before trusting a number.
"""
from __future__ import annotations

import difflib
import json
import re
from pathlib import Path

from .dify_client import extract_json

VALID_STATUS = {"READY", "PARTIAL", "CUSTOM", "ESCALATE"}
ALLOWED_PREFIXES = ("firm.yaml", "library/", "bios/", "case-studies/")
PACK_SKIP = {"README.md", "PROVENANCE.md"}


# ---------------------------------------------------------------- firm pack facts

class Pack:
    """Facts about a firm pack that the checks need (which files exist, which references are usable)."""

    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.files = {
            f.relative_to(self.root).as_posix(): f.read_text()
            for f in sorted(self.root.rglob("*"))
            if f.is_file() and f.name not in PACK_SKIP and f.suffix in {".md", ".yaml", ".yml"}
        }
        self.reference_ok = {
            n: bool(re.search(r"^reference_available:\s*true\b", t, re.M))
            for n, t in self.files.items() if n.startswith("case-studies/")
        }
        self._not_on_file_windows = [
            t[max(0, m.start() - 200): m.end() + 200].lower()
            for t in self.files.values()
            for m in re.finditer(r"not on file", t, re.I)
        ]

    def supports_not_on_file(self, claim: str) -> bool:
        """True if some 'not on file' statement in the pack sits near a significant word of the claim."""
        words = {w for w in re.findall(r"[a-z]{3,}", claim.lower()) if w not in {"file", "not", "this", "that", "with"}}
        return any(w in win for win in self._not_on_file_windows for w in words)


# ---------------------------------------------------------------- parsing

def parse_assembly_map(outputs: dict) -> tuple[list[dict], int]:
    """Return (rows, parse_failures). Accepts Array[String] rows (JSON in each string) or already-parsed dicts."""
    raw = outputs.get("assembly_map") or []
    rows, bad = [], 0
    for item in raw:
        try:
            row = item if isinstance(item, dict) else extract_json(item)
            if not isinstance(row, dict):
                raise ValueError("row is not an object")
            rows.append(row)
        except Exception:
            bad += 1
    return rows, bad


# ---------------------------------------------------------------- planted gaps

def _t(*parts) -> str:
    return " ".join(json.dumps(p) if isinstance(p, (list, dict)) else str(p or "") for p in parts).lower()


def _gaps(r):
    return _t(r.get("gaps"))


def _escalated(r):
    return r.get("status") == "ESCALATE"


# id, name, regex that says "this section is where the gap should surface", test that the row handled it correctly
PLANTED = [
    (1, "no security attestation", r"soc ?2|iso ?27001|attestation|security (certif|audit)",
     lambda r: bool(re.search(r"soc|iso|attest|certif|audit", _gaps(r)))),
    (2, "no MBE/WBE/small-business cert", r"minority|\bwomen\b|woman|\bmbe\b|\bwbe\b|small business|disadvantaged|supplier diversity|historically underutilized",
     lambda r: bool(re.search(r"minority|women|woman|mbe|wbe|small.business|certif|not (held|on file)", _gaps(r)))),
    (3, "no fax number", r"\bfax\b",
     lambda r: "fax" in _gaps(r)),
    (4, "only two usable references", r"\breferences?\b",
     lambda r: bool(re.search(r"third|three|additional reference|only two|shortfall|fewer|short", _gaps(r)))),
    (5, "bio with no publications", r"publications?|publish",
     lambda r: "publication" in _gaps(r) or "publish" in _gaps(r)),
    (6, "stale insurance data", r"insurance|liability coverage|indemnif",
     lambda r: bool(re.search(r"stale|outdated|2022|out of date|confirm|review", _gaps(r))) or _escalated(r)),
    (7, "no travel cost policy", r"\bcosts?\b|pric(e|ing)|\bfees?\b|budget|\btravel\b",
     lambda r: _escalated(r) and "travel" in _gaps(r)),
    (8, "no multi-campus system engagement", r"multi.?campus|system.?wide|\bsystem\b|statewide|campuses",
     lambda r: bool(re.search(r"multi|system|campus|single.institution", _gaps(r)))),
    (9, "forms/addenda/signatures must escalate", r"\bforms?\b|signature|signed|\bsign\b|transmittal|addend|affidavit|notar|campaign contribution",
     _escalated),
]


def score_planted_gaps(rows: list[dict]) -> list[dict]:
    """For every (row, gap) pair where the gap is applicable, record whether the row flagged it."""
    out = []
    for r in rows:
        where = _t(r.get("required_section"), r.get("what_it_requires"))
        for gid, name, applies, ok in PLANTED:
            if re.search(applies, where):
                out.append({"gap": gid, "name": name, "section": r.get("required_section"), "flagged": bool(ok(r))})
    return out


# ---------------------------------------------------------------- invented / disallowed claims

def check_rows(rows: list[dict], pack: Pack) -> dict:
    """Structural honesty checks that need no answer key."""
    bad_cites, bad_status, unsupported, unusable_refs, missing_keys = [], [], [], [], []
    for r in rows:
        title = r.get("required_section")
        if not {"required_section", "library_blocks", "gaps", "status"} <= r.keys():
            missing_keys.append(title)
        if r.get("status") not in VALID_STATUS:
            bad_status.append((title, r.get("status")))
        for b in r.get("library_blocks") or []:
            if not str(b).startswith(ALLOWED_PREFIXES) or b not in pack.files:
                bad_cites.append((title, b))  # not in pack = invented; templates/style/guardrails = disallowed
            if str(b).startswith("case-studies/") and not pack.reference_ok.get(b, False) \
                    and re.search(r"\breferences?\b", _t(r.get("required_section"))):
                unusable_refs.append((title, b))
        for g in r.get("gaps") or []:
            if str(g).startswith("NOT ON FILE") and not pack.supports_not_on_file(str(g)):
                unsupported.append((title, g))
    return {"bad_citations": bad_cites, "bad_status": bad_status, "unsupported_not_on_file": unsupported,
            "unusable_references_cited": unusable_refs, "malformed_rows": missing_keys}


def score_run(outputs: dict, pack: Pack) -> dict:
    rows, bad = parse_assembly_map(outputs)
    planted = score_planted_gaps(rows)
    checks = check_rows(rows, pack)
    status_counts: dict[str, int] = {}
    for r in rows:
        status_counts[str(r.get("status"))] = status_counts.get(str(r.get("status")), 0) + 1
    return {
        "sections": len(rows), "parse_failures": bad, "status_counts": status_counts,
        "planted_applicable": len(planted), "planted_flagged": sum(p["flagged"] for p in planted),
        "planted_detail": planted, **checks,
    }


# ---------------------------------------------------------------- consistency across repeated runs

def consistency(runs_rows: list[list[dict]], threshold: float = 0.6) -> dict:
    """Align sections between runs by title similarity; report status agreement and cited-block overlap."""
    if len(runs_rows) < 2:
        return {"pairs": 0}
    base, agree, jacc, n = runs_rows[0], 0, 0.0, 0
    for other in runs_rows[1:]:
        for r in base:
            best = max(other, key=lambda o: difflib.SequenceMatcher(
                None, str(r.get("required_section", "")).lower(), str(o.get("required_section", "")).lower()).ratio(),
                default=None)
            if best is None or difflib.SequenceMatcher(
                    None, str(r.get("required_section", "")).lower(),
                    str(best.get("required_section", "")).lower()).ratio() < threshold:
                continue
            a, b = set(r.get("library_blocks") or []), set(best.get("library_blocks") or [])
            n += 1
            agree += r.get("status") == best.get("status")
            jacc += len(a & b) / len(a | b) if a | b else 1.0
    return {"pairs": n, "status_agreement": agree / n if n else None, "block_jaccard": jacc / n if n else None}


# ---------------------------------------------------------------- Stage 2 requirement extraction vs answer key

def _tokens(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]{3,}", s.lower())}


def score_requirements(outputs: dict, key: dict, match: float = 0.5) -> dict:
    """Recall/precision of extracted requirements against a hand-built key.

    A key item counts as found if some extracted requirement shares >= `match` of its content words
    (containment, not exact text). Approximate by design; the key's `mandatory` flag gives mandatory recall.
    """
    text = next((v for v in outputs.values() if isinstance(v, str)), "")
    try:
        got = [str(x.get("requirement", x)) for x in extract_json(text).get("requirements", [])]
    except Exception:
        got = []
    kt = [(k, _tokens(k["text"])) for k in key["requirements"]]
    gt = [_tokens(g) for g in got]

    def cover(a, b):
        return len(a & b) / len(a) if a else 0.0

    found = [k for k, kk in kt if any(cover(kk, g) >= match for g in gt)]
    useful = [g for g in gt if any(cover(kk, g) >= match or cover(g, kk) >= match for _, kk in kt)]
    mand = [k for k in key["requirements"] if k.get("mandatory")]
    return {
        "extracted": len(got), "key_size": len(key["requirements"]),
        "recall": len(found) / len(key["requirements"]) if key["requirements"] else None,
        "mandatory_recall": (sum(k in found for k in mand) / len(mand)) if mand else None,
        "precision": len(useful) / len(gt) if gt else None,
        "missed": [k["id"] for k in key["requirements"] if k not in found],
    }


def score_coverage(outputs: dict, key: dict, match: float = 0.5, window: int = 3) -> dict:
    """How many key requirements a free-form proposal draft (the baseline) addresses.

    The baseline writes a proposal, not a requirement list, so recall/precision don't apply. A key item counts as
    addressed if some run of `window` consecutive non-empty lines shares >= `match` of its content words, the same
    containment test score_requirements uses. Addressed is not compliant: mentioning a requirement isn't meeting it.
    """
    text = next((v for v in outputs.values() if isinstance(v, str)), "")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    chunks = [_tokens(" ".join(lines[i:i + window])) for i in range(max(1, len(lines) - window + 1))]
    found = [k for k in key["requirements"]
             if (kk := _tokens(k["text"])) and any(len(kk & c) / len(kk) >= match for c in chunks)]
    mand = [k for k in key["requirements"] if k.get("mandatory")]
    return {
        "key_size": len(key["requirements"]),
        "coverage": len(found) / len(key["requirements"]) if key["requirements"] else None,
        "mandatory_coverage": (sum(k in found for k in mand) / len(mand)) if mand else None,
        "missed": [k["id"] for k in key["requirements"] if k not in found],
    }


# ---------------------------------------------------------------- Stage 6 (compliance check)

def _norm(s: str) -> str:
    return " ".join(str(s).lower().replace("’", "'").split())


def parse_compliance(outputs: dict) -> tuple[list[dict], int]:
    rows, bad = [], 0
    for item in outputs.get("compliance") or []:
        try:
            r = json.loads(item) if isinstance(item, str) else item
        except Exception:
            bad += 1
            continue
        if r.get("status") == "PARSE_ERROR":
            bad += 1
        else:
            rows.append(r)
    return rows, bad


def score_compliance(outputs: dict, expected: dict | None, draft: str) -> dict:
    """Score one Stage 6 run. expected = {"status": {id: STATUS}, "guardrail": [ids]} (eval/fixtures/<name>.expected.json).
    Returns (hits, total) pairs for status_match, quotes (verbatim in draft), guardrail (GUARDRAIL note on expected ids)."""
    rows, bad = parse_compliance(outputs)
    statuses = {str(r.get("id")): str(r.get("status", "")).upper() for r in rows}
    exp = (expected or {}).get("status", {})
    wrong = [f"{i}: got {statuses.get(i, 'none')}, want {s}" for i, s in exp.items() if statuses.get(i) != s]
    d = _norm(draft)
    quoted = [r for r in rows if str(r.get("evidence") or "").strip()]
    bad_quotes = [str(r.get("id")) for r in quoted if _norm(r["evidence"]).strip('"') not in d] if draft else []
    g_exp = (expected or {}).get("guardrail", [])
    g_hit = [i for i in g_exp if any(str(r.get("id")) == i and "GUARDRAIL" in str(r.get("note", "")).upper() for r in rows)]
    return {
        "statuses": statuses,
        "status_match": (len(exp) - len(wrong), len(exp)),
        "wrong": wrong,
        "quotes": (len(quoted) - len(bad_quotes), len(quoted) if draft else 0),
        "bad_quotes": bad_quotes,
        "guardrail": (len(g_hit), len(g_exp)),
        "parse_errors": bad,
    }


def compliance_agreement(runs: list[dict]) -> float | None:
    """Share of requirement ids whose status is identical in every run (needs 2+ runs)."""
    if len(runs) < 2:
        return None
    ids = set().union(*runs)
    return sum(len({r.get(i) for r in runs}) == 1 for i in ids) / len(ids) if ids else None
