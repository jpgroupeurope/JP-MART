"""Shared helpers for the JP MART listing automation (stdlib only)."""
import json, re, html
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CFG = json.loads((ROOT / "config.json").read_text())
SNAP = ROOT / "data" / "snapshot" / "products.json"


def load_snapshot():
    return json.loads(SNAP.read_text())


def strip_html(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def words(s):
    return len(strip_html(s).split())


def gtin_valid(code):
    """GS1 mod-10 check for GTIN-8/12/13/14."""
    c = re.sub(r"\D", "", code or "")
    if len(c) not in (8, 12, 13, 14):
        return False
    d = [int(x) for x in c]
    chk = d.pop()
    total = sum(x * (3 if i % 2 == 0 else 1) for i, x in enumerate(reversed(d)))
    return (10 - total % 10) % 10 == chk


def norm(s):
    s = html.unescape(s or "").lower()
    s = re.sub(r"[^\w\s%.,]", " ", s)
    return re.sub(r"\s+", " ", s).strip()
