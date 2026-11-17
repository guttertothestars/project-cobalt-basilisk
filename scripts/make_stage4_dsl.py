"""Generate the Dify import file for basilisk-stage4 from the prompt file (one source of truth for the prompt).

    python scripts/make_stage4_dsl.py            # writes dify/basilisk-stage4.yml and .ifpkg

Graph (v2, with claim check):
  Start(section, sources, requirements, notes, draft_text?) -> IF/ELSE draft_text empty?
    yes -> LLM "Draft" -> Code "Clean" -+
    no  ---------------------------------+-> Variable Aggregator -> LLM "Claim Check" -> Code "Parse" -> End(text, unsupported)
  draft_text filled = check-only mode (used to test the claim check on saved drafts).
Template: the structure of Dify Cloud's own export of basilisk-stage6 (DSL version 0.7.0). See docs/stage4-design.md.
After the first import and publish in Dify, re-export from Dify and commit that export over these files.
"""
from __future__ import annotations

import hashlib
import io
import zipfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
PROMPT = ROOT / "src/cobalt_basilisk/prompts/stage4_draft_v1.md"
CHECK_PROMPT = ROOT / "src/cobalt_basilisk/prompts/stage4_claimcheck_v1.md"
OUT = ROOT / "dify/basilisk-stage4"

START, LLM, CLEAN, END = "1795000000001", "1795000000002", "1795000000003", "1795000000004"
IFELSE, AGG, CHECK, PARSE = "1795000000005", "1795000000006", "1795000000007", "1795000000008"
INPUTS = [("section", "Section (map row JSON)"), ("sources", "Firm source files"),
          ("requirements", "Requirements (JSON)"), ("notes", "Reviewer notes"),
          ("draft_text", "Text to check only (skips drafting)")]
OPTIONAL = {"notes", "draft_text"}

PARSE_CODE = '''def main(raw: str) -> dict:
    import json, re
    t = raw.split("</think>")[-1].strip()
    t = re.sub(r"^```(?:json)?\\s*|\\s*```$", "", t)
    try:
        items = json.loads(t).get("unsupported", [])
        items = [i for i in items if isinstance(i, dict) and str(i.get("claim", "")).strip()]
    except Exception:
        items = [{"claim": "(claim check output unreadable)", "why": "re-run the section"}]
    return {"unsupported": json.dumps(items)}
'''

CLEAN_CODE = '''def main(text: str) -> dict:
    import re
    t = text.split("</think>")[-1].strip()
    t = re.sub(r"^```(?:markdown|md)?\\s*|\\s*```$", "", t)
    return {"text": t}
'''


def node(id_, x, data, height=52, y=282):
    return {"data": {"selected": False, **data}, "height": height, "id": id_,
            "position": {"x": x, "y": y}, "positionAbsolute": {"x": x, "y": y}, "selected": False,
            "sourcePosition": "right", "targetPosition": "left", "type": "custom", "width": 242, "zIndex": 0}


def edge(src, src_type, tgt, tgt_type, handle="source"):
    return {"data": {"isInIteration": False, "isInLoop": False, "sourceType": src_type, "targetType": tgt_type},
            "id": f"{src}-{handle}-{tgt}-target", "source": src, "sourceHandle": handle, "target": tgt,
            "targetHandle": "target", "type": "custom", "zIndex": 0}


def llm_node(id_, x, title, prompt, params, y=282):
    return node(id_, x, {
        "context": {"enabled": False, "variable_selector": []},
        "model": {"completion_params": params, "mode": "chat", "name": "openai/gpt-oss-120b",
                  "provider": "langgenius/groq/groq"},
        "prompt_template": [{"id": f"{id_}-system", "role": "system", "text": ""},
                            {"id": f"{id_}-user", "role": "user", "text": prompt}],
        "retry_config": {"max_retries": 10, "retry_enabled": True, "retry_interval": 5000},
        "title": title, "type": "llm", "vision": {"enabled": False}}, height=98, y=y)


