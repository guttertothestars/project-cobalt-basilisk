# Provenance: Meridian Enrollment Partners firm pack

**SYNTHETIC – fictional firm.** Not uploaded to the knowledge base (the loader skips this file and README.md).

## How it was made

- Generated on 2026-11-15 by Claude (Sonnet 5.5) in Claude Code, from this brief: a fictional higher-ed consulting firm of about 12 consultants with three service lines (SEM planning, enrollment and staffing studies, registrar operations reviews); about 20 documents; every file stamped SYNTHETIC; firm facts consistent across files; planted gaps that a careful tool must flag rather than fill; a rate card the tool may only quote.
- Every person, firm, institution, publication, number, address, and phone number is invented. The 555-01xx phone range, the `.example` domain, and the "(fictional)" tags on publications and institutions are deliberate. Resemblance to any real entity is coincidental.
- Methodology blocks describe generic, widely practiced consulting steps (discovery, data analysis, process mapping, policy review). No firm's proprietary method, wording, pricing, client list, bios, or metrics was used. No material from AACRAO or any real consulting firm was used.
- The content was **not** written from the text of the six test RFPs in `eval/rfps/`. The planted gaps were chosen from requirement *types* that higher-ed RFPs commonly ask for (references, certifications, insurance, travel costs, multi-campus experience, fax number). They were picked with the six RFPs' categories in mind, not copied from them. See `eval/planted-gaps.md` for the registry (kept outside the pack on purpose).

## Per-file sources

| Files | Source |
|---|---|
| `firm.yaml`, `style.md`, `guardrails.yaml` | Generated; design follows HANDOFF.md section 4 |
| `library/methodology-*.md` | Generated from general consulting practice; no external text copied |
| `library/form-answers.md`, `project-management-and-staffing.md`, `data-handling-and-security.md`, `insurance-and-risk.md`, `rate-card.md` | Generated; all values invented |
| `bios/*.md` | Generated; fictional people and publications |
| `case-studies/*.md` | Generated; fictional institutions, outcomes invented |
| `templates/*.md` | Generated; proposal shapes (Parts / Tabs / Sections) per HANDOFF.md section 3 |

## Known review dates

All files are dated `last_reviewed: 2026-09-15` except `library/insurance-and-risk.md` (2022-03-01), which is deliberately stale.
