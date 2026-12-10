"""Where things live and what the site covers: the one place for paths,
variants and table sizes. Stdlib only — scripts/check_submission.py imports
this on untrusted pull requests, before anything is installed."""

import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
SOURCES = ROOT / "data" / "sources"
CURATED = ROOT / "data" / "curated"
CANONICAL = ROOT / "data" / "canonical"
TEMPLATES = ROOT / "templates"
ASSETS = ROOT / "assets"
CACHE = ROOT / ".cache" / "build"

# dist/ is the web root; the site itself lives under BASE.
DIST_ROOT = ROOT / "dist"
BASE = "/heilbronn"
DIST = DIST_ROOT / BASE.lstrip("/")
SITE_ORIGIN = "https://math.tejstead.com"

VARIANTS = ("square", "triangle", "convex", "circle")
N_MIN = 3
# Per-variant n cap. Sizes inside the cap with neither a source nor a ledger
# entry are skipped (no canonical row, no page), so a cap can run ahead of
# the data. Directory names are n{n:02d}, so n = 100 is "n100".
N_MAX = {"square": 100, "triangle": 100, "convex": 100, "circle": 100}


def ns(variant):
    return range(N_MIN, N_MAX[variant] + 1)


def canonical_path(variant, n):
    return CANONICAL / variant / f"n{n:02d}.json"


def load_curated(name):
    p = CURATED / name
    return json.loads(p.read_text()) if p.exists() else {}


def load_docs():
    """Every canonical row, {(variant, n): doc}, ordered by variant then n."""
    docs = {}
    for variant in VARIANTS:
        for n in ns(variant):
            p = canonical_path(variant, n)
            if p.exists():
                docs[(variant, n)] = json.loads(p.read_text())
    return docs
