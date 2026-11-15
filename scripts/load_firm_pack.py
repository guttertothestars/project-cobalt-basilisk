"""Load a firm pack into a Dify knowledge base (creates it if DIFY_KB_ID is unset).

Usage: python scripts/load_firm_pack.py [firm-packs/meridian] [--dry-run]
Needs DIFY_BASE_URL and DIFY_KB_API_KEY (and optionally DIFY_KB_ID) in .env.
Optional: DIFY_EMBEDDING_MODEL + DIFY_EMBEDDING_PROVIDER to pin the embedding model
(otherwise the workspace default is used).
Idempotent: documents are matched by their path in the pack and updated in place.
Skips README.md and PROVENANCE.md.
"""
import os
import sys
import time
from pathlib import Path

import requests

SKIP = {"README.md", "PROVENANCE.md", ".gitkeep"}
EXTS = {".md", ".yaml", ".yml"}


def load_env(path=".env"):
    p = Path(path)
    if p.exists():
        for line in p.read_text().splitlines():
            line = line.split("#", 1)[0].strip()
            if "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


def pack_files(root: Path):
    for f in sorted(root.rglob("*")):
        if f.is_file() and f.name not in SKIP and f.suffix in EXTS:
            yield f.relative_to(root).as_posix(), f


def main():
    load_env()
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    dry = "--dry-run" in sys.argv
    root = Path(args[0] if args else "firm-packs/meridian")
    files = list(pack_files(root))
    if dry:
        for name, f in files:
            print(f"{name}  ({f.stat().st_size} bytes)")
        print(f"{len(files)} documents (dry run)")
        return

    base = os.environ["DIFY_BASE_URL"].rstrip("/")
    h = {"Authorization": f"Bearer {os.environ['DIFY_KB_API_KEY']}"}
    kb = os.environ.get("DIFY_KB_ID", "").strip()

    def call(method, path, **kw):
        r = requests.request(method, f"{base}{path}", headers=h, timeout=120, **kw)
        if not r.ok:
            sys.exit(f"{method} {path} -> {r.status_code}: {r.text[:500]}")
        return r.json()

    if not kb:
        spec = {"name": root.name + "-firm-pack", "permission": "only_me",
                "indexing_technique": "high_quality"}
        if os.environ.get("DIFY_EMBEDDING_MODEL"):
            spec["embedding_model"] = os.environ["DIFY_EMBEDDING_MODEL"]
            spec["embedding_model_provider"] = os.environ["DIFY_EMBEDDING_PROVIDER"]
        kb = call("POST", "/datasets", json=spec)["id"]
        print(f"Created knowledge base {kb}. Put DIFY_KB_ID={kb} in .env")

    existing, page = {}, 1
    while True:
        d = call("GET", f"/datasets/{kb}/documents", params={"page": page, "limit": 100})
        existing.update({x["name"]: x["id"] for x in d["data"]})
        if not d.get("has_more"):
            break
        page += 1

    # One chunk per file: pack files are small (<1,000 tokens), and splitting them lets one
    # document use several of the top-K retrieval slots. The separator never occurs in the files.
    body = {"indexing_technique": "high_quality",
            "process_rule": {"mode": "custom", "rules": {
                "pre_processing_rules": [{"id": "remove_extra_spaces", "enabled": False},
                                         {"id": "remove_urls_emails", "enabled": False}],
                "segmentation": {"separator": "<<<NO-SPLIT>>>", "max_tokens": 1500}}}}
    for name, f in files:
        # Prepend the pack path (lands in the first chunk of each document; workflows cite via Dify chunk metadata).
        text = f"Source file: {name}\n\n" + f.read_text()
        if name in existing:
            call("POST", f"/datasets/{kb}/documents/{existing[name]}/update-by-text",
                 json={"name": name, "text": text, **body})
            print("updated ", name)
        else:
            call("POST", f"/datasets/{kb}/document/create-by-text",
                 json={"name": name, "text": text, **body})
            print("created ", name)
        time.sleep(2)  # be gentle with free-tier embedding quotas
    print(f"Done: {len(files)} documents in {kb}")


if __name__ == "__main__":
    main()
