#!/usr/bin/env python3
"""Duplicate detection for a candidate product against the store snapshot.

Match order: GTIN (exact) > SKU (exact) > Shopify product/variant ID > fuzzy title+vendor+size.
Verdicts: DUPLICATE (identifier match) | LIKELY | POSSIBLE | NEW. Anything not DUPLICATE/NEW needs human review.

Usage: dedupe.py candidate.json     (keys: title, vendor, sku, gtin, product_id, variant_id)
"""
import json, re, sys
from lib.common import load_snapshot, norm, gtin_valid

SIZE = re.compile(r"(\d+[.,]?\d*)\s?(kg|g|ml|l|szt|pcs|torebek|sachets?)\b", re.I)

def toks(s): return {t for t in norm(s).split() if len(t) > 1}
def sizes(s): return {(m[0].replace(",", "."), m[1].lower().rstrip("s")) for m in SIZE.findall(s or "")}

def match(c, snap):
    res, gtin = [], re.sub(r"\D", "", c.get("gtin") or "")
    warn = []
    if not gtin: warn.append("missing GTIN/manufacturer barcode")
    elif not gtin_valid(gtin): warn.append(f"GTIN {gtin} fails GS1 checksum")
    if not c.get("vendor"): warn.append("missing brand/manufacturer")
    if not c.get("sku"): warn.append("missing SKU (will be proposed, needs approval)")
    ct, cs = toks(c.get("title", "")), sizes(c.get("title", "") + " " + (c.get("size") or ""))
    for p in snap:
        why, score = [], 0.0
        if c.get("product_id") and c["product_id"] in (p["id"], p["id"].split("/")[-1]): why.append("product ID"); score = 1
        for v in p["variants"]:
            if gtin and re.sub(r"\D", "", v.get("barcode") or "") == gtin: why.append(f"GTIN {gtin}"); score = 1
            if c.get("sku") and (v.get("sku") or "").lower() == c["sku"].lower(): why.append(f"SKU {c['sku']}"); score = 1
            if c.get("variant_id") and c["variant_id"] in (v["id"], v["id"].split("/")[-1]): why.append("variant ID"); score = 1
        if score < 1 and ct:
            pt = toks(p["title"] + " " + p["handle"].replace("-", " "))
            j = len(ct & pt) / len(ct | pt)
            brand = norm(c.get("vendor")) == norm(p["vendor"]) if c.get("vendor") else False
            sz = sizes(p["title"] + " " + p["handle"]); size_ok = (not cs or not sz or cs & sz)
            score = j + (0.15 if brand else 0)
            if cs and sz and not (cs & sz): score -= 0.3; why.append("different size")
            if score >= 0.4: why.append(f"title similarity {j:.2f}" + (", same brand" if brand else ""))
        if why and score >= 0.4: res.append({"handle": p["handle"], "id": p["id"], "title": p["title"], "score": round(min(score, 1), 2), "why": why})
    res.sort(key=lambda r: -r["score"])
    top = res[0]["score"] if res else 0
    verdict = "DUPLICATE" if top >= 1 else "LIKELY" if top >= 0.7 else "POSSIBLE" if top >= 0.5 else "NEW"
    return {"verdict": verdict, "matches": res[:5], "warnings": warn}

if __name__ == "__main__":
    if len(sys.argv) != 2: sys.exit(__doc__)
    print(json.dumps(match(json.load(open(sys.argv[1])), load_snapshot()), ensure_ascii=False, indent=1))