def build() -> dict:
    prompt = PROMPT.read_text()
    for var, _ in INPUTS:
        prompt = prompt.replace("{{" + var + "}}", "{{#" + START + "." + var + "#}}")
    check = CHECK_PROMPT.read_text().replace("{{text}}", "{{#" + AGG + ".output#}}") \
        .replace("{{sources}}", "{{#" + START + ".sources#}}")
    start = node(START, 80, {"title": "User Input", "type": "start", "variables": [
        {"default": "", "hint": "", "label": label, "options": [], "placeholder": "", "required": var not in OPTIONAL,
         "type": "paragraph", "variable": var, "max_length": 20000} for var, label in INPUTS]}, height=222)
    ifelse = node(IFELSE, 382, {"title": "IF/ELSE - draft or check only", "type": "if-else", "cases": [
        {"case_id": "true", "id": "true", "logical_operator": "and", "conditions": [
            {"id": "draft-text-empty", "varType": "string", "variable_selector": [START, "draft_text"],
             "comparison_operator": "empty", "value": ""}]}]}, height=126)
    llm = llm_node(LLM, 684, "LLM - Draft", prompt, {"reasoning_effort": "low", "temperature": 0.2, "max_tokens": 2000},
                   y=200)
    clean = node(CLEAN, 986, {
        "code": CLEAN_CODE, "code_language": "python3",
        "outputs": {"text": {"children": None, "type": "string"}},
        "title": "Code - Clean", "type": "code",
        "variables": [{"value_selector": [LLM, "text"], "value_type": "string", "variable": "text"}]}, y=200)
    agg = node(AGG, 1288, {"title": "Variable Aggregator", "type": "variable-aggregator", "output_type": "string",
                           "variables": [[CLEAN, "text"], [START, "draft_text"]]}, height=130)
    checker = llm_node(CHECK, 1590, "LLM - Claim Check", check,
                       {"reasoning_effort": "medium", "temperature": 0, "max_tokens": 3000})
    parse = node(PARSE, 1892, {
        "code": PARSE_CODE, "code_language": "python3",
        "outputs": {"unsupported": {"children": None, "type": "string"}},
        "title": "Code - Parse", "type": "code",
        "variables": [{"value_selector": [CHECK, "text"], "value_type": "string", "variable": "raw"}]})
    end = node(END, 2194, {"outputs": [
        {"value_selector": [AGG, "output"], "value_type": "string", "variable": "text"},
        {"value_selector": [PARSE, "unsupported"], "value_type": "string", "variable": "unsupported"}],
        "title": "Output", "type": "end"}, height=114)
    edges = [edge(START, "start", IFELSE, "if-else"),
             edge(IFELSE, "if-else", LLM, "llm", handle="true"),
             edge(IFELSE, "if-else", AGG, "variable-aggregator", handle="false"),
             edge(LLM, "llm", CLEAN, "code"), edge(CLEAN, "code", AGG, "variable-aggregator"),
             edge(AGG, "variable-aggregator", CHECK, "llm"), edge(CHECK, "llm", PARSE, "code"),
             edge(PARSE, "code", END, "end")]
    nodes = [start, ifelse, llm, clean, agg, checker, parse, end]
    return {
        "app": {"description": "Stage 4: draft one section from cited firm-pack files, then claim-check it (docs/stage4-design.md)",
                "icon": "🤖", "icon_background": "#FFEAD5", "icon_type": "emoji", "mode": "workflow",
                "name": "basilisk-stage4", "use_icon_as_answer_icon": False},
        "dependencies": [{"current_identifier": None, "type": "marketplace", "value": {
            "marketplace_plugin_unique_identifier":
                "langgenius/groq:0.0.20@ecc58cf59b06533eaf63a9ddb8231de99994a70246b650e1b8917ffd0098bd55",
            "version": None}}],
        "kind": "app", "version": "0.7.0",
        "workflow": {
            "conversation_variables": [], "environment_variables": [],
            "features": {"file_upload": {"enabled": False}, "opening_statement": "",
                         "retriever_resource": {"enabled": False}, "sensitive_word_avoidance": {"enabled": False},
                         "speech_to_text": {"enabled": False}, "suggested_questions": [],
                         "suggested_questions_after_answer": {"enabled": False},
                         "text_to_speech": {"enabled": False, "language": "", "voice": ""}},
            "graph": {"edges": edges, "nodes": nodes,
                      "viewport": {"x": 0, "y": 0, "zoom": 0.8}},
            "rag_pipeline_variables": []}}


def main() -> None:
    text = yaml.safe_dump(build(), sort_keys=False, allow_unicode=True, width=100)
    OUT.with_suffix(".yml").write_text(text)
    data = text.encode()
    manifest = yaml.safe_dump({"apps": [{"path": "app.yaml", "sha256": hashlib.sha256(data).hexdigest(),
                                         "size": len(data)}], "format": "dify.app", "format_version": 2},
                              sort_keys=False)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("manifest.yaml", manifest)
        z.writestr("app.yaml", data)
    OUT.with_suffix(".ifpkg").write_bytes(buf.getvalue())
    print(f"wrote {OUT.with_suffix('.yml').relative_to(ROOT)} and {OUT.with_suffix('.ifpkg').relative_to(ROOT)}")


if __name__ == "__main__":
    main()
