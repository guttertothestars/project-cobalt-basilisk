# Item 4: build the baseline and Stage 2 apps in Dify Cloud

1. Sign up at cloud.dify.ai (your own workspace). Settings -> Model Provider: add Gemini (free key) and GitHub Models (token). Keys live only in Dify.
2. Create a **Workflow** app `basilisk-baseline`:
   - Start node: input `rfp_text`, type Paragraph, **max length raised to the cap** (RFPs run 25k-80k chars; check the current limit and note it in HANDOFF).
   - LLM node: prompt = `src/cobalt_basilisk/prompts/baseline_v1.md`, with `{{rfp_text}}` as the Start variable.
   - End node: output `text` = LLM text. Publish.
3. Create a Workflow app `basilisk-stage2`: same Start node; LLM node with `stage2_extract_v1.md` (JSON output); End node output `requirements`. Publish.
4. App -> API Access: copy each `app-` key into `.env` (`DIFY_BASELINE_KEY`, `DIFY_STAGE2_KEY`). Set `DIFY_BASE_URL=https://api.dify.ai/v1`.
5. `uv run --with requests --with pdfplumber python scripts/smoke_test.py eval/rfps/03-enmu-roswell-rfp-02-21.pdf stage2`
6. Export both apps (Export DSL, **without secrets**) to `dify/baseline_v1.yml` and `dify/stage2_v1.yml`; commit.
7. Republish after every prompt edit: the API serves only the published version.
