# Project Cobalt Basilisk

A model-neutral RFP response assistant for consulting firms. It reads an RFP, builds a compliance matrix, pulls reusable content from your firm's library, drafts the custom sections, and checks the draft for gaps. A human approves every stage. Pricing, signatures, and submission are never automated.

ISTM 6227 (GenAI with Business Applications), Fall 2026, Group 6.

> **Status:** skeleton only. See [HANDOFF.md](HANDOFF.md) for the decision record, status, and next steps.

## Layout

```
src/cobalt_basilisk/   core package (pipeline, model adapter, CLI, GUI)
  prompts/             versioned prompt files (baseline -> final)
firm-packs/meridian/   example firm pack: FICTIONAL firm, synthetic content
skill/SKILL.md         Agent Skills front-end (Claude, Codex, Gemini CLI, Copilot, ...)
eval/                  test RFPs (public only), answer keys, results
docs/                  report drafts, diagrams
models.example.yaml    model profiles -> copy to models.yaml
.env.example           API key variable names -> copy to .env
```

## Make it your own

Copy `firm-packs/meridian/` to `firm-packs/<your-firm>/`, replace the files with your content, and index it (`basilisk index`, coming in v0). No code changes needed.

## First-time push (Walker)

Create an **empty private** repo named `project-cobalt-basilisk` on your personal GitHub (no README, no license, no .gitignore), then from this folder:

```bash
git init -b main
git add .
git commit -m "Skeleton: handoff doc, layout, license"
git remote add origin https://github.com/<your-username>/project-cobalt-basilisk.git
git push -u origin main
```

## License

MIT. See [LICENSE](LICENSE). The Meridian Enrollment Partners firm pack is fictional sample data.
