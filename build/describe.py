"""The sentences the pages say about a configuration: who found and proved
it, where the coordinates come from, its symmetry and its minimal
triangles. Functions returning HTML escape everything that originates in
data files — names, refs and notes can be contributor-supplied."""

from html import escape

from .derive import symmetry_label
from .svggen import single_color

BADGE_LABELS = {"proven": "proven", "numerical": "numerically optimal",
                "record": "record"}
CARD_STATUS = {"proven": "proven optimal", "numerical": "numerically optimal",
               "record": "best known"}

COORDINATE_ORIGIN = {
    "spiralulam": "from spiralulam/heilbronn (MIT)",
    "alphaevolve": "as published by AlphaEvolve (Google DeepMind)",
    "exact-construction": "generated from the exact construction",
    "reconstructed": "reconstructed by local optimization",
    "paper": "exact, as published in",
    "external": "by an external contributor, re-verified here",
}

def _dated(credit, sep=", "):
    return f"{sep}{credit['date']}" if credit["date"] else ""


def credit_lines_html(doc, *, strong=False, trivial="Trivial."):
    """One sentence each for the finder, the prover and a numerical
    certificate. A solver certificate is never worded as a proof."""
    c = doc["credit"]
    proof_url = (doc.get("proof") or {}).get("url")

    def name(credit):
        text = escape(credit["name"])
        return f"<strong>{text}</strong>" if strong else text

    def linked(text):
        return f'<a href="{escape(proof_url, quote=True)}">{text}</a>' if proof_url else text

    lines = []
    if c["trivial"]:
        lines.append(trivial)
    if c["found"]:
        lines.append(f"Found by {name(c['found'])}{escape(_dated(c['found']))}.")
    if c["proved"]:
        lines.append(f"{linked('Proved optimal')} by {name(c['proved'])}"
                     f"{escape(_dated(c['proved']))}.")
    if num := c.get("numerical"):
        lines.append(f"{linked('Numerically optimal')}: solved to global optimality "
                     f"within solver tolerances by {name(num)}{escape(_dated(num))}. "
                     "The certificate is floating-point, not a rigorous proof.")
    return lines


def credit_lines_text(doc):
    """The same credits as plain text, for the points.txt header."""
    c = doc["credit"]
    lines = []
    if c["trivial"]:
        lines.append("credit: trivial configuration")
    elif c["found"]:
        lines.append(f"credit: found by {c['found']['name']}{_dated(c['found'])}")
    if c["proved"]:
        lines.append(f"proved optimal by {c['proved']['name']}{_dated(c['proved'])}")
    if num := c.get("numerical"):
        lines.append("numerically optimal (global solver, within tolerances; "
                     f"not a proof): {num['name']}{_dated(num)}")
    return lines


def provenance_html(doc):
    """The entry page's provenance list: credits, curated notes, where the
    coordinates come from, and what the exact verification found."""
    lines = credit_lines_html(doc, strong=True, trivial="Trivial configuration.")
    lines += doc.get("notes", [])  # curated HTML from the record ledger
    if src := doc.get("coordinates_source"):
        origin = COORDINATE_ORIGIN.get(src["kind"], src["kind"])
        if src["kind"] == "external" and (src.get("ref") or "").startswith("this site's search campaign"):
            origin = "from this site's companion repository, re-verified here"
        note = f" — {escape(src['note'])}" if src.get("note") else ""
        lines.append(f"Coordinates {origin}: <code>{escape(src['ref'])}</code>{note}.")
    if v := doc.get("verify"):
        lines.append(f"Verified in exact arithmetic: all {v['triples_checked']} triples "
                     f"enumerated, {v['num_min_ties']} tied at the minimum.")
    return lines


def _lower_first(s):
    return s[0].lower() + s[1:]


def symmetry_sentence(doc, derived):
    """Entry page: the detected group, spelled out."""
    if derived is None:
        label = doc["symmetry"]["reported"]
        return f"Reported symmetry: {label}." if label else "Unknown."
    sym = derived["symmetry"]
    label = symmetry_label(sym, doc["variant"])
    if sym.get("approx"):
        return (f"Approximately {_lower_first(label)} (group {sym['group']}: the "
                f"configuration sits within ~10⁻⁴ of exact symmetry, but the optimum "
                f"is not exactly symmetric at coordinate precision).")
    return f"{label} (group {sym['group']}, order {sym['order']})."


def symmetry_summary(doc, derived):
    """Variant page: symmetry and tie count on one line."""
    if derived is None:
        return None
    sym = derived["symmetry"]
    label = symmetry_label(sym, doc["variant"])
    if sym.get("approx"):
        label = "approximately " + _lower_first(label)
    ties = len(derived["ties"])
    return f"{label} · {ties} minimal triangle{'s' if ties != 1 else ''}"


def orbit_sentence(derived):
    """"18 points in 2 orbits (12 + 6)" — or None when every orbit is a
    single point."""
    orbits = (derived or {}).get("orbits") or []
    if all(len(o) == 1 for o in orbits):
        return None
    sizes = sorted((len(o) for o in orbits), reverse=True)
    return (f"{sum(sizes)} points in {len(sizes)} orbit{'s' if len(sizes) != 1 else ''} "
            f"({' + '.join(map(str, sizes))}) — hover a point to see its orbit.")


def figure_caption(derived):
    ties, classes = len(derived["ties"]), derived["classes"]
    if not single_color(classes):
        return (f"{ties} minimal triangles in {len(classes)} congruence classes, "
                "colored by class.")
    return (f"{ties} triangles tie for the minimal area." if ties > 1
            else "A unique minimal triangle.")


def class_rows(derived):
    """Rows of the minimal-triangles table, one per congruence class."""
    single = single_color(derived["classes"])
    return [{
        "cc": 0 if single else i,
        "swatch": not single,
        "count": len(cls["triangles"]),
        "sides": " · ".join(f"{s:.4f}" for s in cls["sides"]),
        "tris": "  ".join("(" + ",".join(map(str, t)) + ")" for t in cls["triangles"][:12])
                + ("  …" if len(cls["triangles"]) > 12 else ""),
    } for i, cls in enumerate(derived["classes"])]
