"""Coordinate sources: every lane under data/sources/ that can supply a
configuration for (variant, n), read into one candidate shape. Ingest
verifies each candidate exactly and keeps the best.

Coordinates travel as decimal strings ([[x, y], ...]) so that no digit is
lost between a source file and the canonical row.
"""

import functools
import importlib.util
import json
import math
import re
from fractions import Fraction

from .config import SOURCES
from .derive import TOL, detect_symmetry
from .verify_exact import parse_points_text


def frac_to_dec(fr):
    """Exact decimal string for a Fraction with 10-smooth denominator (all
    source coordinates are decimal literals, so this always applies).
    Integer arithmetic throughout: Decimal division would round to the
    context precision (28 digits) and silently perturb 30-digit literals."""
    num, den = fr.numerator, fr.denominator
    k = 0
    while den % 10 == 0:
        den //= 10
        k += 1
    while den % 2 == 0:
        den //= 2
        num *= 5
        k += 1
    while den % 5 == 0:
        den //= 5
        num *= 2
        k += 1
    if den != 1:
        raise ValueError(f"denominator of {fr} is not 10-smooth")
    sign = "-" if num < 0 else ""
    digits = str(abs(num)).rjust(k + 1, "0")
    if k == 0:
        return sign + digits
    s = sign + digits[:-k] + "." + digits[-k:]
    return s.rstrip("0").rstrip(".") if "." in s else s



def points_to_strings(points):
    return [[frac_to_dec(x), frac_to_dec(y)] for x, y in points]


def orient_triangle_mirror(points_str):
    """Triangle configurations with exactly one mirror symmetry are stored
    with that mirror as the vertical axis of the equilateral display, i.e.
    through the apex (0,1) of the right frame. The container's vertex
    permutations are exact, area-preserving affine maps, so this changes no
    value and no digit of precision; it is the identity for configurations
    already oriented that way, and for every other symmetry group."""
    pts = [(float(x), float(y)) for x, y in points_str]
    sym = detect_symmetry("triangle", pts, tol=TOL)
    if sym["group"] != "D1":
        return points_str
    ang = math.degrees(sym["axes"][0]["angle"]) % 180
    fr = [(Fraction(x), Fraction(y)) for x, y in points_str]
    if abs(ang - 150) < 1e-6:    # mirror fixes vertex (1,0): send it to the apex
        fr = [(1 - x - y, x) for x, y in fr]
    elif abs(ang - 30) < 1e-6:   # mirror fixes vertex (0,0)
        fr = [(y, 1 - x - y) for x, y in fr]
    else:                        # already vertical (90 degrees)
        return points_str
    return points_to_strings(fr)


MAX_POLY_DEGREE = 64
MAX_COEFF_BITS = 4096


def parse_minimal_polynomial(raw):
    """A contributor's exact.json "minimal_polynomial" (see CONTRIBUTING.md)
    as list[int], constant term first; ValueError says what is wrong with
    it. Integers may be written as digit strings, for coefficients too large
    for other tools' JSON parsers. Data only: the polynomial ingest hands to
    sympy is built from these validated integers, never parsed from
    contributor text."""
    if not isinstance(raw, list) or not 2 <= len(raw) <= MAX_POLY_DEGREE + 1:
        raise ValueError(f"must be a list of 2 to {MAX_POLY_DEGREE + 1} integer "
                         "coefficients, constant term first")
    coeffs = []
    for i, c in enumerate(raw):
        if isinstance(c, str) and re.fullmatch(r"-?\d{1,1300}", c):
            c = int(c)
        if not isinstance(c, int) or isinstance(c, bool):
            raise ValueError(f"coefficient {i} is not an integer")
        if c.bit_length() > MAX_COEFF_BITS:
            raise ValueError(f"coefficient {i} exceeds {MAX_COEFF_BITS} bits")
        coeffs.append(c)
    if coeffs[-1] == 0:
        raise ValueError("has a zero leading coefficient")
    return coeffs


