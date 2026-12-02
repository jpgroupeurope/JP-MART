---
name: jpmart-product
description: Create or improve JP MART (jpmart.eu Shopify) product listings from names, barcodes, photos, PDFs, Excel/CSV or supplier info - research, duplicate check, PL copy, EN/DE (and other-language) translations, SEO, Google Shopping attributes, alt text, Shopify DRAFT payloads. Also audits listings. Never changes live Shopify without approval.
---
# /jpmart-product

Engine lives in `jpmart/` (Python stdlib; run from that dir). Store: jpmart.eu, primary locale pl, live locales pl/de/en, currency PLN.

## HARD RULES (see CLAUDE.md)
1. **No write to Shopify** (create/update product, translationsRegister, prices, VAT, inventory, barcodes, status, publish) without the owner's explicit approval for that specific change. Reads are free.
2. After approval only DRAFT products may be created; publishing/ACTIVE, price, VAT, inventory, barcode each need their own approval.
3. Preserve existing SEO/content: only fill EMPTY or clearly weak fields; propose, never overwrite. Existing translations are never overwritten - changes go to `proposals/translations/` for review.
4. Never invent ingredients, certifications, health claims, origin, GTIN or metrics. Use facts from supplied files/packaging/manufacturer pages; record sources in `candidate.sources`. Unknown -> "Pełny skład na opakowaniu" and list under `missing_data`.
5. No keyword volume/KD/ranking without a real tool result (`research.py check` enforces). Tool order: Ahrefs, Semrush, Search Console/Merchant (Windsor), then web search for SERP/competitors/intent with metrics = null.

## Workflow
1. **Refresh snapshot** (reads only): run the Shopify queries in `jpmart/queries.md`, save outputs, `python3 ingest.py <files>` (stats: translations come from `translatableResources`, never assumed).
2. **Intake**: `python3 product.py intake <names|barcodes|csv|xlsx|json|photos|pdfs>`. For photos/PDFs read them yourself and write a candidate JSON (brand, name_pl, size, gtin, ingredients, usage, warnings, manufacturer, sources). Output includes duplicate verdict (GTIN > SKU > ID > fuzzy). Stop on DUPLICATE; ask on LIKELY/POSSIBLE.
3. **Research**: keywords, competitors, local-language intent for each target language -> `jpmart/research/<slug>.json`; `python3 research.py check`.
4. **Draft**: `python3 product.py draft candidate.json` -> `drafts/<slug>.json`; polish copy using only verified facts (title <=70, SEO title <=60, meta 70-160, useful specs, image alt per image).
5. **Translate**: add `translations.{en,de,...}` {title, meta_title, meta_description, body_html} to the draft - faithful, same HTML tags/links/numbers. Languages: pl primary, en, de live; fr, nl, it, es planned. One language version serves several markets (config.json `locale_market_map`) - do not create per-country copies.
6. **Lint**: `python3 product.py lint drafts/<slug>.json` (claims, unverified facts, GTIN checksum, duplicates, lengths).
7. **Payloads**: `python3 product.py payload drafts/<slug>.json` -> `data/payloads/` (not sent). Present to owner; apply via Shopify tools only after approval.
Existing product: `python3 product.py existing <handle>`. Translation gaps: `python3 translations.py gaps|scaffold|fill|validate|payloads`.
Audit: `python3 audit.py [--since-last] [--save-state]`.

## Weekly SEO check (Mon 09:45 Europe/Warsaw, read-only)
Refresh snapshot -> `audit.py --since-last --save-state` -> report only new/changed actionable findings; if nothing new, say so in one line.
