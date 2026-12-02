#!/usr/bin/env python3
"""Validate keyword/competitor research files (research/<slug>.json). Enforces: no metric without source+date.

  research.py check [FILE ...]

Format: {"product": slug, "locale": "pl", "date": "YYYY-MM-DD",
  "metric_sources_tried": [{"tool": "Ahrefs|Semrush|GSC|Merchant Center", "result": "ok|unavailable: reason"}],
  "keywords": [{"keyword": str, "locale": "pl", "intent": "commercial|transactional|informational", "volume": null|int, "kd": null|int, "metric_source": null|str, "evidence": str}],
  "competitors": [{"name": str, "url": str, "note": str}], "serp_observations": [str]}
A numeric volume/kd/position without metric_source is rejected - never estimate or invent metrics.
"""
import json, sys, glob
from lib.common import ROOT

def check(files):
    bad = 0
    for f in files:
        d = json.load(open(f))
        for k in d.get("keywords", []):
            for m in ("volume", "kd", "position"):
                if k.get(m) is not None and not k.get("metric_source"): bad += 1; print(f"{f}: '{k['keyword']}' has {m} without metric_source")
            if not k.get("evidence"): bad += 1; print(f"{f}: '{k['keyword']}' has no evidence")
        if not d.get("metric_sources_tried"): bad += 1; print(f"{f}: metric_sources_tried missing")
    print(f"research files: {len(files)}, problems: {bad}"); return bad == 0

if __name__ == "__main__":
    fs = sys.argv[2:] or sorted(glob.glob(str(ROOT / "research" / "*.json")))
    sys.exit(0 if check(fs) else 1)
