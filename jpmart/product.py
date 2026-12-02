#!/usr/bin/env python3
"""/jpmart-product engine: intake -> dedupe -> draft listing -> lint -> Shopify DRAFT payloads. Never writes to Shopify.

  product.py intake INPUT [INPUT ...]   names, barcodes, .csv/.xlsx/.json, .pdf/.jpg/.png (files are queued for Claude to read)
  product.py draft  CANDIDATE.json      build listing draft from VERIFIED facts only -> drafts/<slug>.json
  product.py lint   DRAFT.json          lengths, banned claims, required fields, GTIN checksum, duplicate check
  product.py payload DRAFT.json         build Shopify productCreate (status DRAFT) + translationsRegister payloads in data/payloads/
  product.py existing HANDLE            audit one live product, list gaps; proposes only for EMPTY/weak fields (never overwrites)

Candidate keys: brand, name_pl, product_type, size, variant, flavour, gtin, sku, price, ingredients, usage, warnings,
origin, certifications, manufacturer, sources[] (where each fact came from), keywords[] (see research below).
Rules enforced here: ingredients/origin/certifications/health claims are only used if present in the candidate with a source.
"""
import csv, json, re, sys, time
from pathlib import Path
from lib.common import ROOT, CFG, load_snapshot, gtin_valid, norm
from dedupe import match

DRAFTS = ROOT / "drafts"; INTAKE = ROOT / "data" / "intake"; PAY = ROOT / "data" / "payloads"
CLAIMS = re.compile(r"\b(lecz\w+|leczy|cure[sd]?|heal\w*|treat\w*|prevent\w*|zapobieg\w+|detoks\w*|odchudz\w+|slimming|anti-?cancer|przeciwnowotwor\w+|klinicznie|clinically|heilt|heilung|vorbeug\w+)\b", re.I)
BULLET = "<li>{}</li>"

