"""Exact values: a curated closed form and/or minimal polynomial is
evaluated to 45 digits and checked against the value the coordinates
themselves imply. A form that disagrees is a data error and is dropped
loudly rather than displayed."""

import sys

import mpmath
import sympy

from .mathml import exact_to_mathml, poly_to_mathml


def coeffs_to_poly(coeffs):
    terms = []
    for i, c in enumerate(coeffs):
        if c == 0:
            continue
        if i == 0:
            terms.append(str(c))
        elif i == 1:
            terms.append(f"{c}*x")
        else:
            terms.append(f"{c}*x**{i}")
    return " + ".join(terms).replace("+ -", "- ")


def finalize_exact(doc, res):
    """Evaluate a curated exact value (closed form and/or minimal polynomial)
    to 45 digits, and validate it against the exact value implied by the
    coordinates. A curated form that disagrees with the coordinates is a
    data error: it is dropped loudly rather than displayed."""
    val = doc["value"]
    if not (val.get("exact_sympy") or val.get("exact_poly")):
        return
    mpmath.mp.dps = 60

    decs = {}
    if val.get("exact_sympy"):
        expr = sympy.sympify(val["exact_sympy"])
        decs["sympy"] = mpmath.mpf(str(sympy.N(expr, 55)))
    if val.get("exact_poly"):
        p = val["exact_poly"]
        poly = sympy.sympify(p["poly"])
        x = list(poly.free_symbols)[0]
        # Exact real-root isolation: every real root in an interval of
        # width <= 1e-30, take the one nearest "near", refine it to 1e-58.
        P = sympy.Poly(poly, x)
        near = sympy.Rational(p["near"])
        ivs = [iv for iv, _ in P.intervals(eps=sympy.Rational(1, 10 ** 30))]
        a, b = min(ivs, key=lambda iv: abs((iv[0] + iv[1]) / 2 - near))
        while b - a > sympy.Rational(1, 10 ** 58):
            a, b = P.refine_root(a, b, eps=sympy.Rational(1, 10 ** 58))
        root = (a + b) / 2
        decs["poly"] = mpmath.mpf(str(sympy.N(root, 55))) * p.get("scale", 1)
        if doc["variant"] == "circle":
            # circle polynomials describe pi*A, the raw minimal area in the
            # unit-radius disk (A itself is transcendental)
            decs["poly"] /= mpmath.pi

    vals = list(decs.values())
    if len(vals) == 2 and abs(vals[0] - vals[1]) > abs(vals[0]) * mpmath.mpf(10) ** -40:
        print(f"  WARN {doc['variant']}/{doc['n']}: exact_sympy and exact_poly disagree "
              f"({vals[0]} vs {vals[1]}) — dropping exact value", file=sys.stderr)
        val["exact_sympy"] = val["exact_poly"] = val.pop("exact_display", None) and None
        return
    exact = vals[0]

    if res is not None:
        coord = res["_value"]
        coord_mp = mpmath.mpf(coord.numerator) / mpmath.mpf(coord.denominator)
        if doc["variant"] == "circle":
            coord_mp /= mpmath.pi
        rel = abs(coord_mp / exact - 1)
        if rel > mpmath.mpf(10) ** -9:
            print(f"  WARN {doc['variant']}/{doc['n']}: curated exact value "
                  f"{mpmath.nstr(exact, 15)} does not match coordinates "
                  f"({mpmath.nstr(coord_mp, 15)}, rel {mpmath.nstr(rel, 3)}) — dropped",
                  file=sys.stderr)
            for k in ("exact_sympy", "exact_poly", "exact_display"):
                val.pop(k, None)
            return

    val["exact_decimal"] = mpmath.nstr(exact, 45, strip_zeros=False)
    if val.get("exact_poly"):
        val["minimal_polynomial"] = val["exact_poly"]["poly"]

    # Presentation MathML, built from the curated display string so the
    # rendered form is exactly what a human would write — and re-evaluated
    # numerically so the pretty output is provably the same number.
    if val.get("exact_display"):
        try:
            mml, parsed_value = exact_to_mathml(val["exact_display"])
            if abs(parsed_value / float(exact) - 1) > 1e-12:
                raise ValueError(f"display form evaluates to {parsed_value}, "
                                 f"exact is {mpmath.nstr(exact, 15)}")
            val["exact_mathml"] = mml
        except Exception as exc:
            print(f"  WARN {doc['variant']}/{doc['n']}: exact_display not "
                  f"renderable as MathML ({exc}) — falling back to text",
                  file=sys.stderr)
    if val.get("minimal_polynomial"):
        try:
            val["poly_mathml"] = poly_to_mathml(val["minimal_polynomial"])
        except Exception as exc:
            print(f"  WARN {doc['variant']}/{doc['n']}: polynomial not "
                  f"renderable as MathML ({exc})", file=sys.stderr)
