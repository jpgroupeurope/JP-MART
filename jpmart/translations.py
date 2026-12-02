#!/usr/bin/env python3
"""Translation gap finder, proposal scaffolder, validator and Shopify payload builder.

  translations.py gaps                      list missing/outdated required-locale fields
  translations.py scaffold                  write proposals/translations/<handle>.<loc>.json (never touches existing translations)
  translations.py validate                  check filled proposals (HTML structure, numbers, links, SEO lengths)
  translations.py payloads                  build translationsRegister inputs (data/payloads/) for approved proposals - does NOT call Shopify

Proposal field: {source, digest, existing, status: missing|outdated, proposed, approved:false}
Nothing is sent to Shopify by these scripts; applying requires explicit approval (see CLAUDE.md).
"""
import json, re, sys
from pathlib import Path
from lib.common import ROOT, CFG, load_snapshot, strip_html

PROP = ROOT / "proposals" / "translations"
PAY = ROOT / "data" / "payloads"
SRC = {"title": "title", "body_html": "body_html", "meta_title": "seo_title", "meta_description": "seo_description"}

def gaps(snap):
    out = []
    for p in snap:
        for loc in CFG["required_translation_locales"]:
            t = p["translations"].get(loc, {})
            for k in CFG["translatable_keys"]:
                src = p["body_html"] if k == "body_html" else p.get(SRC[k])
                if not strip_html(src): continue  # nothing to translate (e.g. empty SEO field)
                if k not in t: out.append((p, loc, k, "missing"))
                elif t[k]["outdated"]: out.append((p, loc, k, "outdated"))
    return out

def scaffold(snap):
    n = 0
    files = {}
    for p, loc, k, st in gaps(snap):
        f = PROP / f"{p['handle']}.{loc}.json"
        d = files.get(f) or (json.loads(f.read_text()) if f.exists() else
            {"resourceId": p["id"], "handle": p["handle"], "locale": loc, "fields": {}})
        if k not in d["fields"]:
            src = p["body_html"] if k == "body_html" else p.get(SRC[k]) or p["title"] if k == "title" else (p["body_html"] if k == "body_html" else p.get(SRC[k]))
            d["fields"][k] = {"source": src, "digest": p["source_digests"].get(k) or p["source_digests"].get({"meta_title": "meta_title"}.get(k, k)),
                              "existing": (p["translations"].get(loc, {}).get(k) or {}).get("value"), "status": st,
                              "proposed": None, "approved": False}
            n += 1
        files[f] = d
    PROP.mkdir(parents=True, exist_ok=True)
    for f, d in files.items(): f.write_text(json.dumps(d, ensure_ascii=False, indent=1))
    print(f"scaffolded {n} fields in {len(files)} files -> {PROP}")

def fill():
    import importlib.util
    sp = importlib.util.spec_from_file_location("auth", ROOT / "proposals" / "authored_de_en.py"); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
    n = 0
    for h, locs in m.A.items():
        for loc, keys in locs.items():
            f = PROP / f"{h}.{loc}.json"
            if not f.exists(): print("no scaffold file (no longer a gap):", h, loc); continue
            d = json.loads(f.read_text())
            for k, txt in keys.items():
                if k in d["fields"]: d["fields"][k]["proposed"] = txt; n += 1
                else: print("no scaffold slot (already translated?):", h, loc, k)
            f.write_text(json.dumps(d, ensure_ascii=False, indent=1))
    print("filled", n)

def tags(h): return re.findall(r"<(/?\w+)", h or "")
def nums(h): return sorted(re.findall(r"\d+(?:[.,]\d+)?", strip_html(h)))

def validate():
    L = CFG["limits"]; bad = todo = ok = 0
    for f in sorted(PROP.glob("*.json")):
        d = json.loads(f.read_text())
        for k, v in d["fields"].items():
            if not v["proposed"]: todo += 1; continue
            errs = []
            if k == "body_html":
                if tags(v["source"]) != tags(v["proposed"]): errs.append("HTML tag structure differs from source")
                if sorted(re.findall(r'href="([^"]+)"', v["source"])) != sorted(re.sub(r"^/(de|en)/", "/", x) for x in re.findall(r'href="([^"]+)"', v["proposed"])): errs.append("links differ")
                if nums(v["source"]) != nums(v["proposed"]): errs.append(f"numbers differ: {set(nums(v['source']))^set(nums(v['proposed']))}")
            if k == "meta_title" and len(v["proposed"]) > L["seo_title_max"]: errs.append(f"meta_title {len(v['proposed'])}>{L['seo_title_max']}")
            if k == "meta_description" and len(v["proposed"]) > L["meta_desc_max"]: errs.append(f"meta_description {len(v['proposed'])}>{L['meta_desc_max']}")
            if errs: bad += 1; print(f"{f.name}:{k}: " + "; ".join(errs))
            else: ok += 1
    print(f"valid={ok} invalid={bad} unfilled={todo}")

def payloads():
    PAY.mkdir(parents=True, exist_ok=True); n = 0
    for f in sorted(PROP.glob("*.json")):
        d = json.loads(f.read_text())
        tr = [{"locale": d["locale"], "key": k, "value": v["proposed"], "translatableContentDigest": v["digest"]}
              for k, v in d["fields"].items() if v["proposed"] and v["approved"]]
        if tr:
            (PAY / f"{f.stem}.translationsRegister.json").write_text(json.dumps({"resourceId": d["resourceId"], "translations": tr}, ensure_ascii=False, indent=1)); n += len(tr)
    print(f"payload fields (approved only): {n} -> {PAY}")

if __name__ == "__main__":
    c = sys.argv[1] if len(sys.argv) > 1 else ""
    snap = load_snapshot()
    if c == "gaps":
        for p, loc, k, st in gaps(snap): print(f"{st:9} {loc} {k:17} {p['handle']}")
    elif c == "scaffold": scaffold(snap)
    elif c == "fill": fill()
    elif c == "fill": fill()
    elif c == "validate": validate()
    elif c == "payloads": payloads()
    else: sys.exit(__doc__)
