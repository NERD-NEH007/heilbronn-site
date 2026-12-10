"""Per-configuration download files and the site-wide bundle."""

import io
import json
import zipfile

from .config import BASE, DIST, SITE_ORIGIN
from .describe import credit_lines_text

DOMAIN_LINE = {
    "square": "unit square [0,1]^2; value = min triangle area",
    "triangle": "triangle (0,0),(1,0),(0,1); value = min 2*area (normalized to unit-area domain)",
    "convex": "convex hull of the points; value = min triangle area / hull area (scale-invariant)",
    "circle": "unit-radius disk x^2 + y^2 <= 1; value = min triangle area / pi",
}

BUNDLE_README = (
    "Best known Heilbronn configurations (square, triangle, convex, circle),\n"
    f"collected at {SITE_ORIGIN}{BASE}/ .\n"
    "See ATTRIBUTION in each points.json (coordinates_source) and\n"
    f"{SITE_ORIGIN}{BASE}/methods/ for provenance.\n")


def points_txt(doc):
    header = [
        f"Heilbronn {doc['variant']} n={doc['n']}",
        f"value (exact area implied by these coordinate literals): {doc['value']['decimal']}",
        f"domain: {DOMAIN_LINE[doc['variant']]}",
        *credit_lines_text(doc),
    ]
    if src := doc.get("coordinates_source"):
        header.append(f"coordinates: {src['ref']}" + (f" ({src['note']})" if src.get("note") else ""))
    header.append(f"via: {SITE_ORIGIN}{BASE}/{doc['variant']}/{doc['n']}/")
    lines = [f"# {h}" for h in header] + [f"{x}\t{y}" for x, y in doc["points"]]
    return "\n".join(lines) + "\n"


def points_csv(doc):
    return "x,y\n" + "\n".join(f"{x},{y}" for x, y in doc["points"]) + "\n"


def values_json(docs):
    """The table the in-browser verifier compares against."""
    values = {}
    for (v, n), doc in sorted(docs.items()):
        values.setdefault(v, {})[str(n)] = {
            "decimal": doc["value"]["decimal"],
            "fraction": doc["value"]["fraction"],
            "status": doc["status"],
        }
    return json.dumps(values, separators=(",", ":"))


def write_downloads(docs):
    """points.txt / .csv / .json next to every entry page, and one zip of
    all of them."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as bundle:
        bundle.writestr("README.txt", BUNDLE_README)
        for (v, n), doc in sorted(docs.items()):
            if not doc["points"]:
                continue
            txt = points_txt(doc)
            full = json.dumps(doc, indent=1, ensure_ascii=False) + "\n"
            d = DIST / v / str(n)
            d.mkdir(parents=True, exist_ok=True)
            (d / "points.txt").write_text(txt)
            (d / "points.csv").write_text(points_csv(doc))
            (d / "points.json").write_text(full)
            bundle.writestr(f"{v}/n{n:02d}/points.txt", txt)
            bundle.writestr(f"{v}/n{n:02d}/points.json", full)
    (DIST / "data").mkdir(parents=True, exist_ok=True)
    (DIST / "data" / "heilbronn-all.zip").write_bytes(buf.getvalue())
