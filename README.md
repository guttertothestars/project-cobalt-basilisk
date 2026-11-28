# Project Cobalt Basilisk

A model-neutral RFP response assistant for consulting firms. It reads an RFP, builds a compliance matrix, pulls reusable content from your firm's library, drafts the custom sections, and checks the draft for gaps. A human approves every stage. Pricing, signatures, and submission are never automated.

ISTM 6227 (GenAI with Business Applications), Fall 2026, Group 6.

> **Status:** v0, all six stages wired (Stage 4 drafting new on 2026-11-17). **Teammates: download the app from Releases and follow [docs/QUICKSTART.md](docs/QUICKSTART.md) (no programming needed).** Developers setting up their own Dify workspace: [dify/README.md](dify/README.md). Build the app yourself: `pip install -e . pyinstaller && pyinstaller --noconfirm basilisk.spec`; pushing a `v*` tag builds Windows, macOS and Linux releases (`.github/workflows/release.yml`). [HANDOFF.md](HANDOFF.md) has the decision record, status, and next steps.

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

Copy `firm-packs/meridian/` to `firm-packs/<your-firm>/`, replace the files with your content, and load it into a Dify knowledge base with `scripts/load_firm_pack.py`, and point the GUI at it with `BASILISK_FIRM_PACK` in `.env`. No code changes needed.

## License

MIT. See [LICENSE](LICENSE). The Meridian Enrollment Partners firm pack is fictional sample data.
