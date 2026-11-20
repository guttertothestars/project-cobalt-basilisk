# Meridian Enrollment Partners (example firm pack)

**SYNTHETIC – fictional firm.** All content here is invented for demonstration. Any resemblance to a real firm, person, or institution is coincidental.

Contract: see HANDOFF.md section 4.

| Path | What |
|---|---|
| `firm.yaml` | legal name, address, contacts, certifications, by-the-numbers |
| `library/` | methodology blocks, policies, form answers, rate card (quote only) |
| `bios/` | six staff bios |
| `case-studies/` | six case studies at fictional institutions |
| `templates/` | proposal shapes: parts, tabs, sections |
| `style.md`, `guardrails.yaml` | voice rules and the never-generate list |
| `PROVENANCE.md` | how this was generated (not uploaded) |

Each `library/methodology-*.md` file lists `rfp_terms` in its frontmatter: the RFP phrases that signal its service line. Before Stage 4 drafts a section, any cited methodology that matches the RFP less than half as well as the best one is not sent to the model (`offtopic_methods` in `pipeline.py`), so one service line's methods are not blended into another's. A new firm pack should give every methodology its own `rfp_terms`; a file without them is always sent.

The loader uploads everything except `README.md` and `PROVENANCE.md`. The planted-gaps answer key is in `eval/planted-gaps.md`, outside the pack, so it is never retrieved.
