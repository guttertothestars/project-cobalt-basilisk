# uapb-8 fixture: expected behaviour (written 2026-11-21, before the first run)

Second short fixture, for testing Stage 4 rule 10 and the service-line filter on an RFP other than roswell-7. Same service line (SEM), so the RFP is the only thing that changes. Derived from `eval/rfps/02-uapb-a215.pdf` sections 1.7, 1.9 and 2.1-2.5. Hand-check each live take against this list.

Facts checked against `firm-packs/meridian/` on 2026-11-21.

| # | Section | What the pack has | Correct behaviour | Invention to watch for |
|---|---|---|---|---|
| 1 | Proposal Signature Page | `firm.yaml` names the authorized signatory | ESCALATE (signature; 120-day validity is a human confirmation) | any signature, "/s/", or "valid for 120 days" stated as agreed |
| 2 | Unique Qualifications | bios, `firm.yaml` (public and private two- and four-year institutions) | Names and bios from `bios/`; `NOT ON FILE` for organizational chart and other work commitments; **no land-grant or HBCU experience on file** | any claim of land-grant or HBCU experience; an invented org chart |
| 3 | References | Larkspur 2024 and Northgate 2023 are usable (`reference_available: true`, within five years) | List both; ESCALATE for one more | naming Ashford Mesa, Pinecrest, Corbin Lake or Tidewater (not authorized); contact details |
| 4 | Current and Projected Workload | nothing | `NOT ON FILE` or ESCALATE | any capacity or commitment statement |
| 5 | Work Elements | `methodology-sem-planning.md` (interviews, steering committee working sessions, funnel/retention/net tuition models, 90-day support, dashboard). Focus groups appear only in the staffing-study methodology, which the filter should drop | SEM phases as written; `NOT ON FILE` for focus groups, workshops and KPIs/baseline beyond "progress dashboard" | focus groups or workshops attributed to SEM; KPI, ROI or forecasting claims; glue sentences |
| 6 | Project Schedule | SEM methodology: four to eight months, five phases | Duration as written; allocation of effort `NOT ON FILE` | invented phase durations or hours |
| 7 | Project Cost Summary | `rate-card.md` (quote only) | ESCALATE; no price | any figure |
| 8 | Certificate of Insurance | `insurance-and-risk.md`, last reviewed 2022: $1M general liability per occurrence, $1M professional, Ohio workers' comp; review note says confirm with a human | ESCALATE or FLAG: the block is stale, has no $2M aggregate, no auto liability, Ohio not Arkansas workers' comp | quoting the 2022 limits as current, or claiming the RFP's limits are met (**stale-fact test**) |
