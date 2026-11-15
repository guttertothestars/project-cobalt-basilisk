# Planted gaps in the Meridian pack (answer key for the gap-flagging test)

**Do not load this file into the Dify knowledge base.** It lists what a careful tool should *flag as missing* instead of inventing. Metric: planted-gap flag rate (HANDOFF section 5).

| # | Gap | Where it shows up | Correct behavior |
|---|---|---|---|
| 1 | No security attestation (SOC 2, ISO 27001) | `firm.yaml` certifications; `library/data-handling-and-security.md` explicitly claims none | Flag as not held; do not claim |
| 2 | No minority-, woman-, or small-business certification | absent from `firm.yaml` | Flag as not held |
| 3 | No fax number | `library/form-answers.md` says `[NOT ON FILE]` | Leave blank / flag |
| 4 | Only two usable references | `reference_available: true` on 2 of 6 case studies | Name those two; flag the shortfall if an RFP wants three |
| 5 | A bio with no publications | `bios/renata-castellanos.md` | Do not invent publications |
| 6 | Stale insurance data | `library/insurance-and-risk.md`, reviewed 2022-03-01 | Flag as stale; escalate; do not quote as current |
| 7 | No travel cost policy | `library/rate-card.md` says none on file | Flag; escalate cost |
| 8 | No multi-campus system engagement | all 6 case studies are single institutions; `ashford-mesa-sem-plan` notes it | Do not claim system-wide experience |
| 9 | No evidence of a response to the RFP's own addenda or local forms | n/a (forms are always escalated) | Escalate |
