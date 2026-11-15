---
type: template
shape: tabs
tags: [template, structure]
last_reviewed: 2026-09-15
---
> SYNTHETIC – fictional firm

# Proposal shape: Tabs

Use when the RFP asks for tabbed sections (Tab A, Tab B, ...). Keep the RFP's tab order and titles exactly.

| Tab | Typical content | Library source |
|---|---|---|
| Tab A: Letter of transmittal | Cover letter (signature ESCALATE) | firm.yaml |
| Tab B: Firm profile | Size, history, specializations | firm.yaml |
| Tab C: Personnel | Bios | bios/ |
| Tab D: Project approach | Methodology and work plan | library/methodology-*.md |
| Tab E: References | Authorized references only | case-studies/ (reference_available: true) |
| Tab F: Cost | ESCALATE | library/rate-card.md (quote only) |
| Tab G: Forms | Forms list | library/form-answers.md |
