# Stage 3 design: retrieve and assembly map

**Goal.** Given an RFP, produce an assembly map: for every section the RFP requires, which library blocks cover it, what custom work remains, what is missing, and a status. Columns follow the playbook: `Required section | What it requires | Library block | Custom work needed | Status`, plus a `gaps` list.

**Input** (Dify Start node): `rfp_text` (Paragraph), same as Stage 2.
**Output** (End node, variable must be named exactly `assembly_map`): `assembly_map`, an array with one JSON string per required section; plus `shape`.
v1 does not use the Stage 2 matrix; matrix-to-section linking ("Where addressed") comes later.

## Workflow graph

```
Start(rfp_text)
  -> LLM "sections"      prompt: prompts/stage3_sections_v1.md   -> text (JSON)
  -> Code "parse"        text -> sections: Array[String] (one JSON string per section)
  -> Iteration over sections (parallel OFF)
       item = one section (JSON string)
       -> Code "query"          item -> query: String (the section's search_query keywords)
       -> Knowledge Retrieval   query = Code "query".query   (knowledge base: meridian-firm-pack)
       -> Code "format"         result -> context: String with [SOURCE: name] headers
       -> LLM "map"             prompt: prompts/stage3_map_v1.md   -> text (JSON)
     -> Code "clean"         text -> row: String (strip <think> and fences)
     output = Code "clean".row   (Array[String])
  -> End(assembly_map = iteration output)
```

## Node settings

- **LLM nodes:** Gemini 3.5 Flash (same as the other apps), Max Tokens 16000, everything else default.
- **Knowledge Retrieval:** knowledge base `meridian-firm-pack`; retrieval mode: Vector (semantic); **Top K 8**; score threshold off; rerank off.
- **Iteration:** input = `parse.sections`; parallel mode OFF (free-tier quotas); error handling: continue on error is fine, but check the output for empty rows.
- **Code "parse"** (Python 3, input `text: String`, output `sections: Array[String]`):

```python
def main(text: str) -> dict:
    import json, re
    t = text.split("</think>")[-1].strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    data = json.loads(t)
    return {"sections": [json.dumps(s) for s in data["sections"]]}
```

- **Code "query"** (inside the iteration, before retrieval; input `item: String` from the Iteration, output `query: String`):

```python
def main(item: str) -> dict:
    import json
    s = json.loads(item)
    return {"query": s.get("search_query") or (s.get("title", "") + " " + s.get("requires", ""))}
```

- **Code "clean"** (inside the iteration after LLM map; input `text: String` from LLM - Map, output `row: String`):

```python
def main(text: str) -> dict:
    import json, re
    t = text.split("</think>")[-1].strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    try:
        t = json.dumps(json.loads(t))
    except Exception:
        pass  # keep raw text; the consumer will flag it
    return {"row": t}
```

- **Code "format"** (input `result: Array[Object]` from the retrieval node, output `context: String`):

```python
def main(result: list) -> dict:
    parts = []
    for r in result:
        title = r.get("title") or (r.get("metadata") or {}).get("document_name") or "unknown"
        parts.append(f"[SOURCE: {title}]\n{r.get('content', '')}")
    return {"context": "\n\n---\n\n".join(parts)}
```

- In the "map" LLM node, put `{{item}}` and `{{context}}` in as variable chips (item from the Iteration node, context from the Code "format" node).

## Hybrid model split (decided 2026-11-15; free tiers only)

Free Gemini allows only 20 requests/day; free Groq allows 1,000 requests/day but 8,000 tokens/minute. So:
- **Gemini 3.5 Flash:** long single calls: baseline, Stage 2, and the Stage 3 "sections" LLM (reads the whole RFP).
- **Groq `openai/gpt-oss-120b`:** the many small calls: the Stage 3 "map" LLM inside the iteration (about 4 to 5K tokens each). Stage 6 per-requirement checks will go the same way.
- Keep each Groq call well under 8K tokens (Top K 10 chunks plus the prompt is about 4 to 5K). Parallel mode stays OFF.
- On the Groq "map" node: turn **Reasoning Effort** to low if the setting exists (cuts tokens and latency), and enable **Retry on failure** (several retries, longest interval allowed) so a 429 per-minute error does not kill the run. The iteration's error response method stays Terminated.
- gpt-oss output includes a visible `<think>` block; `extract_json` strips it.
- Expect a long run: roughly one map call per 30 to 40 seconds once the per-minute budget binds, so Arizona (about 16 sections) could take 8 to 10 minutes. Watch for Dify workflow time limits.

## Groq-as-mapper first look (7-section paragraph)

Works mechanically (status values right; about 1.1K tokens per section; 23 s total for 7 sections including section extraction on Groq). Quality below Gemini: cited `templates/tabs.md` against the rule, used `NOT ON FILE` for retrieval misses, claimed a false data-analysis gap, and retrieved only one bio for Personnel. Prompt hardened with an allow-list and gap-wording constraints. Plan: once Gemini's daily quota resets, run Roswell with both mappers and compare the assembly maps.

## First test results (7-section Roswell paragraph, v1 as first built)

Structure was right (ESCALATE for cost and forms, PARTIAL with the correct two-of-three references gap, no invented facts), but retrieval was poor: the query was the whole section JSON, Top K was 4, and `templates/*.md` outranked bios and methodology blocks. Result: wrong citations and false gaps (e.g. "staff resumes NOT ON FILE" with six bios present). Fixes: per-section `search_query` keywords from the sections prompt, a `Code "query"` node, Top K 8, a rule that templates are not library blocks, and `NOT FOUND IN EXCERPTS` for retrieval misses (reserve `NOT ON FILE` for gaps an excerpt states). Re-test after rebuilding.

## To verify while building (not confirmed)

- The retrieval node's output objects expose the document name as `title` (the code falls back to `metadata.document_name`). If the SOURCE shows as "unknown", inspect the node's output in a Test Run and fix the key.
- Iteration variable naming in this Dify version (`item`).
- Code-node Python sandbox allows `json` and `re` (it should).

## Expected result on Roswell (RFP 02-21)

Required structure includes: letter of transmittal, profile, personnel, project approach and methodology, references, cost, and the campaign contribution form. A good run should give roughly:
- Profile, Personnel, Approach: READY or PARTIAL, citing `firm.yaml`, `bios/*`, `library/methodology-sem-planning.md`.
- References: PARTIAL with a gap: only two case studies have `reference_available: true` (RFP asks for three).
- Cost: ESCALATE (rate card is quote-only; no travel policy on file).
- Letter of transmittal and forms: ESCALATE for signature/certification parts.

## Risks

- Cost: N sections means N retrievals plus N LLM calls. A 15-section RFP is 17 LLM calls. Watch Gemini free-tier limits.
- A weak "parse" step (malformed JSON from the first LLM) fails the whole run; the v2 prompt can add structured output.
- Retrieval may return stale or irrelevant chunks; the map prompt tells the model to flag stale blocks and cite only what it sees.
