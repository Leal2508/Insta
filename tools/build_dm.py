#!/usr/bin/env python3
"""Gera dm.json (lido pelo Worker da Cloudflare) a partir dos posts que têm o campo "dm".

Campo opcional no post.json (só em posts de oferta):
  "dm": {"link": "https://...", "name": "Nome do material", "keywords": ["guia", "quero"], "message": "texto com {link}"}
Uso: python tools/build_dm.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
out = {}
for f in sorted((ROOT / "posts").glob("*/post.json")):
    p = json.loads(f.read_text(encoding="utf-8"))
    dm = p.get("dm")
    if not dm:
        continue
    if not dm.get("link", "").startswith("https://"):
        raise SystemExit(f"{p['id']}: dm.link precisa começar com https://")
    out[p["id"]] = {
        "link": dm["link"],
        "name": dm.get("name", ""),
        "keywords": dm.get("keywords", []),
        "message": dm.get("message", ""),
        "caption_head": " ".join(p["caption"].split())[:50],
    }
(ROOT / "dm.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(f"dm.json gerado com {len(out)} post(s).")
