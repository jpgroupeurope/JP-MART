#!/usr/bin/env python3
"""Read-only listing audit over data/snapshot/products.json.

Checks: missing/outdated translations, missing/invalid identifiers, zero-price variants,
Google Shopping readiness, product SEO gaps, duplicates.
Findings have stable keys; --since-last hides findings already reported unchanged
(state in data/state/last_audit.json), so weekly runs only report new/changed issues.

Usage: audit.py [--since-last] [--save-state] [--json] [--days N --created-file F]
"""
import argparse, json, re, sys
from collections import defaultdict
from lib.common import CFG, ROOT, load_snapshot, strip_html, words, gtin_valid, norm

STATE = ROOT / "data" / "state" / "last_audit.json"
SEV = {"high": 0, "medium": 1, "low": 2}

def audit(products):
    L = CFG["limits"]; F = []
    def add(p, code, sev, msg, fix=""):
        F.append({"key": f"{p['handle']}|{code}", "handle": p["handle"], "id": p["id"], "code": code,
                  "severity": sev, "message": msg, "fix": fix})
    gt = defaultdict(list); sk = defaultdict(list); ti = defaultdict(list)
    for p in products:
        if p["status"] != "ACTIVE" and p["status"] != "DRAFT":
            continue
        # translations
        for loc in CFG["required_translation_locales"]:
            t = p["translations"].get(loc, {})
            for k in CFG["translatable_keys"]:
                if k == "body_html" and not strip_html(p.get("body_html")):
                    continue
                if k not in t:
                    add(p, f"translation_missing:{loc}:{k}", "high" if k in ("title", "body_html") else "medium",
                        f"{loc} {k} missing", "translations.py propose")
                elif t[k]["outdated"]:
                    add(p, f"translation_outdated:{loc}:{k}", "medium", f"{loc} {k} outdated vs Polish source", "translations.py propose")
        # SEO
        st, sd = p.get("seo_title") or "", p.get("seo_description") or ""
        if not st: add(p, "seo_title_missing", "high", "SEO title missing")
        elif len(st) > L["seo_title_max"]: add(p, "seo_title_long", "low", f"SEO title {len(st)} chars (>{L['seo_title_max']})")
        elif len(st) < L["seo_title_min"]: add(p, "seo_title_short", "low", f"SEO title {len(st)} chars")
        if not sd: add(p, "meta_desc_missing", "high", "Meta description missing")
        elif not (L["meta_desc_min"] <= len(sd) <= L["meta_desc_max"]): add(p, "meta_desc_length", "low", f"Meta description {len(sd)} chars")
        if len(p["title"]) > L["title_max"]: add(p, "title_long", "low", f"Title {len(p['title'])} chars (>{L['title_max']})")
        if words(p.get("body_html")) < L["min_description_words"]:
            add(p, "thin_description", "medium", f"Description {words(p.get('body_html'))} words")
        # images / alt
        if p["media_count"] == 0: add(p, "no_images", "high", "No product images", "required for Google Shopping")
        alts = p.get("media_alts") or []
        weak = [a for a in alts if not a or any(re.search(x, a, re.I) for x in CFG["weak_alt_patterns"])]
        if p["media_count"] and not alts: add(p, "alt_unknown", "low", "Alt text not fetched")
        elif weak: add(p, "alt_weak", "low", f"{len(weak)} image(s) with empty/generic alt text", "descriptive alt, e.g. '<brand> <product> <size> – <what the image shows>'")
        if not p["vendor"]: add(p, "brand_missing", "high", "Vendor/brand missing (Google Shopping brand)")
        # variants
        for v in p["variants"]:
            try: price = float(v["price"] or 0)
            except ValueError: price = 0
            if price <= 0: add(p, f"zero_price:{v['id'][-8:]}", "high", f"Variant {v['id'][-8:]} price is {v['price']}")
            bc = v.get("barcode")
            if not bc: add(p, f"gtin_missing:{v['id'][-8:]}", "medium", "Barcode/GTIN missing (Google Shopping identifier)", "obtain from manufacturer packaging; never invent")
            elif not gtin_valid(bc): add(p, f"gtin_invalid:{v['id'][-8:]}", "high", f"Barcode {bc} fails GS1 checksum")
            else: gt[re.sub(r'\D', '', bc)].append(p["handle"])
            if not v.get("sku"): add(p, f"sku_missing:{v['id'][-8:]}", "low", "SKU missing")
            else: sk[v["sku"].strip().lower()].append(p["handle"])
        ti[norm(p["title"])].append(p["handle"])
    for d, tag in ((gt, "gtin"), (sk, "sku"), (ti, "title")):
        for val, hs in d.items():
            if len(set(hs)) > 1:
                for h in set(hs):
                    p = next(x for x in products if x["handle"] == h)
                    add(p, f"duplicate_{tag}", "high", f"Duplicate {tag} '{val}' shared with {', '.join(sorted(set(hs) - {h}))}")
    return F

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--since-last", action="store_true"); ap.add_argument("--save-state", action="store_true")
    ap.add_argument("--json", action="store_true"); ap.add_argument("--handles", help="comma list: limit to these handles")
    a = ap.parse_args()
    prods = load_snapshot()
    if a.handles: prods = [p for p in prods if p["handle"] in a.handles.split(",")]
    F = audit(prods)
    prev = json.loads(STATE.read_text()) if STATE.exists() else {}
    cur = {f["key"]: f["message"] for f in F}
    new = [f for f in F if prev.get(f["key"]) != f["message"]] if a.since_last else F
    resolved = [k for k in prev if k not in cur] if a.since_last else []
    if a.save_state:
        STATE.parent.mkdir(parents=True, exist_ok=True); STATE.write_text(json.dumps(cur, ensure_ascii=False, indent=1))
    if a.json:
        print(json.dumps({"products": len(prods), "total_findings": len(F), "reported": new, "resolved": resolved}, ensure_ascii=False, indent=1)); return
    print(f"Products audited: {len(prods)} | findings: {len(F)} | reported: {len(new)}" + (f" (suppressed {len(F)-len(new)} unchanged)" if a.since_last else ""))
    by = defaultdict(list)
    for f in new: by[f["code"].split(":")[0]].append(f)
    for code, fs in sorted(by.items(), key=lambda kv: (SEV[kv[1][0]["severity"]], kv[0])):
        print(f"\n[{fs[0]['severity'].upper()}] {code} — {len(fs)}")
        for f in fs[:8]: print(f"  - {f['handle']}: {f['message']}")
        if len(fs) > 8: print(f"  … +{len(fs)-8} more")
    if resolved: print(f"\nResolved since last run: {len(resolved)}")

if __name__ == "__main__":
    main()
