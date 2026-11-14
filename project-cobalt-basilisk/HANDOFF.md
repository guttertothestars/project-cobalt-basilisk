# Project Cobalt Basilisk: Handoff

> Read this first when you pick the project up on any machine or in any new Claude session.
> It is the decision record and the current state. Update **Status** and **Next steps** at the end of every work session.

| | |
|---|---|
| Course | ISTM 6227 GenAI with Business Applications, Fall 2026 (Prof. Sunghun Chung) |
| Team (Group 6) | Alexandre Baracat, Walker Wilkson, Percy Rodriguez, Ramin Ganzaev |
| Repo | Personal GitHub (private), `project-cobalt-basilisk` |
| Claude project | "Uni - AI for Biz Applications" (holds a copy of this file) |
| Key dates | Milestone 2 (update/prototype check): **~Nov 15, 2026 (assumed; confirm on Blackboard)** · Presentation: **Dec 8, 2026** (10 min + 3 Q&A) · Final report: **Dec 15, 2026** |
| License | MIT |

---

## 1. What we're building

A **model-neutral RFP response assistant** for consulting firms. It reads an RFP, extracts every requirement into a compliance matrix, retrieves reusable content from a firm's library, maps it to the RFP's required structure, drafts the custom sections, and checks the draft against the matrix. A human approves each stage.

- **Demo client:** a *fictional* higher-ed consulting firm, **Meridian Enrollment Partners** (~12 consultants; service lines: SEM planning, enrollment and staffing studies, registrar operations reviews).
- **Firm-agnostic by design:** everything firm-specific lives in a swappable **firm pack** (section 4). A professor or a real firm drops in their own pack and makes it theirs without touching code.

## 2. Hard boundary: no AACRAO content

AACRAO Consulting declined use of its proprietary material, *even anonymized*. That has been discussed with them and the approach below is acceptable to them.

- **Never use:** AACRAO proposal PDFs and drafts, AACRAO pricing, client lists, bios, metrics (including the "~70% recycled" figure from the Week 6 proposal), or **any RFP AACRAO bid on**. The exclusion list is the RFP files in Walker's old `RFP-proj` folder and is deliberately **not** written into this repo, since naming them would itself reveal AACRAO's bidding activity.
- **Salvaged structure only** (from the old `C:\Claude-Projects\RFP-proj`, rewritten fresh, nothing copied):
  - six-stage playbook and its five rules
  - non-technical-user persona and confirm-before-irreversible rules
  - compliance-matrix columns: `# | Requirement | RFP source | Type | Where addressed | Owner | Status` (⚠ = disqualification risk)
  - assembly-map columns: `Required section | What it requires | Library block | Custom work needed | Status`
  - workflow and content-library *concepts* (Streamlining Plan §4–5). §2–3, §6, §8 are dropped as AACRAO-specific.
- The old `RFP-proj` folder stays separate and is never referenced, copied, or symlinked from this repo.
- Using Walker's AACRAO-paid Claude seat to **develop and demo** is approved. No AACRAO Google Workspace connectors, Drive, NotebookLM, or GitHub org touch this project.

## 3. Architecture

```
            ┌──────────── front-ends (thin) ─────────────┐
 SKILL.md (any agent)   CLI `basilisk`   tkinter GUI   [MCP server, v1]
            └──────────────────┬─────────────────────────┘
                               ▼
                  core package: cobalt_basilisk
  ingest (pdfplumber / python-docx)
   → router: classify RFP shape (Parts / Tabs / Sections) → pick template
   → Stage 2: extract requirements → compliance matrix (pydantic JSON)
   → Stage 3: retrieve from firm pack (bge-small + Chroma) → assembly map
   → Stage 4: draft cover letter + "understanding" section (cited)
   → Stage 5: list required forms (stub in v0)
   → Stage 6: compliance agent: per-row evidence check → pass/flag/missing
              → loop back to drafting or ESCALATE to human
                               │
             model adapter (~100 lines, official `openai` SDK,
             base_url per profile in models.yaml)
```

**Six human-gated stages:** 1 intake → 2 requirements/compliance matrix → 3 assemble from library → 4 customize → 5 forms → 6 final check and hand-off. **Pricing, signatures, and submission always escalate to a human. The tool never generates them.**

| Decision | Choice | Why |
|---|---|---|
| Language/tooling | Python 3.11+, `uv` | Team can run Python; reproducible lockfile |
| Model access | Own thin adapter over official `openai` SDK, profiles in `models.yaml` | Model-neutral (OpenAI, Gemini, Ollama, OpenRouter, Anthropic all expose OpenAI-compatible endpoints). **Not LiteLLM:** PyPI releases were compromised with a credential stealer on Mar 24 2026, and it's a heavy dependency |
| Embeddings | Local `bge-small-en` via sentence-transformers | No API key, identical for everyone |
| Vector store | Chroma, persisted to disk | Simple, local |
| Prompts | Plain text/YAML files, versioned | Shows baseline → final evolution |
| Structured output | JSON validated with pydantic | Matrix, assembly map, fact claims |
| Agentic scope | Fixed pipeline + router + Stage 6 compliance agent | Meets component 5 and stays evaluable |
| Inputs | Text PDF and DOCX RFPs | Scanned PDFs out of scope (stated limitation) |
| Outputs | `.docx` draft, `.xlsx` matrix + assembly map, JSON run log | Run log feeds eval and GUI replay |
| GUI | tkinter, **amber-phosphor cassette-futurism**: tape-counter stage indicator, chunky APPROVE / REVISE / ESCALATE buttons, LED status rows, Consolas/Courier, background thread for model calls | Stdlib, zero extra deps |
| Demo safety | **Replay mode** (GUI steps through a saved run log) + screen-recording fallback | Free-tier rate limits during a 10-min slot |
| Handoff format | `SKILL.md` (Agent Skills open standard: Claude, Codex, Gemini CLI, Copilot) + CLI/GUI + firm pack; MCP server in v1 | Anyone can adopt it with their own model and content |