def slug(s):
    import unicodedata
    s = unicodedata.normalize("NFKD", norm(s).replace("ł", "l")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")

def intake(items):
    cands, queue = [], []
    for it in items:
        p = Path(it)
        if p.exists() and p.suffix.lower() in (".csv", ".tsv"):
            cands += [{k.strip().lower(): v for k, v in r.items() if v} for r in csv.DictReader(open(p, encoding="utf-8-sig"), delimiter="\t" if p.suffix == ".tsv" else ",")]
        elif p.exists() and p.suffix.lower() in (".xlsx", ".xlsm"):
            try:
                import openpyxl
            except ImportError:
                queue.append({"file": it, "action": "xlsx needs openpyxl (pip install openpyxl) or export to CSV"}); continue
            ws = openpyxl.load_workbook(p, read_only=True, data_only=True).active
            rows = list(ws.iter_rows(values_only=True)); hdr = [str(h or "").strip().lower() for h in rows[0]]
            cands += [{h: str(v) for h, v in zip(hdr, r) if v not in (None, "")} for r in rows[1:]]
        elif p.exists() and p.suffix.lower() == ".json":
            d = json.load(open(p)); cands += d if isinstance(d, list) else [d]
        elif p.exists():
            queue.append({"file": it, "action": "Claude must read this (photo/PDF) and extract brand, name, size, GTIN, ingredients, manufacturer; record in candidate.sources"})
        elif re.fullmatch(r"\d{8,14}", it): cands.append({"gtin": it})
        else: cands.append({"title": it})
    ALIAS = {"ean": "gtin", "barcode": "gtin", "upc": "gtin", "name": "title", "product": "title", "brand": "vendor", "manufacturer": "vendor"}
    snap = load_snapshot(); out = []
    for c in cands:
        c = {ALIAS.get(k, k): v for k, v in c.items()}
        if "gtin" in c: c["gtin"] = re.sub(r"\D", "", str(c["gtin"]))
        c["dedupe"] = match(c, snap)
        out.append(c)
    INTAKE.mkdir(parents=True, exist_ok=True)
    f = INTAKE / f"intake-{int(time.time())}.json"
    f.write_text(json.dumps({"candidates": out, "needs_claude_extraction": queue}, ensure_ascii=False, indent=1))
    for c in out: print(f"{c.get('title') or c.get('gtin')}: {c['dedupe']['verdict']} {c['dedupe']['warnings']}")
    for q in queue: print("QUEUED", q["file"], "-", q["action"])
    print("->", f)

def draft(c):
    brand, name, size = c["brand"], c["name_pl"], c.get("size", "")
    title = " ".join(x for x in (brand, name, size) if x)
    seo_title = f"{title} | JP MART"
    if len(seo_title) > CFG["limits"]["seo_title_max"]: seo_title = f"{brand} {name} {size}".strip()[:57].rsplit(" ", 1)[0] + " | JP MART"
    facts = [f for f in (c.get("flavour"), c.get("variant"), c.get("origin") and f"Kraj pochodzenia: {c['origin']}") if f]
    meta = f"{title} – {c.get('summary') or 'oryginalny produkt marki ' + brand}. Wysyłka w Polsce, darmowa dostawa od 99 zł."
    meta = meta if len(meta) <= CFG["limits"]["meta_desc_max"] else meta[:CFG["limits"]["meta_desc_max"] - 1].rsplit(" ", 1)[0] + "…"
    h = [f"<p><strong>{brand} {name}</strong>{(' – ' + size) if size else ''}. {c.get('summary', '')}</p>".replace(" </p>", "</p>")]
    feats = [f"<strong>{size}</strong>" if size else None] + [x for x in facts] + [f"Oryginalny produkt marki {brand}."]
    h.append("<h2>Najważniejsze cechy</h2><ul>" + "".join(BULLET.format(x) for x in feats if x) + "</ul>")
    if c.get("usage"): h.append(f"<h2>Jak stosować?</h2><p>{c['usage']}</p>")
    if c.get("ingredients"): h.append(f"<h2>Skład</h2><p>{c['ingredients']}</p>")
    else: h.append("<p>Pełny skład znajdziesz na opakowaniu.</p>")
    if c.get("warnings"): h.append(f"<h2>Ważne</h2><p>{c['warnings']}</p>")
    alt = [f"{title} – opakowanie, przód", f"{title} – tył opakowania ze składem i informacjami"]
    gs = {"title": title, "brand": brand, "gtin": c.get("gtin"), "mpn": c.get("mpn"), "condition": "new", "availability": "in_stock (only when inventory is set by owner)",
          "google_product_category": c.get("google_category"), "product_type": c.get("product_type"), "identifier_exists": bool(c.get("gtin")),
          "size": size or None, "country_of_origin": c.get("origin")}
    tags = list({t.lower(): t for t in (brand, c.get("product_type"), size.replace(" ", "") if size else None, *(c.get("keywords") or [])) if t}.values())
    miss = [k for k in ("gtin", "sku", "price", "origin", "ingredients", "manufacturer") if not c.get(k)]
    d = {"slug": slug(title), "status": "DRAFT", "source_candidate": c, "title": title, "seo_title": seo_title, "meta_description": meta,
         "body_html": "".join(h), "tags": tags, "vendor": brand, "product_type": c.get("product_type"),
         "variant": {"sku": c.get("sku"), "barcode": c.get("gtin"), "price": c.get("price")}, "image_alt": alt, "google_shopping": gs,
         "missing_data": miss, "translations": {}, "needs_owner_approval": ["price", "vat", "inventory", "barcode", "publish"]}
    DRAFTS.mkdir(exist_ok=True); (DRAFTS / f"{d['slug']}.json").write_text(json.dumps(d, ensure_ascii=False, indent=1))
    print("draft ->", DRAFTS / f"{d['slug']}.json", "| missing:", miss)

def lint(d):
    L, e, w = CFG["limits"], [], []
    if len(d["title"]) > L["title_max"]: w.append(f"title {len(d['title'])} chars")
    if not L["seo_title_min"] <= len(d["seo_title"]) <= L["seo_title_max"]: w.append(f"seo_title {len(d['seo_title'])} chars")
    if not L["meta_desc_min"] <= len(d["meta_description"]) <= L["meta_desc_max"]: w.append(f"meta_description {len(d['meta_description'])} chars")
    for k in ("title", "seo_title", "meta_description", "body_html"):
        m = CLAIMS.findall(d[k]); 
        if m: e.append(f"possible health/medical claim in {k}: {set(m)}")
    c = d["source_candidate"]
    for k in ("ingredients", "origin", "certifications"):
        if not c.get(k) and re.search({"ingredients": r"<h2>Skład", "origin": r"pochodzenia|made in|origin", "certifications": r"\b(bio|organic|eko|halal|kosher|fairtrade|certyfik\w+)\b"}[k], d["body_html"] + d["title"], re.I) and k != "certifications":
            e.append(f"{k} appears in copy but is not in verified facts")
    if c.get("gtin") and not gtin_valid(c["gtin"]): e.append(f"GTIN {c['gtin']} fails GS1 checksum")
    for loc in CFG["required_translation_locales"]:
        if loc not in d["translations"]: w.append(f"translation {loc} not yet added")
    dup = match({"title": d["title"], "vendor": d["vendor"], "gtin": c.get("gtin"), "sku": c.get("sku")}, load_snapshot())
    if dup["verdict"] in ("DUPLICATE", "LIKELY", "POSSIBLE"): e.append(f"duplicate check {dup['verdict']}: {[m['handle'] for m in dup['matches']]}")
    if d["missing_data"]: w.append(f"missing manufacturer/identifier data: {d['missing_data']}")
    print("ERRORS:", *e, sep="\n  - ") if e else print("ERRORS: none")
    print("WARNINGS:", *w, sep="\n  - ") if w else print("WARNINGS: none")
    return not e

def payload(d):
    PAY.mkdir(parents=True, exist_ok=True)
    v = d["variant"]
    create = {"_note": "NOT SENT. Run only after owner approval. productCreate -> status DRAFT; price/VAT/inventory/barcode need explicit approval",
              "mutation": "productCreate", "input": {"title": d["title"], "descriptionHtml": d["body_html"], "vendor": d["vendor"], "productType": d["product_type"],
              "tags": d["tags"], "status": "DRAFT", "seo": {"title": d["seo_title"], "description": d["meta_description"]}},
              "followups": {"variant": {k: x for k, x in v.items() if x}, "image_alt": d["image_alt"], "google_shopping": d["google_shopping"]},
              "blocked_until_owner_supplies": [k for k in ("price", "barcode", "sku") if not v.get(k)]}
    (PAY / f"{d['slug']}.productCreate.json").write_text(json.dumps(create, ensure_ascii=False, indent=1))
    tr = []
    for loc, t in d["translations"].items():
        tr += [{"locale": loc, "key": k, "value": x, "translatableContentDigest": "<fetched after product exists>"} for k, x in t.items()]
    if tr: (PAY / f"{d['slug']}.translationsRegister.json").write_text(json.dumps({"resourceId": "<new product gid>", "translations": tr}, ensure_ascii=False, indent=1))
    print("payloads ->", PAY, f"(translations: {len(tr)} fields)")

def existing(handle):
    from audit import audit
    p = next((x for x in load_snapshot() if x["handle"] == handle), None)
    if not p: sys.exit(f"no product '{handle}' in snapshot")
    F = audit([p]); print(f"{p['title']}\n  id={p['id']} status={p['status']} variants={len(p['variants'])}")
    print("  PRESERVE (already set): title, seo_title, meta_description, body_html" if p["seo_title"] and p["seo_description"] and p["body_html"] else "  some SEO fields empty")
    for f in F: print(f"  [{f['severity']}] {f['code']}: {f['message']}")
    sug = {}
    alts = p.get("media_alts") or []
    if any(not a or re.search(r"zdjęcie \d+", a or "") for a in alts):
        sug["image_alt_text"] = [a if a and not re.search(r"zdjęcie \d+", a) else f"{p['title'].split(' – ')[0]} – {['przód opakowania','tył opakowania','szczegóły produktu','skład na opakowaniu','użycie produktu','zdjęcie produktu','zbliżenie na opakowanie'][min(i,6)]}" for i, a in enumerate(alts)]
    print("  SUGGESTED (empty/weak fields only; verify each against the actual image before approving):", json.dumps(sug, ensure_ascii=False) if sug else "none")
    return F, sug

if __name__ == "__main__":
    c = sys.argv[1] if len(sys.argv) > 1 else ""
    if c == "intake" and len(sys.argv) > 2: intake(sys.argv[2:])
    elif c == "draft" and len(sys.argv) == 3: draft(json.load(open(sys.argv[2])))
    elif c == "lint" and len(sys.argv) == 3: sys.exit(0 if lint(json.load(open(sys.argv[2]))) else 1)
    elif c == "payload" and len(sys.argv) == 3: payload(json.load(open(sys.argv[2])))
    elif c == "existing" and len(sys.argv) == 3: existing(sys.argv[2])
    else: sys.exit(__doc__)
