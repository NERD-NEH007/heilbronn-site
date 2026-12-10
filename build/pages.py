"""Render the whole site into dist/heilbronn/ from the canonical data.

One function per kind of page. Prose lives in templates/, the sentences
derived from a configuration in describe.py, figures in svggen.py.
"""

import dataclasses
import functools
import hashlib
import json
import shutil

import jinja2

from . import describe
from .cache import cached_map
from .charts import build_charts
from .config import (ASSETS, BASE, DIST, DIST_ROOT, N_MAX, N_MIN, SITE_ORIGIN,
                     TEMPLATES, VARIANTS, load_curated, load_docs)
from .derive import derive_job
from .downloads import values_json, write_downloads
from .families import generate as family_generate
from .format import (best_decimal, card_value, ellipsized, fixed8, pretty_poly,
                     short_value, truncated)
from .leaderboard import leaderboards
from .ogimage import card_png
from .records_feed import atom, record_events
from .svggen import family_svg, figure_svg

# title: the variant page's heading; short: breadcrumbs and entry titles;
# card: the home-page tile and social card; thumb: the n whose figure
# represents the variant. The intro paragraphs are templates/intro/*.html.
VARIANT_PAGES = {
    "square": {
        "title": "The Heilbronn Problem for Squares", "short": "Square", "card": "Squares",
        "blurb": "Arranging n points in the unit square to maximize the minimal triangle area.",
        "thumb": 16},
    "triangle": {
        "title": "The Heilbronn Problem for Triangles", "short": "Triangle", "card": "Triangles",
        "blurb": "Optimal point arrangements in a triangle of unit area.",
        "thumb": 9},
    "convex": {
        "title": "The Heilbronn Problem for Convex Regions", "short": "Convex",
        "card": "Convex regions",
        "blurb": "Maximizing minimal triangle area when the convex container is optimized freely.",
        "thumb": 18},
    "circle": {
        "title": "The Heilbronn Problem for Circles", "short": "Circle", "card": "Circles",
        "blurb": "Optimal point arrangements in a disk of unit area.",
        "thumb": 10},
}

NAV = [(v, VARIANT_PAGES[v]["short"]) for v in VARIANTS] + [
    ("trends", "Trends"), ("leaderboard", "Leaderboard"),
    ("verifier", "Verifier"), ("methods", "Methods")]

ALL_NS = range(N_MIN, max(N_MAX.values()) + 1)
CARD_FOOTER = SITE_ORIGIN.split("://")[1] + BASE

# The trends page compares mean n²·A(n) over each later bin with this range.
TREND_BASE = (20, 36)
TREND_BINS = ((37, 60), (61, 80), (81, 100))


@dataclasses.dataclass(eq=False)
class Site:
    docs: dict          # {(variant, n): canonical doc}
    derived: dict       # {(variant, n): derive() result}, entries with points
    env: jinja2.Environment
    bib: dict
    cards: list = dataclasses.field(default_factory=list)  # (path, card job)

    def ns(self, variant):
        return [n for (v, n) in self.docs if v == variant]

    @functools.cache
    def figure(self, variant, n):
        doc = self.docs[(variant, n)]
        return figure_svg(variant, doc["points"], self.derived[(variant, n)])

    def write(self, rel, template, **context):
        """Render a template to dist/heilbronn/<rel>index.html ("" is the
        home page); pages know their own URL for canonical and og tags."""
        out = DIST / rel / "index.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(self.env.get_template(template).render(
            section=rel.split("/")[0] or "index", page_path=f"{BASE}/{rel}", **context))

    def card(self, rel, figure, heading, value, status):
        self.cards.append((DIST / rel / "og.png",
                           (figure, heading, value, status, CARD_FOOTER)))


def publish_assets(docs):
    """Copy css/js into dist under content-hashed names, plus values.json
    for the verifier; returns {source name: published name}."""
    out = DIST / "assets"
    out.mkdir(parents=True, exist_ok=True)
    assets = {}

    def publish(name, data):
        stem, _, suffix = name.rpartition(".")
        hashed = f"{stem}.{hashlib.sha256(data).hexdigest()[:10]}.{suffix}"
        (out / hashed).write_bytes(data)
        assets[name] = hashed

    for src in sorted(ASSETS.glob("css/*.css")) + sorted(ASSETS.glob("js/*.js")):
        publish(src.name, src.read_bytes())
    publish("values.json", values_json(docs).encode())
    return assets


