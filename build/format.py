"""How numbers are written on the site."""

import re

_SUPERSCRIPT = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")


def coord(v):
    """An SVG coordinate: two decimals, trailing zeros dropped."""
    return f"{v:.2f}".rstrip("0").rstrip(".")


def pretty_poly(p):
    """152*x**3 + 12*x**2 - 14*x + 1  ->  152x³ + 12x² − 14x + 1"""
    if not p:
        return None
    s = p.replace("**", "^").replace("*", "")
    s = re.sub(r"\^(\d+)", lambda m: m.group(1).translate(_SUPERSCRIPT), s)
    return s.replace("-", "−")


def best_decimal(doc):
    """Exact closed form if known, else the coordinates' exact value, else
    (rows without coordinates) the value the ledger reports."""
    v = doc["value"]
    return v.get("exact_decimal") or v.get("decimal") or v.get("reported")


def short_value(doc, digits=8):
    """The value cut to `digits` decimals, or "?" when there is none."""
    d = best_decimal(doc)
    return "?" if d is None else d[: digits + 2]


def card_value(doc):
    """Value for a preview card: 8 decimals, with an ellipsis when cut."""
    full = best_decimal(doc).rstrip("0")
    short = short_value(doc)
    return short if len(full) <= len(short) else short + "…"


def fixed8(doc):
    """Uniform 8-decimal rendering for the values table (truncated, which
    keeps every entry a valid lower bound)."""
    d = best_decimal(doc)
    if d is None:
        return None
    head, _, tail = d.partition(".")
    return f"{head}.{(tail + '00000000')[:8]}"


def ellipsized(dec, limit=18):
    """Decimal for display: exact terminating decimals lose their trailing
    zeros ("0.5", not "0.5000000000000000…"); everything else truncates to
    `limit` characters with an ellipsis."""
    if dec is None:
        return None
    stripped = dec.rstrip("0").removesuffix(".")
    if len(stripped) <= limit and stripped != dec:
        return stripped
    return (dec[:limit] + "…") if len(dec) > limit else dec


def truncated(dec, limit):
    """`limit` characters and an ellipsis, when there are more."""
    return dec[:limit] + "…" if dec and len(dec) > limit else dec
