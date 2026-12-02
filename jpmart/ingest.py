#!/usr/bin/env python3
"""Merge raw Shopify MCP/Admin GraphQL JSON outputs into data/snapshot/products.json.

Usage: ingest.py FILE [FILE ...]   (products pages and translatableResources pages, any order)
Read-only: never talks to Shopify; only normalises files already fetched.
"""
import json, sys
from lib.common import SNAP

def main(files):
    prods, trans = {}, {}
    for f in files:
        d = json.load(open(f))["data"]
        if "products" in d:
            for p in d["products"]["nodes"]:
                prods[p["id"]] = p
        if "translatableResources" in d:
            for r in d["translatableResources"]["nodes"]:
                trans[r["resourceId"]] = r
    out = []
    for pid, p in prods.items():
        t = trans.get(pid, {})
        src = {c["key"]: c for c in t.get("translatableContent", [])}
        tr = {}
        for loc in ("de", "en", "fr", "nl", "it", "es"):
            if loc in t:
                tr[loc] = {x["key"]: {"value": x.get("value"), "outdated": x.get("outdated")} for x in t[loc]}
        media = [m.get("alt") for m in (p.get("media") or {}).get("nodes", [])] if p.get("media") else None
        if media is None and p.get("featuredMedia"):
            media = [p["featuredMedia"].get("alt")]
        out.append({
            "id": pid, "handle": p["handle"], "status": p["status"], "vendor": p["vendor"],
            "product_type": p["productType"], "tags": p["tags"], "title": p["title"],
            "seo_title": (p.get("seo") or {}).get("title"), "seo_description": (p.get("seo") or {}).get("description"),
            "body_html": (src.get("body_html") or {}).get("value") or p.get("descriptionHtml"),
            "description_text": p.get("description"),
            "media_count": p["mediaCount"]["count"], "media_alts": media,
            "alts_complete": bool(p.get("media")),
            "variants": [{"id": v["id"], "sku": v.get("sku"), "barcode": v.get("barcode") or next((b["value"] for b in (v.get("barcodes") or {}).get("nodes", [])), None),
                          "price": v.get("price"), "inventory": v.get("inventoryQuantity")}
                         for v in p["variants"]["nodes"]],
            "source_digests": {k: c["digest"] for k, c in src.items()},
            "translations": tr, "translations_fetched": pid in trans,
        })
    SNAP.parent.mkdir(parents=True, exist_ok=True)
    json.dump(sorted(out, key=lambda x: x["handle"]), open(SNAP, "w"), ensure_ascii=False, indent=1)
    print(f"snapshot: {len(out)} products, {sum(1 for o in out if o['translations_fetched'])} with translation data -> {SNAP}")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    main(sys.argv[1:])