def publish_icons():
    """assets/icons/ into the site, and again at the domain root, where
    browsers and home-screen savers look without reading the page."""
    for icon in sorted((ASSETS / "icons").iterdir()):
        shutil.copy(icon, DIST / icon.name)
        if icon.suffix != ".svg":
            shutil.copy(icon, DIST_ROOT / icon.name)
    shutil.copy(ASSETS / "icons" / "apple-touch-icon.png",
                DIST_ROOT / "apple-touch-icon-precomposed.png")


def make_env(assets):
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(TEMPLATES),
        autoescape=True, trim_blocks=True, lstrip_blocks=True)
    env.globals.update(base=BASE, site_origin=SITE_ORIGIN, assets=assets, nav=NAV,
                       badge_labels=describe.BADGE_LABELS)
    return env


def family_context(variant, n, doc, derived):
    """The proven one-parameter family at this entry, if there is one:
    (template context, family.json download), else (None, None)."""
    spec = family_generate(variant, n, doc)
    if not spec:
        return None, None
    svg, payload = family_svg(variant, doc["points"], derived, spec)
    context = {
        "svg": svg,
        "caption": spec["caption"],
        "param": spec["param"],
        "stored_tick": round(spec["param"]["stored_at"] * 1000),
        "json": json.dumps(payload, separators=(",", ":")).replace("</", "<\\/"),
    }
    download = {
        "variant": variant, "n": n,
        "param": spec["param"],
        "moving": spec["moving"],
        "samples": spec["samples"],
        "caption": spec["caption"],
        "verification": (
            "each sample's 30-decimal literals verified in exact "
            "arithmetic to within relative 1e-20 of the stored "
            "configuration's exact value at build time"),
    }
    return context, download


def entry_page(site, variant, n):
    doc = site.docs[(variant, n)]
    derived = site.derived.get((variant, n))
    val = doc["value"]
    rel = f"{variant}/{n}/"
    meta = VARIANT_PAGES[variant]
    figure = family = None
    if doc["points"]:
        figure = site.figure(variant, n)
        (DIST / rel).mkdir(parents=True, exist_ok=True)
        (DIST / rel / "figure.svg").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n' + figure)
        site.card(rel, figure, f"{meta['short']}, n = {n}", f"A = {card_value(doc)}",
                  describe.CARD_STATUS[doc["status"]])
        family, family_download = family_context(variant, n, doc, derived)
        if family:
            (DIST / rel / "family.json").write_text(json.dumps(family_download, indent=1))
    ns = site.ns(variant)
    i = ns.index(n)
    sym = derived["symmetry"] if derived else None
    site.write(
        rel, "entry.html",
        slug=variant, n=n, variant_title=meta["short"], doc=doc, val=val,
        # an entry without coordinates has no card of its own
        og_image=f"{BASE}/{rel}og.png" if figure else f"{BASE}/{variant}/og.png",
        value_head=truncated(val.get("decimal"), 17),
        value_short=short_value(doc),
        poly=pretty_poly(val.get("minimal_polynomial")),
        exact_poly=val.get("exact_poly") or {},
        figure=figure,
        family=family,
        fig_caption=describe.figure_caption(derived) if derived else "",
        classes=describe.class_rows(derived) if derived else [],
        tie_count=len(derived["ties"]) if derived else 0,
        has_symmetry_elements=bool(sym and (sym["rotation"] or sym["axes"])),
        symmetry_text=describe.symmetry_sentence(doc, derived),
        orbit_line=describe.orbit_sentence(derived),
        provenance=describe.provenance_html(doc),
        references=[site.bib[r] for r in doc.get("references", []) if r in site.bib],
        prev=ns[i - 1] if i > 0 else None,
        next=ns[i + 1] if i + 1 < len(ns) else None,
        cross=[(w, VARIANT_PAGES[w]["short"]) for w in VARIANTS
               if w != variant and (w, n) in site.docs],
    )


def variant_page(site, variant):
    """One long page of classic entry rows, one per n."""
    meta = VARIANT_PAGES[variant]
    entries = []
    for n in site.ns(variant):
        doc = site.docs[(variant, n)]
        val = doc["value"]
        credit_lines = describe.credit_lines_html(doc)
        if not credit_lines and doc.get("notes"):
            # No finder on record (circle n = 5–7, the regular polygons):
            # the curated note says what is known instead of a blank.
            # First sentence only; the entry page carries the rest.
            credit_lines.append(doc["notes"][0].split(". ")[0].rstrip(".") + ".")
        entries.append({
            "n": n,
            "status": doc["status"],
            "has_figure": bool(doc["points"]),
            "mathml": val.get("exact_mathml"),
            "exact_text": None if val.get("exact_mathml") else val.get("exact_display"),
            "poly_mathml": None if val.get("exact_mathml") else val.get("poly_mathml"),
            "dec": ellipsized(best_decimal(doc)),
            "credit_lines": credit_lines,
            "symline": describe.symmetry_summary(doc, site.derived.get((variant, n))),
        })
    ns = site.ns(variant)
    site.card(f"{variant}/", site.figure(variant, meta["thumb"]), meta["card"],
              f"n = {ns[0]} to {ns[-1]}", "best known configurations")
    site.write(f"{variant}/", "variant.html", slug=variant, title=meta["title"],
               blurb=meta["blurb"], og_image=f"{BASE}/{variant}/og.png", entries=entries)


