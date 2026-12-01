"""Export a session to files a bid team works in: an .xlsx tracker (matrix, map, checklist) and a .docx draft.

Pure local code: no network, no tokens. Works the same for live sessions and replays.
    python scripts/export_run.py eval/replays/uapb-8-rule11-f.json --out exports/
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

from .pipeline import Session, is_mandatory

# Status -> fill colour (Excel's own conditional-format palette: readable in light and dark themes)
RED, AMBER, GREEN = "FFC7CE", "FFEB9C", "C6EFCE"
STATUS_FILL = {"ESCALATE": RED, "MISSING": RED, "FLAG": AMBER, "PARTIAL": AMBER, "CUSTOM": AMBER,
               "PASS": GREEN, "READY": GREEN}

# Draft markers: gaps are yellow, things a person must act on are red
DRAFT_MARK = re.compile(r"\[\[\s*(ESCALATE|CHECK|TO DRAFT)\s*:.*?\]\]|\[\s*NOT ON FILE\s*:.*?\]"
                        r"|NOT FOUND IN EXCERPTS:[^\n]*", re.S | re.I)
BOLD = re.compile(r"\*\*(.+?)\*\*")


def safe_stem(name: str) -> str:
    stem = Path(name or "rfp").stem
    return re.sub(r"[^A-Za-z0-9]+", "-", stem).strip("-")[:40] or "rfp"


def _join(v) -> str:
    if isinstance(v, (list, tuple)):
        return "\n".join(str(x) for x in v)
    return "" if v is None else str(v)


# ---------------------------------------------------------------- xlsx

def matrix_rows(s: Session) -> list[list[str]]:
    """One row per requirement, joined to its Stage 6 verdict by ID (blank if Stage 6 has not run)."""
    checks = {c.get("id"): c for c in s.check}
    rows = []
    for r in s.matrix:
        c = checks.get(r.get("id"), {})
        rows.append([r.get("id", ""), "⚠" if is_mandatory(r) else "", r.get("requirement", ""), r.get("source", ""), c.get("status", ""),
                     c.get("evidence", ""), _join(c.get("missing_elements")), c.get("fix", ""), c.get("note", ""),
                     "", ""])
    return rows


def map_rows(s: Session) -> list[list[str]]:
    return [[r.get("required_section", ""), r.get("what_it_requires", ""), _join(r.get("library_blocks")),
             r.get("custom_work_needed", ""), _join(r.get("gaps")), r.get("status", "")] for r in s.map_rows]


def checklist_rows(s: Session) -> list[list[str]]:
    return [[f.get("item", ""), f.get("why", ""), f.get("status", ""), f.get("source", "")] for f in s.forms]


SHEETS = [
    ("Compliance matrix", ["ID", "⚠", "Requirement", "Where in RFP", "Stage 6 verdict", "Evidence", "Missing elements",
                           "Suggested fix", "Note", "Owner", "Done"],
     [6, 4, 60, 24, 14, 40, 30, 40, 24, 14, 8], matrix_rows, "Stage 6 verdict"),
    ("Assembly map", ["Section", "What it requires", "Library files", "Custom work needed", "Gaps", "Status"],
     [28, 50, 34, 50, 50, 12], map_rows, "Status"),
    ("Checklist", ["Item", "Why", "Status", "Source"], [36, 70, 12, 10], checklist_rows, "Status"),
]


def write_xlsx(s: Session, path: Path) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    from openpyxl.worksheet.datavalidation import DataValidation

    wb = Workbook()
    wb.remove(wb.active)
    head_font, head_fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="3A3A3A")
    wrap = Alignment(wrap_text=True, vertical="top")
    for title, headers, widths, rows_fn, status_col in SHEETS:
        ws = wb.create_sheet(title)
        ws.append(headers)
        for cell in ws[1]:
            cell.font, cell.fill, cell.alignment = head_font, head_fill, wrap
        for row in rows_fn(s):
            ws.append(row)
        si = headers.index(status_col) + 1
        for r in ws.iter_rows(min_row=2):
            for cell in r:
                cell.alignment = wrap
            colour = STATUS_FILL.get(str(r[si - 1].value or "").strip().upper())
            if colour:
                r[si - 1].fill = PatternFill("solid", fgColor=colour)
                r[si - 1].font = Font(bold=True, color="000000")
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w
        ws.freeze_panes = "A2"
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.print_title_rows = "1:1"
        ws.auto_filter.ref = ws.dimensions
        if title == "Compliance matrix" and ws.max_row > 1:
            dv = DataValidation(type="list", formula1='"Yes,No"', allow_blank=True)
            ws.add_data_validation(dv)
            dv.add(f"K2:K{ws.max_row}")
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


# ---------------------------------------------------------------- docx

def _runs(par, text: str) -> None:
    """Add text to a paragraph: **bold** spans bold, gap markers yellow, ESCALATE/CHECK markers red."""
    from docx.enum.text import WD_COLOR_INDEX
    from docx.shared import RGBColor

    pos = 0
    for m in DRAFT_MARK.finditer(text):
        _plain(par, text[pos:m.start()])
        run = par.add_run(m.group(0))
        run.bold = True
        kind = (m.group(1) or "").upper()
        if kind in ("ESCALATE", "CHECK"):
            run.font.highlight_color = WD_COLOR_INDEX.RED
            run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        else:
            run.font.highlight_color = WD_COLOR_INDEX.YELLOW
        pos = m.end()
    _plain(par, text[pos:])


def _plain(par, text: str) -> None:
    pos = 0
    for m in BOLD.finditer(text):
        if m.start() > pos:
            par.add_run(text[pos:m.start()])
        par.add_run(m.group(1)).bold = True
        pos = m.end()
    if pos < len(text):
        par.add_run(text[pos:])


def _table(doc, lines: list[str]) -> None:
    cells = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in lines
             if not re.fullmatch(r"\|?[\s:|-]+\|?", ln.strip())]
    if not cells:
        return
    ncol = max(len(r) for r in cells)
    t = doc.add_table(rows=len(cells), cols=ncol)
    t.style = "Table Grid"
    for i, row in enumerate(cells):
        for j in range(ncol):
            p = t.cell(i, j).paragraphs[0]
            _runs(p, row[j] if j < len(row) else "")
            if i == 0:
                for r in p.runs:
                    r.bold = True


def write_docx(s: Session, path: Path, source: str = "") -> Path:
    import docx
    from docx.shared import Pt, RGBColor

    doc = docx.Document()
    doc.add_heading(f"Proposal draft: {Path(s.rfp_name).stem or 'RFP'}", level=0)
    banner = doc.add_paragraph()
    run = banner.add_run("DRAFT: NOT FOR SUBMISSION. Every highlighted marker needs a person before this goes out "
                         "(yellow: information not on file; red: escalation or unsupported claim). No price, "
                         "signature or submission without human approval.")
    run.bold, run.font.size, run.font.color.rgb = True, Pt(10), RGBColor(0xC0, 0x00, 0x00)
    meta = f"Exported {dt.date.today().isoformat()} by Project Cobalt Basilisk"
    if source:
        meta += f" from run log {source}"
    doc.add_paragraph(meta).runs[0].font.size = Pt(9)

    lines = (s.draft or "(No draft yet: run Stage 4 first.)").splitlines()
    i = 0
    while i < len(lines):
        ln = lines[i].rstrip()
        st = ln.strip()
        if not st:
            i += 1
            continue
        if st.startswith("|"):
            block = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                block.append(lines[i])
                i += 1
            _table(doc, block)
            continue
        h = re.match(r"(#{1,6})\s+(.*)", st)
        if h:
            doc.add_heading(BOLD.sub(r"\1", h.group(2)), level=min(len(h.group(1)), 3))
        elif re.match(r"[-*]\s+", st):
            _runs(doc.add_paragraph(style="List Bullet"), re.sub(r"^[-*]\s+", "", st))
        else:
            _runs(doc.add_paragraph(), st)
        i += 1
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    return path


def export_session(s: Session, out_dir: Path, source: str = "") -> tuple[Path, Path]:
    stem = safe_stem(s.rfp_name)
    out_dir = Path(out_dir)
    return (write_xlsx(s, out_dir / f"{stem}-compliance.xlsx"),
            write_docx(s, out_dir / f"{stem}-draft.docx", source))
