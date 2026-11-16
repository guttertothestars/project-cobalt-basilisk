# dify/

Exports of the Dify apps (baseline and one workflow app per stage). Re-export after every prompt or settings change and commit, so versions are tracked.

- `*.ifpkg` is what **Dify Cloud exports** (a zip of `manifest.yaml` + `app.yaml`). Import it with **Studio -> Create -> Import App**.
- `*.yml` is the same `app.yaml` extracted, committed only so diffs are readable. Regenerate it with `unzip -p NAME.ifpkg app.yaml > NAME.yml`. Treat the `.ifpkg` as the source of truth.

Before committing an export, check it has no secrets (`grep -i -E "app-[A-Za-z0-9]{10,}|api[_-]?key|AIza"`). App `app-` keys live in `.env`, never here.

## Importing into your own workspace

1. Dify Cloud -> Integrations -> Model Provider: add a key for any provider you have, free or paid. The exports reference `langgenius/gemini`, model `gemini-3.5-flash`; after import, open each app's LLM node and pick your model if it differs. Nothing else depends on the provider.
2. Studio -> Create -> Import App -> choose each `.ifpkg`.
3. Publish each app, then API Access -> create a key, and put it in your `.env`.

Setup notes for the first build are in `SETUP-item4.md`.

## Versions

| File | Prompt | Model | Max output tokens |
|---|---|---|---|
| `basilisk-baseline_v1` | `src/cobalt_basilisk/prompts/baseline_v1.md` | gemini-3.5-flash | 65501 |
| `basilisk-stage2_v1` | `src/cobalt_basilisk/prompts/stage2_extract_v1.md` | gemini-3.5-flash | 16000 |
| `basilisk-stage2-groq` | `stage2_extract_v1.md` | groq openai/gpt-oss-120b | 32766 |
| `basilisk-stage3-hybrid` | `stage3_sections_v1.md` (Sections), `stage3_map_v1.md` (Map) | Sections: gemini-3.5-flash; Map: groq openai/gpt-oss-120b | Map: 4096 |
| `basilisk-stage6` | `stage6_check_v1.md` (inside the Iteration, USER message) | groq openai/gpt-oss-120b, reasoning effort low, retry 10 x 5 s | model default |

**Stage 3 knowledge base:** the export stores the knowledge base link as an encrypted ID that will not resolve in another workspace. After import, open the Knowledge Retrieval node (inside the Iteration) and select your own copy of the firm pack (load it with `scripts/load_firm_pack.py`). Map step on Groq needs the `langgenius/groq` plugin and key; the Groq free tier cannot take long inputs, which is why Sections stays on Gemini.

Temperature and thinking level are not captured in the export (3.x does not allow setting temperature; thinking level was left at its default).