def _external_exact_coeffs(path):
    """The validated polynomial from a submission's exact.json, or None."""
    try:
        return parse_minimal_polynomial(json.loads(path.read_text())["minimal_polynomial"])
    except (OSError, KeyError, TypeError, ValueError):
        return None


@functools.cache
def exact_constructions():
    """data/sources/exact/constructions.py — closed-form configurations kept
    as code next to the data they generate."""
    spec = importlib.util.spec_from_file_location(
        "constructions", SOURCES / "exact" / "constructions.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _text_lane(lane, tag, meta_name="meta.json"):
    """(points, meta, directory) for data/sources/<lane>/<tag>/, or None."""
    d = SOURCES / lane / tag
    if not (d / meta_name).exists():
        return None
    pts = parse_points_text((d / "coordinates.txt").read_text())
    return points_to_strings(pts), json.loads((d / meta_name).read_text()), d


def input_files(variant, n):
    """Every file gather_candidates(variant, n) can read."""
    tag = f"{variant}-n{n:02d}"
    files = [SOURCES / "spiralulam" / f"config_n{n:02d}.json",
             SOURCES / "exact" / "constructions.py"]
    for lane in ("external", "papers", "reconstructed"):
        files += sorted((SOURCES / lane / tag).glob("*"))
    return [f for f in files if f.is_file()]


def gather_candidates(variant, n):
    """Yield candidate dicts: {points, kind, ref, note} plus lane-specific
    extras (credit, basis, delta_exact, exact_coeffs)."""
    tag = f"{variant}-n{n:02d}"

    sp = SOURCES / "spiralulam" / f"config_n{n:02d}.json"
    if variant == "square" and sp.exists():
        data = json.loads(sp.read_text())
        yield {
            "points": [[repr(float(x)), repr(float(y))] for x, y in data["points"]],
            "kind": "spiralulam",
            "ref": f"spiralulam/heilbronn config_n{n:02d}.json",
            "note": data.get("source"),
            "delta_exact": data.get("delta_exact"),
        }

    if lane := _text_lane("external", tag):
        pts, meta, d = lane
        yield {
            "points": pts,
            "kind": "external",
            "ref": meta["ref"],
            "note": meta.get("note"),
            "credit": meta.get("credit"),
            "exact_coeffs": _external_exact_coeffs(d / "exact.json"),
        }

    if lane := _text_lane("papers", tag):
        pts, meta, _ = lane
        yield {
            "points": pts,
            "kind": "paper",
            "ref": meta["ref"],
            "note": meta.get("note"),
        }

    if lane := _text_lane("reconstructed", tag, "provenance.json"):
        pts, prov, _ = lane
        yield {
            "points": pts,
            "kind": "reconstructed",
            "ref": prov.get("ref", "local reconstruction"),
            "note": prov.get("note"),
            "basis": prov.get("basis"),
        }

    c = exact_constructions().get(variant, n)
    if c is not None:
        yield {
            "points": c["points"],
            "kind": "exact-construction",
            "ref": c.get("ref", "data/sources/exact/constructions.py"),
            "note": c.get("note"),
        }


def sticky_candidate(prev):
    """The committed canonical row as a candidate of its own, carrying the
    provenance it was built from. None when the row has no coordinates."""
    if not prev or not prev.get("points") or not prev.get("coordinates_source"):
        return None
    src = prev["coordinates_source"]
    cand = {
        "points": prev["points"],
        "kind": src.get("kind"),
        "ref": src.get("ref"),
        "note": src.get("note"),
        "basis": src.get("basis"),
        "sticky": True,
    }
    found = (prev.get("credit") or {}).get("found") or {}
    if src.get("kind") == "external" and found.get("name"):
        cand["credit"] = found["name"] + (f", {found['date']}" if found.get("date") else "")
    poly = (prev.get("value") or {}).get("exact_poly")
    if poly and poly.get("which") == "coordinate-matched":
        cand["exact_poly_prev"] = poly
    return cand
