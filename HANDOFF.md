# Project Cobalt Basilisk: Handoff

> Read this first when you pick the project up on any machine or in any new Claude session.
> It is the decision record and the current state. **The repo copy is canonical.** Update **Status** and **Next steps** at the end of every work session and commit.

| | |
|---|---|
| Course | ISTM 6227 GenAI with Business Applications, Fall 2026 (Prof. Sunghun Chung) |
| Team (Group 6) | Alexandre Baracat, Walker Wilkson, Percy Rodriguez, Ramin Ganzaev |
| Repo | `guttertothestars/project-cobalt-basilisk` (private, personal GitHub) |
| Claude project | "Uni - AI for Biz Applications" (holds a snapshot of this file) |
| Key dates | Milestone 2: a progress reminder only, **nothing to turn in** (confirmed 2026-11-16) · Presentation: **Dec 8, 2026** (10 min + 3 Q&A) · Final report: **Dec 15, 2026** |
| License | MIT |
| Audience | **Teammates, the professor, and submission only.** Real-firm adoption is a report recommendation, not a deliverable. |

---

## 1. What we're building

An **RFP response assistant** for consulting firms. It reads an RFP, extracts every requirement into a compliance matrix, retrieves reusable content from the firm's library, maps it to the RFP's required structure, drafts the custom sections, and checks the draft against the matrix. A human approves each stage.

- **Demo client:** a *fictional* higher-ed consulting firm, **Meridian Enrollment Partners** (~12 consultants; service lines: SEM planning, enrollment and staffing studies, registrar operations reviews).
- **Orchestration on Dify** (the professor recommended it for LLM-tool neutrality); a **tkinter "cassette-futurism" GUI** acts as the remote control.
- Firm content lives in a swappable **firm pack** (section 4) to show "swap the content, keep the system."

## 2. Hard boundary: no AACRAO content

AACRAO Consulting declined use of its proprietary material, *even anonymized*. That has been discussed with them and the approach below is acceptable to them.

