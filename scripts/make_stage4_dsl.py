"""Generate the Dify import file for basilisk-stage4 from the prompt file (one source of truth for the prompt).

    python scripts/make_stage4_dsl.py            # writes dify/basilisk-stage4.yml and .ifpkg

Graph: Start(section, sources, requirements, notes) -> LLM "Draft" (Groq gpt-oss-120b) -> Code "Clean" -> End(text).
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
OUT = ROOT / "dify/basilisk-stage4"

START, LLM, CLEAN, END = "1795000000001", "1795000000002", "1795000000003", "1795000000004"
INPUTS = [("section", "Section (map row JSON)"), ("sources", "Firm source files"),
          ("requirements", "Requirements (JSON)"), ("notes", "Reviewer notes")]

CLEAN_CODE = '''def main(text: str) -> dict:
    import re
    t = text.split("</think>")[-1].strip()
    t = re.sub(r"^```(?:markdown|md)?\\s*|\\s*```$", "", t)
    return {"text": t}
'''


def node(id_, x, data, height=52):
    return {"data": {"selected": False, **data}, "height": height, "id": id_,
            "position": {"x": x, "y": 282}, "positionAbsolute": {"x": x, "y": 282}, "selected": False,
            "sourcePosition": "right", "targetPosition": "left", "type": "custom", "width": 242, "zIndex": 0}


def edge(src, src_type, tgt, tgt_type):
    return {"data": {"isInIteration": False, "isInLoop": False, "sourceType": src_type, "targetType": tgt_type},
            "id": f"{src}-source-{tgt}-target", "source": src, "sourceHandle": "source", "target": tgt,
            "targetHandle": "target", "type": "custom", "zIndex": 0}


def build() -> dict:
    prompt = PROMPT.read_text()
    for var, _ in INPUTS:
        prompt = prompt.replace("{{" + var + "}}", "{{#" + START + "." + var + "#}}")
    start = node(START, 80, {"title": "User Input", "type": "start", "variables": [
        {"default": "", "hint": "", "label": label, "options": [], "placeholder": "", "required": var != "notes",
         "type": "paragraph", "variable": var, "max_length": 20000} for var, label in INPUTS]}, height=196)
    llm = node(LLM, 382, {
        "context": {"enabled": False, "variable_selector": []},
        "model": {"completion_params": {"reasoning_effort": "low", "temperature": 0.2, "max_tokens": 2000},
                  "mode": "chat", "name": "openai/gpt-oss-120b", "provider": "langgenius/groq/groq"},
        "prompt_template": [{"id": "stage4-system", "role": "system", "text": ""},
                            {"id": "stage4-user", "role": "user", "text": prompt}],
        "retry_config": {"max_retries": 10, "retry_enabled": True, "retry_interval": 5000},
        "title": "LLM - Draft", "type": "llm", "vision": {"enabled": False}}, height=98)
    clean = node(CLEAN, 684, {
        "code": CLEAN_CODE, "code_language": "python3",
        "outputs": {"text": {"children": None, "type": "string"}},
        "title": "Code - Clean", "type": "code",
        "variables": [{"value_selector": [LLM, "text"], "value_type": "string", "variable": "text"}]})
    end = node(END, 986, {"outputs": [{"value_selector": [CLEAN, "text"], "value_type": "string", "variable": "text"}],
                          "title": "Output", "type": "end"}, height=88)
    return {
        "app": {"description": "Stage 4: draft one proposal section from cited firm-pack files (docs/stage4-design.md)",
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
            "graph": {"edges": [edge(START, "start", LLM, "llm"), edge(LLM, "llm", CLEAN, "code"),
                                edge(CLEAN, "code", END, "end")],
                      "nodes": [start, llm, clean, end],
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
