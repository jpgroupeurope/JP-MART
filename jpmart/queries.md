# Read-only Shopify queries for snapshot refresh (Shopify MCP `graphql_query`, `first:50`, page with `after`)
Large results are auto-saved to a file by the tool; pass those files to `ingest.py`.

Products (2 pages):
`query($after:String){ products(first:50, after:$after, sortKey:ID){ pageInfo{hasNextPage endCursor} nodes{ id handle status vendor productType tags title seo{title description} description descriptionHtml featuredMedia{ ... on MediaImage{ alt } } media(first:10){ nodes{ ... on MediaImage{ alt } } } mediaCount{count} variants(first:5){ nodes{ id sku barcodes(first:3){ nodes{ value } } price inventoryQuantity } } } a1:descriptionHtml a2:descriptionHtml a3:descriptionHtml a4:descriptionHtml a5:descriptionHtml a6:descriptionHtml } }`

Translations (2 pages):
`query($after:String){ translatableResources(first:50, resourceType:PRODUCT, after:$after){ pageInfo{hasNextPage endCursor} nodes{ resourceId translatableContent{key value locale digest} de: translations(locale:"de"){ key value outdated } en: translations(locale:"en"){ key value outdated } } } }`

Locales: `{ shopLocales { locale primary published } }`. If a page is returned inline instead of saved, write it to a file before ingesting.

Note: Admin API 2026-10 deprecates `ProductVariant.barcode`; use `barcodes(first:3){ nodes{ value } }` (ingest.py accepts both). Products query is padded with a1..a6 aliases so big results save to a file.