- **Never use:** AACRAO proposal PDFs and drafts, AACRAO pricing, client lists, bios, metrics (including the "~70% recycled" figure from the Week 6 proposal), or **any RFP AACRAO bid on**. The exclusion list is the RFP files in Walker's old `RFP-proj` folder and is deliberately **not** written into this repo, since naming them would itself reveal AACRAO's bidding activity.
- **Salvaged structure only** (from the old `RFP-proj` folder, rewritten fresh, nothing copied):
  - six-stage playbook and its five rules (these become the Dify workflows' system instructions)
  - non-technical-user persona and confirm-before-irreversible rules
  - compliance-matrix columns: `# | Requirement | RFP source | Type | Where addressed | Owner | Status` (⚠ = disqualification risk)
  - assembly-map columns: `Required section | What it requires | Library block | Custom work needed | Status`
  - workflow and content-library *concepts* (Streamlining Plan §4–5). §2–3, §6, §8 are dropped as AACRAO-specific.
- The old `RFP-proj` folder stays separate and is never referenced, copied, or symlinked from this repo.
- Using Walker's AACRAO-paid Claude seat to **develop and demo** is approved. No AACRAO Google Workspace connectors, Drive, NotebookLM, or GitHub org touch this project.

## 3. Architecture

```
┌──────────────── user machine ────────────────┐
│ tkinter GUI (PyInstaller .exe / binary)      │       ┌──────────── Dify ─────────────┐
│  ▸ tape-counter stage indicator [n/6]        │ HTTP  │ one published WORKFLOW app    │
│  ▸ LED compliance rows                       │──────▶│ per stage (+ baseline app)    │
│  ▸ APPROVE / REVISE / ESCALATE gates         │◀──────│ knowledge base = firm pack    │
│  ▸ run log (JSON) → replay mode              │ JSON  │ model providers ──────────────┼─▶ Gemini free /
│ local helpers: pdfplumber, openpyxl,         │       └───────────────────────────────┘   GitHub Models /
│   python-docx (RFP in; .xlsx/.docx out)      │                                           Ollama
└──────────────────────────────────────────────┘
          eval harness (Python CLI) calls the same Dify endpoints
```

**The GUI owns the human gates and state; Dify does each step.** Each stage is its own published Dify workflow app (`POST /v1/workflows/run`, one `app-` key per app). The GUI calls stage N, shows the result, and the user approves, edits, or revises; the approved output becomes stage N+1's input. This sidesteps any question of whether Dify can pause a workflow for approval.

**Stages:** 1 intake → 2 requirements/compliance matrix → 3 retrieve + assembly map → 4 draft cover letter and "understanding" section (cited) → 5 forms list (stub) → 6 compliance agent (per-row evidence check → pass/flag/missing → back to drafting or ESCALATE). A router step classifies RFP shape (Parts / Tabs / Sections). **Pricing, signatures, and submission always escalate to a human.**

| Decision | Choice | Why |
|---|---|---|
| Orchestration, RAG, model switching | **Dify** workflow apps + knowledge base + model providers | Prof. recommendation; visual workflow doubles as the architecture diagram; model-neutral without our own adapter |
| Dify environment | **Dify Cloud only** (decided 2026-11-14). Walker builds and runs evals in his workspace. **Each teammate imports the DSL into their own free Dify Cloud workspace and adds their own model keys**; the demo uses Walker's workspace. No local Docker Dify | Provider keys are per-workspace in Dify, so "bring your own key" means "bring your own workspace". Avoids running a Docker stack. Risk: eval runs spend Walker's Cloud/model quota, so throttle, cache and resume |
| Moving workflows between environments | Dify **DSL export/import** (YAML), committed to `dify/` | Versioned, reproducible |
| Publishing | API serves the **published** version only, so republish after every prompt change | Also how baseline → final prompt versions are tracked |
| Baseline | A separate minimal Dify app (zero-shot "respond to this RFP") | Same infrastructure as the final system, so the comparison is clean |
| Python (`uv`, 3.11+) | GUI, eval harness, firm-pack → knowledge-base loader, file I/O | Light deps only: `requests`, `pdfplumber`, `openpyxl`, `python-docx` |
| GUI | tkinter, amber-phosphor cassette-futurism, background thread for HTTP calls, **replay mode** from run logs | Stdlib; demo survives rate limits/network loss |
| Inputs / outputs | Text PDF/DOCX RFPs in; `.xlsx` matrix + assembly map, `.docx` draft, JSON run log out | Scanned PDFs out of scope (stated limitation) |
| Secrets | `.env` (gitignored): `DIFY_BASE_URL`, `DIFY_STAGE{n}_KEY`, `DIFY_BASELINE_KEY`; GUI config in the user config dir via first-run settings screen or a privately shared `basilisk.ini` | Never in repo or binary |
| **Dropped** | `SKILL.md` front-end, our own `openai`-SDK adapter + `models.yaml`, MCP server, local Chroma/bge embeddings | Existed for outside adopters or are now handled by Dify. (LiteLLM was rejected earlier over its Mar 24, 2026 PyPI compromise; that point is moot now but worth one line in governance.) |

## 4. Firm pack (simplified)

```
firm-packs/meridian/
  firm.yaml          # legal name, address, contacts, certifications, "by the numbers"
  library/*.md       # reusable blocks; YAML frontmatter: type, tags, last_reviewed
  bios/*.md
  case-studies/*.md
  templates/         # proposal shapes: parts / tabs / sections
  style.md
  guardrails.yaml    # never-generate list: pricing, signatures, submission
  PROVENANCE.md      # generation prompt + public sources per file
```

- A Python loader uploads the pack into a Dify knowledge base via Dify's API.
- About 20 docs: firm facts, 3 methodology blocks, 6 bios, 6 case studies at fictional colleges, standard form answers, a rate card the tool may only *quote*. Every file is stamped `SYNTHETIC – fictional firm`.
- **Planted gaps** (e.g., a missing certification, a bio with no publications) test that the tool flags gaps instead of inventing.

## 5. Evaluation plan

- **Test set:** 6 publicly posted higher-ed consulting RFPs from public institutions, **excluding any AACRAO bid on** (Walker checks each against the private list). Sources in `eval/rfps/SOURCES.md`. The team builds the answer keys.
- **Baseline vs. final:** the baseline Dify app vs. the full staged pipeline.
- **Metrics:** requirement-extraction recall and precision vs. key; disqualification-risk items caught; invented facts (claims without a library source); planted-gap flag rate; consistency across runs; latency; tokens.
- **Models, $0 budget (decided 2026-11-15):** **Gemini 3.5 Flash is the primary model for all six RFPs.** Groq `openai/gpt-oss-120b` is a labelled *secondary* row on Roswell only (the one RFP under Groq's free 8,000 tokens-per-minute cap; every Groq free model tested has the same cap). Not pursued: Mistral (free plan issues no API keys), GitHub Models (retired), Cerebras (no longer free), chunking for Groq (confounds the baseline comparison), paid tiers. Anyone with a paid key can import the DSL, add their provider, and switch the LLM node; no app logic depends on Gemini. Original text follows: Gemini Flash (free tier) and a GPT-class model via GitHub Models (free) as Dify providers; no Ollama floor row (Dify Cloud can't reach a local Ollama), so the floor is the weakest free hosted model. Re-verify free-tier limits (models and Dify Cloud message credits / knowledge-base caps) at build time.
- **Runs** go against **Walker's Dify Cloud workspace**, throttled, cached and resumable; may drop to 2 runs per config due to rate limits.
- **Token budget: we trade some accuracy for lower token spend, on purpose (decided 2026-11-16).** Both free tiers are binding: Groq allows 200K tokens/day and 8K/minute, and Gemini allows about 20 requests/day. Stage 3 evals alone used up Groq's daily cap on 2026-11-15. Rules:
  1. **Iterate on the short fixture** (`eval/fixtures/roswell-7.txt`, about 15K tokens per Stage 3 run). Full RFPs only for final scored runs.
  2. **3 runs per config** while iterating (was 5); 2 for full-RFP final runs if needed. Report n next to every number.
  3. **One smoke run after each prompt change.** Only do the other runs if it isn't obviously broken.
  4. **Stage 3 Top K 8 → 5**, Groq **Reasoning Effort low** on every Groq node.
  5. **Stage 6 checks 8 requirements per call** and returns short fields (no echoed requirement text, 15-word quotes).
  6. **Gemini only for long single reads** (baseline, Stage 2, Stage 3 sections on full RFPs), never inside an iteration.
  **Why it is acceptable:** the guardrails (cite-or-flag, NOT FOUND IN EXCERPTS, always-escalate rules) stay in place, so lower accuracy should mostly show up as extra FLAG / NOT FOUND rows for a person to clear, not as invented facts. The eval checks this: if invented citations or unsupported claims rise after a cut, undo that cut. Report this in section 7 as a cost-of-free-tier finding.
- **Budget per full pipeline run (added 2026-11-17).** "m" = measured, "e" = estimate. Groq free: 200K tokens/day, 8K/minute. Gemini free: about 20 requests/day.

  | Stage | Model | roswell-7 fixture | Roswell (full) | Arizona (longest) |
  |---|---|---|---|---|
  | 2 Matrix | Gemini | 1 req, 1.5K (m) | 1 req, 8.8K (m) | 1 req, 21.9K (m) |
  | 3 Sections | Groq on fixture, Gemini on full RFPs | in the row below | 1 Gemini req | 1 Gemini req |
  | 3 Map | Groq | 15.5K (m, 7 sections, Top K 5) | ~17K (e, ~8 sections) | ~35K (e, ~16 sections) |
  | 4 Draft | Groq | 5.3K (m, 3 sections at ~1.8K) | ~8K (e, cap 4) | ~8K (e, cap 4) |
  | 6 Check | Groq | 3.4K (m, 1 chunk, 7.4K-char draft) | ~10K (e, 3 batches x 1-2 chunks) | ~25K (e, 4 batches x 2 chunks) |
  | **Total** | | **24.3K Groq + 1 Gemini (m), 2 min 23 s** | **~35K Groq, 2 Gemini** | **~70K Groq, 2 Gemini** |

  **What it means:** one person can do about 8 fixture runs a day. **Final eval plan:** baseline + Stage 2 on all 6 RFPs x 2 runs (about 24 Gemini requests: 2 days of one key, or one day across two people), and the **full pipeline on 3 RFPs x 2 runs** (about 250K Groq tokens: split across 2 or 3 teammates' keys, one day). Same models and prompts in every workspace, so results pool. Record which workspace ran what (the `config` label). Replace the "e" numbers as soon as they are measured.
- **Business-value baseline:** published proposal-management benchmarks (APMP, Loopio/RFPIO reports) + one timed manual draft vs. a tool-assisted draft. Targets: ≥95% mandatory requirements extracted, zero invented or stale firm facts, ≥50% faster to a reviewable first draft.

## 6. Delivery to teammates and professor

- **GUI binaries:** PyInstaller, built by **GitHub Actions** on a version tag for Windows, macOS, and Linux and attached to a GitHub Release (private repo, so collaborators only). Builds are unsigned: document the SmartScreen "More info → Run anyway" and macOS right-click → Open steps.
- **Backend:** each person imports the DSL from `dify/` into their own Dify Cloud workspace, adds their own model keys, publishes the apps, and puts their own base URL + app keys in their own `basilisk.ini`. For the demo and for anyone without a workspace, Walker can send a `basilisk.ini` pointing at his workspace (spends his quotas).
- **Technical fallback:** `uvx --from git+https://github.com/guttertothestars/project-cobalt-basilisk basilisk`.
- **Teammate flow:** download from Releases → run → load `basilisk.ini` → load an RFP.

## 7. Governance callouts (report §8)

- **"When you aren't paying, you are paying"** (headline for this section): our free tiers cost us either data rights (Gemini's free tier may train on inputs) or engineering work (Groq's free plan caps at 8,000 tokens/min, which would force chunking the RFP and changing the pipeline). Mistral's free plan no longer issues API keys at all, and GitHub Models was retired mid-project. A funded firm pays for no-training terms and sane limits.
- Free tiers (models and Dify Cloud) may use inputs for training. That's acceptable here (public RFPs + synthetic content only); a real firm needs a no-training or enterprise tier.
- Prompt injection via untrusted RFP text.
- Shared app keys in `basilisk.ini`: anyone holding them can spend Walker's quotas. Rotate them after the semester.
- Supply-chain risk: pinned `uv.lock`; LiteLLM incident as an example.
- Stale facts (`last_reviewed`); hallucinated firm facts (cite-or-flag rule).
- Human sign-off on every submission; pricing, signatures, and submission never automated.
- Why the client is fictional: the real firm's data-sharing decision is itself a governance finding.

## 8. Path to production (report §9 subsection, not built)

Dify is right for prototyping and evaluation. A funded firm would move to a **direct API integration with a frontier model on a no-training/enterprise tier**, likely without Dify. The **prompts, compliance-matrix schema, eval harness, and test set carry over unchanged**; only the orchestration layer is swapped.

## 9. Team workflow

Walker builds v0 and hands it to the team to pick apart. Team's first jobs: answer keys for the 6 RFPs, critique of v0, report sections.

**Working on any machine:** `git pull` → Claude Code in the repo (it reads `CLAUDE.md` → this file) → work → update Status/Next steps → commit → `git push`. Per-machine setup that doesn't travel with the repo: `.env`, `uv sync`.

**v0 must work:** Stage 2, Stage 3, Stage 6 compliance agent as Dify apps; firm-pack loader; CLI eval harness; starter Meridian pack; baseline app.
**v0 rough OK:** Stage 4 drafting, tkinter GUI, `.docx` output.
**v0 stubbed:** Stage 5 forms (list only).

---

## Status (update every session)

- **2026-11-05:** Scope finalized through a grill-me session. Repo skeleton created. **No code yet.**
- **2026-11-14:** Skeleton pushed to `guttertothestars/project-cobalt-basilisk` from Walker's Linux Mint ThinkPad T470 (`~/gwu/istm6227_genai_with_biz_applications/group_project/project-cobalt-basilisk`). Commit identity: GitHub noreply. Claude Code running on the Mint machine. **Architecture pivoted to Dify** (prof. recommendation): Dify Cloud and local Docker were both considered; **superseded same day: Cloud only** (see decision table). Dropped `SKILL.md`, own model adapter, MCP, local embeddings. Audience narrowed to team + professor.
- **2026-11-14 (later):** Repo housekeeping done: added `CLAUDE.md` and `dify/`; updated README, `.env.example`, `.gitignore` for Dify; removed `models.example.yaml` and `skill/`.
- **2026-11-14 (later still):** Next-steps item 3 drafted: six candidate RFPs in `eval/rfps/SOURCES.md`, all verified as text PDFs from issuer sites. **Walker approved all six on 2026-11-14.** PDFs downloaded and committed to `eval/rfps/`.
- **2026-11-14 (evening):** **Decision: Dify Cloud only, no local Docker Dify.** A Dify stack already runs on Walker's ThinkPad; it is not used by this project and was not inspected. Added v1 prompts, a Python Dify client and a smoke-test script for item 4; the Dify workspace, provider keys and the two apps still need to be created by Walker in the Cloud UI.
- **2026-11-14 (night):** Item 4 partly done. Dify Cloud (Walker's Sandbox workspace) has Gemini via an existing `dify_cloud` credential. **Gemini 2.5 Flash is closed to new users; Stage 2 uses Gemini 3.5 Flash** (Dify's error suggested 3.8 Flash; Walker chose 3.5; temperature not adjustable on 3.x, so runs vary; report as a finding). `basilisk-stage2` v1 built and published; smoke test on the Roswell RFP (26,309 chars, so input length is fine to at least that) returned 17 requirements in 18 s, 8,792 tokens. v1 output is valid JSON but wrapped in a ```json fence (client must strip it). **Education verification done: workspace is now Dify Professional** (50 apps, 3 team seats, 500 docs, 5 GB knowledge, unlimited API rate); app cap no longer a constraint. Walker confirmed the education plan outlasts the course. **Decision: keep the "everyone imports the DSL into their own workspace" plan** (the 3 seats are not used for teammates). Unrelated lab apps deleted. Still to do: baseline app, test the longest RFP (Arizona, ~80k chars), export DSL.
- **2026-11-15:** `basilisk-baseline` v1 built and published (Gemini 3.5 Flash). Smoke tests via the Python client pass for both apps. Baseline on Roswell: 43 s, 12,540 tokens, and it **fabricated an entire firm** (name, signatory, phone, certification number, résumés), the headline "before" example. Stage 2 on the longest RFP (Arizona, 81k chars): 26 s, 21,866 tokens, 26 requirements through to the end of the document, so no input-length limit up to ~81k. DSL exports committed to `dify/` (Dify Cloud exports `.ifpkg`; readable `.yml` copies alongside). **Item 4 done.**
- **2026-11-15 (later):** Second model family added: **Groq `openai/gpt-oss-120b`** via the GroqCloud plugin in Dify (free plan, no card; Mistral's free plan no longer issues API keys, GitHub Models retired, Cerebras no longer free). Built as `basilisk-stage2-groq` (clone of Stage 2, same prompt; Max Tokens 32766, other params default). Roswell: 5.5 s, 7,755 tokens, 31 requirements vs Gemini 3.5 Flash's 17 (not yet scored against a key; several Groq items look like RFP terms rather than offeror requirements). **gpt-oss output includes a visible `<think>` block** plus a ```json fence; `dify_client.extract_json` strips both. **Groq free plan hard-caps requests at 8,000 tokens per minute for gpt-oss-120b**: the Arizona RFP (18,103 tokens requested) failed with HTTP 413; Roswell (~7.7k total) squeaked through. So the free Groq tier can only take RFPs under ~7k tokens (roughly 25k characters), which excludes most of the test set. **Decision: Groq stays as a Roswell-only secondary row.** DSL export for the Groq app still to do.
- **2026-11-15 (firm pack):** Item 5 part 1 done: Meridian firm pack drafted in `firm-packs/meridian/` (26 files: firm.yaml, style.md, guardrails.yaml, 8 library blocks, 6 bios, 6 case studies, 3 templates, PROVENANCE.md). All stamped SYNTHETIC; no AACRAO or real-firm material; not written from the test RFPs' text. Nine planted gaps registered in `eval/planted-gaps.md` (outside the pack). **Needs team review** for plausibility and consistency. Loader and Dify knowledge base still to do.
- **2026-11-15 (loader):** Item 5 done. `scripts/load_firm_pack.py` creates/updates the Dify knowledge base from the pack (26 docs; skips README/PROVENANCE; idempotent by path). First attempt used Dify's default embedding (OpenAI `text-embedding-3-small` via hosted credits) and 10 docs failed with `Quota Exceeded`; rebuilt with **`gemini-embedding-001`** pinned via `DIFY_EMBEDDING_MODEL`/`DIFY_EMBEDDING_PROVIDER`. All 26 indexed; a test retrieval for "SOC 2 certification" returned `library/data-handling-and-security.md` (the block that states no attestation is claimed). Knowledge base ID is in Walker's local `.env`.
- **2026-11-15 (Stage 3 design):** `docs/stage3-design.md` plus prompts `stage3_sections_v1.md` and `stage3_map_v1.md` written (extract required sections -> iterate: retrieve from the firm-pack knowledge base -> map to library blocks with READY/PARTIAL/CUSTOM/ESCALATE and NOT ON FILE gaps). Not yet built in Dify. Loader now prepends `Source file:` to each document (only the first chunk keeps it; workflows cite via chunk titles).
- **2026-11-15 (Stage 3 build):** Walker built `basilisk-stage3` in Dify (Start -> LLM sections -> Code parse -> Iteration[Retrieval -> Code format -> LLM map] -> End). First test on a 7-section Roswell paragraph: runs end to end (75 s, 15.7K tokens), no invented facts, correct ESCALATE/PARTIAL statuses, but poor retrieval (wrong blocks, false gaps). Revised prompts + design pushed (search_query per section, Code "query" node, Top K 8, templates excluded from citations, NOT FOUND IN EXCERPTS vs NOT ON FILE). Walker to apply the changes in Dify and re-test.
- **2026-11-15 (quota wall):** Stage 3 published; first API run failed: **Gemini free tier allows only 20 requests per day for this model** (error names `gemini-3.6-flash`; resets after ~9.6 h). Our testing today used it up. Call budget per run: baseline 1, Stage 2 1, Stage 3 about N+1 (N = sections; ~8 for Roswell, ~16 for Arizona), Stage 6 more. A full eval (6 RFPs x 2 runs x all configs) is hundreds of calls, so free Gemini cannot carry it. **Decision (Walker): stay at $0 and split work across free tiers**: Gemini for the few long-context calls (baseline, Stage 2, Stage 3 section extraction), Groq gpt-oss-120b for the many small calls (Stage 3 per-section map; later Stage 6 per-requirement checks). Report framing: the digital divide; free tiers shape the architecture (Gemini: 20 requests/day; Groq: 8K tokens/min, 1K requests/day). Spec in `docs/stage3-design.md`.
- **2026-11-15 (hybrid test, retrieval fix):** `basilisk-stage3-hybrid` (Gemini for sections, Groq gpt-oss-120b for the per-section map; 7-section Roswell paragraph: 23 s, ~9.6K tokens, no failures). Groq follows the hardened prompt (no templates cited; `NOT FOUND IN EXCERPTS` wording) but is less consistent than Gemini (e.g. the travel-policy gap appeared in one run and not the next; only 2 of 6 bios cited). Root cause of the thin Personnel retrieval: pack files were split into 2 chunks each, so one document used two of the top-K slots. Loader now indexes **one chunk per file** (custom segmentation, max 1,500 tokens); direct retrieval check: all 6 bios in the top 10 for a personnel query. Iteration output now set to `Code - Clean / row`: rows are clean JSON (no `<think>`); `assembly_map` is `Array[String]`, so consumers must `json.loads` each element. Re-run of the 7-section paragraph (41 s): Personnel cites 3 of 6 bios; References correctly short by one (planted gap 4); Transmittal and Campaign form ESCALATE (gap 9); **travel-policy gap (7) missed again** and the Cost row's custom_work implies a travel policy exists (mild hallucination, status PARTIAL instead of ESCALATE). Candidate fix: harder Cost-specific instruction, or run the map on Gemini and compare. Exported `dify/basilisk-stage3-hybrid.ifpkg` (Sections on Gemini, Map on Groq, Iteration output Code - Clean); checked: no secrets, knowledge base ID is encrypted so teammates must re-select their own KB after import.
- **2026-11-15 (eval harness built):** `scripts/run_eval.py run|score` + `src/cobalt_basilisk/evalkit.py` + `tests/test_evalkit.py`. `run` saves raw outputs per (config, RFP, run) under gitignored `eval/results/runs/`, is resumable, stops on quota errors. `score` is offline replay: planted-gap flag rate (heuristic regexes), invented/disallowed citations, unsupported NOT ON FILE claims, unusable references cited, status agreement across runs, latency, tokens, and Stage 2 recall/precision vs `eval/answer-keys/<rfp>.json` (format in that README). Fixture in `eval/fixtures/` reproduces the known travel-gap miss. Still needed: team answer keys; run with real RFPs after Gemini reset. **Map prompt v2 (rules 7-8) tested 2026-11-15** on `basilisk-stage3-hybrid` (Sections and Map both on Groq, `roswell-7.txt`, 5 runs, config `map-v2`): Cost row ESCALATE with `NOT ON FILE: travel policy` in **5/5** runs (gap 7 fixed; was missed in 2 of 3 before). Remaining weaknesses: Transmittal escalated only 3/5 (PARTIAL/CUSTOM twice), References says 'need at least two more' in several runs although only one more is needed, status agreement across runs 86%. Groq 429s make runs slow (~90 s) but the app's retry recovers them (`partial-succeeded`). Use `--app stage3-hybrid` (key `DIFY_STAGE3_HYBRID_KEY`); `DIFY_STAGE3_KEY` belongs to the all-Gemini app. NOTE: the published hybrid app currently has Sections on Groq; switch back to Gemini for long RFPs.
- **2026-11-15 (late night, recorded 2026-11-16):** **Map prompt v3 (rules 9-10)**: signed sections (transmittal, cover letter, signed forms) always ESCALATE, and References states the exact shortfall. Tested on `stage3-hybrid` (Groq), `roswell-7.txt`, config `map-v3`: **3 of 4 runs completed. Planted gaps flagged 12/12 (100%)**, up from 85% on v2. Transmittal ESCALATE in 3/3. No bad citations. Status agreement 79%. Run 4 failed because Groq's daily token cap (200K TPD) was used up. Remaining issue: Personnel/References retrieval sometimes shows only one case study, so References asks for "two additional" references when only one is needed. The likely cause is long RFP-style `search_query` strings. **Sections prompt changed** so queries are 3-6 content-type keywords (commit 292e6c9). **Not yet tested**, and it has to be pasted into the published Dify app first.
- **2026-11-16:** **Token budget decision** (section 5): accept lower accuracy for lower token spend; 3 runs per config, fixture-first, Stage 3 Top K 5, Stage 6 batches of 8. `sections-v2` re-test cut to 3 runs.
- **2026-11-16:** **Stage 6 compliance agent designed** (`docs/stage6-design.md`, prompt `stage6_check_v1.md`): per-requirement PASS/FLAG/MISSING/ESCALATE with a word-for-word quote from the draft as evidence, and `GUARDRAIL:` notes for prices, signatures, and uncited certifications. Requirements go **8 per Groq call** (was 4 in the first draft) so a full RFP check fits the 200K/day token cap. No retrieval in v0 (uncited firm facts are FLAGged). Test fixture with planted defects and an expected-result table: `eval/fixtures/stage6-roswell-{requirements.json,draft.txt}`. Code nodes tested locally. **Built and published as `basilisk-stage6`** (key `DIFY_STAGE6_KEY`; export `dify/basilisk-stage6.ifpkg` checked: no secrets, wiring matches the design). Harness now takes `--input NAME=FILE` for multi-input apps, and `score` has a Stage 6 table (status match vs `eval/fixtures/stage6-roswell.expected.json`, quotes found word for word in the draft, guardrail notes, agreement across runs). **Not yet run against the model** (Groq daily cap). `sections-v2` Stage 3 re-test: Groq daily cap still used up at 03:35 UTC; a background retry loop is running.
- **2026-11-16 (exports):** Stage 6 re-exported with temperature 0.2. **Removed `dify/basilisk-stage3.ifpkg`** (the all-Gemini Stage 3 app): its prompts were out of date and it runs Gemini inside the loop, which the token budget rules out. **`basilisk-stage3-hybrid` is the Stage 3 app to share.** Its export is stale (missing map rules 9-10 and the new Sections prompt; Top K is actually 10). Re-export once after the sections-v2 test and the Top K 5 / reasoning-low change. Baseline, Stage 2 and Stage 2 Groq exports are current. Teammate onboarding waits for that re-export plus a setup checklist in `dify/README.md`.
- **2026-11-16 04:25 UTC:** Groq still capped (198,079/200K used). Groq's daily limit is a rolling 24 h window, so Sunday's heavy use frees up gradually through Monday afternoon and evening (Eastern); it should be fully clear by about 10:30 PM ET Monday. Retry loop stopped. **Run order when quota returns (cheapest first):** (1) Stage 6 smoke, 1 run, about 5K tokens; (2) `sections-v2` Stage 3, 3 runs, about 45K; (3) Walker sets Top K 5 + reasoning low, then 1 `topk5` run.
- **2026-11-16 (GUI v0):** tkinter deck built: `src/cobalt_basilisk/gui.py` (amber-phosphor look, cassette reels that spin while a stage runs, `[n/6]` tape counter, stage rail with LEDs, LED-coloured result tables plus a detail pane, gates RUN / APPROVE / REVISE / EDIT (JSON) / ESCALATE / BACK TO DRAFT, log console) over `src/cobalt_basilisk/pipeline.py` (no-GUI part: stage definitions, `.env` / `basilisk.ini` config, Dify calls, parsing, JSON run log written after every event to the user data folder, **replay mode**). Stage 4 = load or paste a draft (drafting app not built); Stage 5 = forms checklist built from Stage 3's ESCALATE rows and NOT ON FILE gaps (no model call). Launch: `PYTHONPATH=src python3 -m cobalt_basilisk [--replay LOG] [--rfp FILE]`, or `pip install -e .` then `basilisk`. Added `pyproject.toml`. Tested by driving all 6 stages in replay with screenshots (dev log: real Stage 3 run plus hand-made Stage 2/6 outputs; **not committed**). Headless tests in `tests/test_pipeline.py`. **No real demo replay log yet:** record one live once Groq resets (it becomes the presentation fallback). Not yet: `.xlsx` / `.docx` export, settings screen, PyInstaller.
- **2026-11-16 (GUI v0.1 look):** Text contrast raised (secondary text 7.5:1, disabled 4:1). Added: **tape-used odometer** (rolling digit wheels; tokens this session) with an LED meter scaled to Groq's 200K/day free cap, which puts the token-budget story on screen; **cassette transport keys** (PLAY = run, REW = revise, red REC = approve, cyan EJECT = escalate, plus EDIT and BACK TO DRAFT; the running key stays held down with its LED lit); **boot sequence** that is a real settings check (Python/Tk, firm pack on disk, Dify URL, each stage key, run-log folder, mode; no network; any key skips it); **cassette label strip** (SIDE A live / SIDE B playback, RFP name, requirement and section counts). Reduced motion: `--calm` or View > Reduce motion (no boot, no spin, no roll). Ideas parked for later: TAPE FULL / NO CARRIER error wording, teletype row reveal, tape-strip progress, green-bar print preview for export.
- **2026-11-16 (GUI polish):** Displayed name is now **PROJECT COBALT BASILISK** (beta code name) with a tilted red BETA stamp. Glowing LEDs (halo, bezel, hot centre, glint) on the stage rail, legend and key lights; phosphor bloom on the title and stage counter (Tk has no alpha, so glows are painted in blended-colour rings). **Fixed:** the tape odometer could get stuck twitching (its minimum step overshot its stopping threshold, so it bounced forever); it now never steps past the target. Each odometer wheel is now its own small canvas, so rolling digits are clipped cleanly.
- **2026-11-16 (late, Groq reset):** **`sections-v2` scored** (`stage3-hybrid`, roswell-7, 3/3 runs): planted gaps **12/12 (100%)**, 0 bad citations, **status agreement 93%** (up from 79% on map-v3), median 108 s / 15.3K tokens. The keyword-style search queries fixed the run-to-run drift. **Stage 6 had a broken Code - Clean node** (its `def main` line was lost when pasted, so it raised IndentationError; the committed export had the same defect and the earlier export check missed it). Walker fixed and re-exported; all three Code nodes now parse. **Stage 6 smoke (`stage6-v1`, 1 run, 3 s, 2.5K tokens): status match 5/7 (71%)**, guardrail notes 2/2 (signature, price), verbatim quotes only 2/5 (the model shortens quotes with "..."). Misses: **R2 PASS on the uncited SOC 2 claim** (should FLAG) and R7 MISSING instead of ESCALATE. **Demo recording:** new `scripts/record_demo.py` runs the real pipeline headless (same code as the GUI) and writes a GUI run log, and `--resume` appends stages. Recorded **`eval/replays/roswell-7-demo.json`** (roswell-7 + the seeded Stage 6 draft; Stage 2 Gemini 7 s, Stage 3 83 s / 15.2K, Stage 6 15 s / 2.9K). Replay: `PYTHONPATH=src python3 -m cobalt_basilisk --replay eval/replays/roswell-7-demo.json`. In this take Stage 6 again passes R2 and marks R1 FLAG / R3 FLAG (expected ESCALATE / MISSING), so it shows real run-to-run variance; re-record after Stage 6 prompt v2. About 55K Groq tokens used tonight.
- **2026-11-17 (Stage 4 built, v0 for teammates):** **Stage 4 drafting designed and built** (`docs/stage4-design.md`, prompt `stage4_draft_v1.md`). Design: **assemble locally, draft only the gaps.** READY rows from prose blocks are pasted as written with `[SOURCE: ...]`; PARTIAL/CUSTOM rows (and READY rows that cite `firm.yaml`) get one Groq call each, with the cited firm-pack files read from disk and sent in the call, so **the Dify app has no knowledge-base node** and imports without re-linking; ESCALATE rows become `[[ESCALATE: ...]]` placeholders; at most 4 model-drafted sections per RUN (`BASILISK_STAGE4_MAX`). Dry run on the demo map: 3 of 7 sections need the model at about 1.3-1.9K input tokens each. **Stage 6 now splits long drafts** at section headings (9,000-char chunks) and merges per requirement (ESCALATE wins, then PASS > FLAG > MISSING; GUARDRAIL notes kept). GUI: Stage 4 RUN/REVISE, progress lines per section, BACK TO DRAFT sends the fix list to Stage 4 as notes, Stage 4 key on the boot screen. `scripts/make_stage4_dsl.py` generates `dify/basilisk-stage4.{yml,ifpkg}` from the prompt (hand-built from the Stage 6 export's structure; **not yet imported into Dify**). `record_demo.py` records Stage 4. Tests: `tests/test_stage4.py` (7). Teammate setup guide in `dify/README.md`; budget table in section 5. **Not yet run against the model.**
- **2026-11-17 (first full live run):** Walker imported `basilisk-stage4` (the hand-built DSL imported cleanly), set Stage 3 hybrid Sections back to **Gemini 3.5 Flash**, **Top K 5**, Map **Reasoning Effort low**, published both, re-exported both (checked: settings as intended, no keys). **First end-to-end live run, Stages 2 → 3 → 4 → 6 on roswell-7, recorded as `eval/replays/roswell-7-full.json`** (now the demo replay): Stage 2 19 s / 1.5K (Gemini), Stage 3 62 s / 15.5K, Stage 4 37 s / 5.3K (3 sections drafted), Stage 6 25 s / 3.4K; **24.3K Groq tokens and 1 Gemini request in total**. Hand check of the draft: **no invented firm facts** (every Profile fact is in `firm.yaml`; Approach text is all from cited blocks), no price, no signature, all three ESCALATE sections left as placeholders. Problems: (1) **References asks for two more when one is needed**: Stage 3 retrieved only Larkspur, not Northgate (both `reference_available: true`), and Stage 4 sees only cited files; the old Stage 3 retrieval issue, possibly worse at Top K 5. (2) Stage 6 marked the transmittal letter FLAG instead of ESCALATE (same as the earlier take). (3) Style slips: "two thousand thirteen" spelled out; Approach mixes registrar-review content into an SEM RFP (sourced, but off-topic). Stage 6 verdicts otherwise reasonable: R2-R4 PASS, R5 FLAG, R6-R7 ESCALATE.
- **2026-11-17 (References fix):** Stage 4 now gives a References section **every case study marked `reference_available: true`**, whatever Stage 3 retrieved, plus a note with the exact usable count that overrides the map's shortfall (local, no extra tokens; test added). Live re-run of Stages 4 and 6 on the same Stage 2-3 results (5.7K + 3.6K tokens): the draft now lists **Larkspur and Northgate** and asks for **exactly one** more reference; every figure checked against the case studies. Stage 6 this time: R1 ESCALATE (correct), R3 FLAG (resumes not attached), R5 FLAG (one more reference), R2/R4 PASS, R6/R7 ESCALATE. This take replaced `eval/replays/roswell-7-full.json` (the earlier take is in git history). Still open: the Stage 4 model spells out numbers ("forty-one %"); Stage 6's R1 verdict varies between runs (FLAG last time).

## Next steps

1. Walker: invite teammates (`gh api -X PUT repos/guttertothestars/project-cobalt-basilisk/collaborators/<user>`).
2. ~~Repo housekeeping~~ (done 2026-11-14).
3. ~~Pick 6 RFPs~~ (approved). Done: PDFs committed. Optional: swap in Collin's staffing-study RFP if its PDF is obtainable; no registrar-review RFP found.
4. ~~Dify Cloud: providers, baseline app, Stage 2 app, Python check, DSL export~~ (done 2026-11-15). Note: GitHub Models was retired 2026-07-30, so only Gemini is configured; a second model family is still TBD for the comparison.
5. ~~Meridian firm pack + loader + Dify knowledge base~~ (done 2026-11-15). Team still to review the pack for plausibility.
6. **v0 is ready to hand over.** Walker: invite teammates (item 1) and point them at `dify/README.md`. Fixes, cheapest first, each with one smoke run: (a) ~~References retrieval~~ (done 2026-11-17, in Stage 4); (b) **Stage 6 prompt v2**: a letter or any signed section is ESCALATE, never FLAG; uncited certifications FLAG (the SOC 2 miss); quotes exact, no "..."; (c) Stage 4 prompt: numbers and years as numerals (it wrote "two thousand thirteen", "forty-one %"); use only blocks that match the RFP's service line. Then score `sections-v2` vs `topk5` agreement on 3 runs if quota allows.
7. ~~tkinter GUI + replay mode~~ (v0 done 2026-11-16). Demo replay logs: **`eval/replays/roswell-7-full.json` (all stages, use this one)**; `roswell-7-demo.json` (Stages 2, 3, 6 on the seeded draft); **re-record with `scripts/record_demo.py` after Stage 6 v2 and after any prompt change, and record every live run we can as demo material.** Optional: a full-Roswell take (needs Stage 3 Sections back on Gemini for the long input). Next: `.xlsx` matrix and `.docx` export; then PyInstaller + GitHub Actions release workflow.
8. Export DSL to `dify/` → teammates import into their own Cloud workspaces with their own keys → hand v0 to team; assign answer keys.

## Open items

- Optional: ask Prof. Chung whether publishing the repo under MIT is fine.
- Verify current Dify API field names and free-tier limits during the build.