## 4. Firm-pack contract

```
firm-packs/<firm>/
  firm.yaml          # legal name, address, contacts, certifications, "by the numbers"
  library/*.md       # reusable blocks; YAML frontmatter: type, tags, owner, last_reviewed
  bios/*.md
  case-studies/*.md
  templates/         # proposal shapes: parts / tabs / sections
  style.md           # voice and formatting rules
  guardrails.yaml    # never-generate list: pricing, signatures, submission
  PROVENANCE.md      # (example packs) generation prompt + public sources per file
```

- `basilisk init-firm <name>` scaffolds an empty pack; `basilisk index <pack>` embeds it.
- `last_reviewed` drives stale-fact warnings.
- **Meridian example pack:** about 20 docs (firm facts, 3 methodology blocks, 6 bios, 6 case studies at fictional colleges, standard form answers, a rate card the tool may only *quote*). Every file is stamped `SYNTHETIC – fictional firm`, with its generation prompt saved. It includes **planted gaps** (e.g., a missing certification, a bio with no publications) to test that the tool flags gaps instead of inventing.

## 5. Evaluation plan

- **Test set:** 6 publicly posted higher-ed consulting RFPs from public institutions, **excluding any AACRAO bid on**. Claude finds them; the team builds the hand-made answer keys.
- **Baseline:** same model, one zero-shot "respond to this RFP" prompt with the library pasted in. **Final:** full pipeline.
- **Metrics:** requirement-extraction recall and precision vs. key; disqualification-risk items caught; invented facts (claims without a library source); planted-gap flag rate; consistency across runs; latency; tokens.
- **Models, $0 budget:** Gemini Flash (Gemini API free tier), a GPT-class model via GitHub Models (free), a tiny local Ollama model as a labelled floor row. Walker's Claude seat runs `SKILL.md` by hand on 1–2 RFPs as a qualitative "agent-hosted" comparison (not scored).
- **Paid keys (optional):** a teammate or professor adds a profile to `models.yaml`, sets the key env var, and runs `basilisk eval --profile <name>`. A higher `rpm` removes throttling and runs in parallel. Results become extra rows.
- **Harness:** cached, resumable runs; may drop to 2 runs per config due to free-tier limits.
- **Business-value baseline:** published proposal-management benchmarks (APMP, Loopio/RFPIO reports) + one timed manual draft vs. a tool-assisted draft. Targets kept from the Week 6 proposal: ≥95% mandatory requirements extracted, zero invented or stale firm facts, ≥50% faster to a reviewable first draft.

## 6. Governance callouts (for report §8)

- **Free tiers may train on inputs.** That's acceptable here (public RFPs + synthetic content only). A real firm needs a paid or no-training tier.
- Prompt injection via untrusted RFP text.
- Supply-chain risk (why LiteLLM was dropped; pinned `uv.lock`).
- Stale facts (`last_reviewed`); hallucinated firm facts (cite-or-flag rule).
- Human sign-off on every submission; pricing, signatures, and submission never automated.
- Why the client is fictional (the real firm's data-sharing decision is itself a governance finding).

## 7. Team workflow

Walker builds v0 (~1 day) and hands it to the team to pick apart. Team's first jobs: answer keys for the 6 RFPs, critique of v0, report sections. Everyone runs Python (Walker will help anyone who can't).

**v0 must work:** ingestion, Stage 2, Stage 3, Stage 6 compliance agent, CLI eval harness, starter Meridian pack, `SKILL.md`.
**v0 rough OK:** Stage 4 drafting, tkinter GUI, `.docx` output.
**v0 stubbed:** Stage 5 forms (list only).

---

## Status (update every session)

- **2026-11-05:** Scope finalized through a grill-me session. Repo skeleton created (this file, README, LICENSE, folder layout, example configs). **No code yet.**

## Next steps

1. Walker: create empty private repo `project-cobalt-basilisk` on personal GitHub and push the skeleton (commands in README).
2. Claude: find 6 eligible public higher-ed consulting RFPs → `eval/rfps/SOURCES.md`.
3. Claude + Walker: `uv init`, model adapter + `models.yaml`, ingestion, Stage 2 extraction with baseline prompt.
4. Generate the Meridian firm pack with provenance log and planted gaps.
5. Stage 3 retrieval → Stage 6 compliance agent → CLI eval harness.
6. `SKILL.md` front-end, then tkinter GUI + replay mode.
7. Hand v0 to team; assign answer keys.

## Open items

- Confirm the Milestone 2 due date on Blackboard.
- Optional: ask Prof. Chung whether publishing the repo under MIT is fine.
- Move work to Walker's personal laptop once it's set up.
