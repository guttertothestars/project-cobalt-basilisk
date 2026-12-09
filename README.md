# Project Cobalt Basilisk

A model-neutral RFP response assistant for consulting firms. It reads an RFP, builds a compliance matrix, pulls reusable content from your firm's library, drafts the custom sections, and checks the draft for gaps. A human approves every stage. Pricing, signatures, and submission are never automated.

ISTM 6227 (GenAI with Business Applications), Fall 2026, Group 6.

**Try it (no keys, no programming):** download the app for your system from [Releases](https://github.com/guttertothestars/project-cobalt-basilisk/releases), open it, and choose **File → Replay** to step through a recorded run on a real RFP. [docs/QUICKSTART.md](docs/QUICKSTART.md) walks through it, including the unsigned-app warnings on Windows and macOS.

## Results

Tested on six publicly posted higher-ed consulting RFPs ([eval/rfps/SOURCES.md](eval/rfps/SOURCES.md)) against a fictional firm with deliberately planted gaps. The team drafted an answer key for each RFP.

- **Baseline (one prompt, "write a proposal"):** invented an entire firm on the first RFP: name, signatory, phone, certification number, résumés.
- **Requirement extraction (Stage 2):** recall against the answer keys rose from **46% to 79%** (mandatory items 50% → 80%, precision 59% → 68%) when the prompt changed from a plain request to one row per checkable item with a sweep list of requirement types. 6 RFPs × 2 runs each.
- **Planted gaps (Stage 3):** flagged **12 of 12** (3 runs on a 7-section excerpt of one RFP) instead of being filled with invented content.
- **Compliance check (Stage 6):** on a prepared test draft (5 runs), status matched the expected answer in **30 of 35** checks (86%); every signed item was escalated to a person (15 of 15).

These are small samples, and the answer keys are AI-assisted drafts still marked as pending a human check; [eval/results/summary.md](eval/results/summary.md) has the per-RFP figures and [HANDOFF.md](HANDOFF.md) (the development log) has the caveats. Running with your own Dify workspace: [dify/README.md](dify/README.md). Building the app: `pip install -e . pyinstaller && pyinstaller --noconfirm basilisk.spec`; pushing a `v*` tag builds Windows, macOS and Linux releases (`.github/workflows/release.yml`).

## Layout

```
dify/                  Dify DSL exports (baseline + one workflow app per stage)
src/cobalt_basilisk/   Python package: tkinter GUI, eval harness, firm-pack loader
  prompts/             versioned prompt files (baseline -> final)
firm-packs/meridian/   example firm pack: FICTIONAL firm, synthetic content
eval/                  test RFPs (public only), answer keys, results
docs/                  report drafts, diagrams
CLAUDE.md              instructions for Claude Code sessions
.env.example           Dify URL and app keys -> copy to .env
```

Orchestration, retrieval, and model switching run on Dify. The Python side is a thin GUI and eval harness that call the published Dify apps over HTTP.

## Make it your own

Copy `firm-packs/meridian/` to `firm-packs/<your-firm>/`, replace the files with your content, and load it into a Dify knowledge base with `scripts/load_firm_pack.py`, then point the GUI at it with `BASILISK_FIRM_PACK` in `.env`. No code changes needed.

## License

MIT. See [LICENSE](LICENSE). The Meridian Enrollment Partners firm pack is fictional sample data.

## Name Origen

I'm not saying the name was inspired by https://blog.codinghorror.com/whats-in-a-project-name/ but I'm not not saying it either.