def index_page(site):
    events = record_events()
    (DIST / "records.xml").write_text(atom(events, SITE_ORIGIN, BASE))
    recent = [{
        "date": e["date"][:10], "slug": e["variant"], "n": e["n"],
        "title": VARIANT_PAGES[e["variant"]]["short"], "value": e["new"][:10],
        "gain": f"+{float(e['gain']) * 100:.2f}%", "credit": e["credit"],
    } for e in events[:10]]
    value_rows = [{"n": n, "cells": [
        {"slug": v, "display": fixed8(doc), "status": doc["status"]}
        if (doc := site.docs.get((v, n))) else None
        for v in VARIANTS]} for n in ALL_NS]
    site.card("", site.figure("square", 16), "Record tables",
              f"n = {N_MIN} to {max(n for _, n in site.docs)}",
              " · ".join(VARIANTS))
    site.write("", "index.html", recent=recent, value_rows=value_rows,
               variants=[{"slug": v, **VARIANT_PAGES[v]} for v in VARIANTS])


def trend_gaps(docs):
    """Mean n²·A(n) over each bin of n > 36, relative to the mean over
    TREND_BASE, per variant: {variant: [(lo, hi, percent), ...]}."""
    def mean(v, lo, hi):
        xs = [n * n * float(docs[(v, n)]["value"]["decimal"])
              for n in range(lo, hi + 1) if (v, n) in docs]
        return sum(xs) / len(xs) if xs else None
    out = {}
    for v in VARIANTS:
        base = mean(v, *TREND_BASE)
        rows = [(lo, hi, 100 * (m / base - 1)) for lo, hi in TREND_BINS
                if base and (m := mean(v, lo, hi)) is not None]
        if rows:
            out[v] = rows
    return out


def other_pages(site):
    n_max = {v: site.ns(v)[-1] for v in VARIANTS}
    site.write("trends/", "trends.html", n_max=n_max,
               charts=build_charts(site.docs), trend_gaps=trend_gaps(site.docs))
    site.write("methods/", "methods.html", bib=list(site.bib.values()))
    site.write("leaderboard/", "leaderboard.html", n_max=n_max,
               boards=leaderboards(site.docs))
    site.write("verifier/", "verifier.html")
    (DIST / "404.html").write_text(site.env.get_template("404.html").render())

    urls = [f"{BASE}/"] + [f"{BASE}/{s}/" for s in ("trends", "leaderboard", "verifier", "methods")]
    for v in VARIANTS:
        urls += [f"{BASE}/{v}/"] + [f"{BASE}/{v}/{n}/" for n in site.ns(v)]
    locs = "\n".join(f"  <url><loc>{SITE_ORIGIN}{u}</loc></url>" for u in urls)
    (DIST / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{locs}\n</urlset>\n")
    (DIST_ROOT / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\nSitemap: {SITE_ORIGIN}{BASE}/sitemap.xml\n")


def write_cards(cards):
    """Social cards are the slowest product of the build; cached by content."""
    paths, card_jobs = zip(*cards)
    for path, png in zip(paths, cached_map("og", card_png, card_jobs, chunksize=4)):
        path.write_bytes(png)


def render():
    docs = load_docs()
    with_points = [key for key, doc in docs.items() if doc["points"]]
    derived = dict(zip(with_points, cached_map(
        "derive", derive_job, [(v, docs[(v, n)]["points"]) for v, n in with_points],
        chunksize=4)))

    if DIST_ROOT.exists():
        shutil.rmtree(DIST_ROOT)
    site = Site(docs, derived, make_env(publish_assets(docs)),
                load_curated("references.json")["bib"])
    for variant, n in docs:
        entry_page(site, variant, n)
    for variant in VARIANTS:
        variant_page(site, variant)
    index_page(site)
    other_pages(site)
    write_downloads(docs)
    publish_icons()
    write_cards(site.cards)
