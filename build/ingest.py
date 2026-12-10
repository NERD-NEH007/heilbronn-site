"""Ingest: unify all vendored sources into canonical per-configuration JSONs.

For each (variant, n) the candidates from every source are exactly verified
(build/verify_exact.py, exact rationals) and the best value wins. The result is
written to data/canonical/{variant}/nNN.json and committed, so the rest of
the pipeline — and reviewers — see one schema and reviewable diffs.

Also prints the coverage audit: per row, the chosen source and how our exact
value relates to the value in the record ledger (data/curated/records.json:
the historical values, credits, symmetry labels and notes per entry).

An entry never regresses: the committed canonical row is itself a candidate,
so if a source directory is overwritten with a lower-valued configuration
(typically a submission verified against an older main and merged after a
better one landed in the same directory), the canonical keeps the higher
coordinates and their provenance, and the overwrite is reported as a
REGRESSION line on stderr. To lower an entry on purpose, delete its
data/canonical/ file and re-run.
"""

import contextlib
import functools
import io
import json
import re
import sys
from fractions import Fraction

from .cache import cached_map
from .config import CURATED, ROOT, VARIANTS, canonical_path, load_curated, ns
from .derive import detect_symmetry, symmetry_label
from .exact import coeffs_to_poly, finalize_exact
from .sources import (gather_candidates, input_files, orient_triangle_mirror,
                      sticky_candidate)
from .verify_exact import PI, verify

FRAMES = {"square": "unit-square", "triangle": "right", "convex": "free",
          "circle": "unit-disk"}

# A submitter credit is "Name" or "Name, [Month] YYYY".
_MONTHS = ("January|February|March|April|May|June|July|August|September|"
           "October|November|December")
_CREDIT_RE = re.compile(r"^(.+?),\s*((?:%s)\s+\d{4}|\d{4})$" % _MONTHS)


def normalized(variant, frac):
    """The normalized value as an exact rational where it is one; for the
    circle, the raw disk area / pi with pi to 100 digits (only ever compared
    against the ledger's few-digit decimals, so that is exact enough)."""
    return frac / PI if variant == "circle" else frac


def record_window(entry):
    """Return (low, high) exact bounds implied by the ledger's recorded value,
    or None if it has none. Truncated entries ("+", lower_bound) usually mean
    value in [d, d+ulp) but were sometimes roundings (square n=7: proven
    optimum .0838590… recorded as .08386+), so accept the union of both:
    [d - ulp/2, d + ulp). Values below that are genuinely BELOW the record,
    at or above the top genuinely IMPROVE on it."""
    d = entry["decimal"]
    if d is None:
        return None
    frac = Fraction(d)
    decimals = len(d.split(".")[1]) if "." in d else 0
    ulp = Fraction(1, 10 ** decimals) if decimals else Fraction(1)
    if entry["lower_bound"]:
        return (frac - ulp / 2, frac + ulp)
    return (frac - ulp / 2, frac + ulp / 2)


@functools.cache
def _context():
    """The curated data every entry needs, loaded once per process.

    records: the record ledger — per "variant/n", the value the credited
    record was announced with (decimal, lower_bound), the credit (found /
    proved / trivial), the exact form if known, the symmetry label and notes.
    """
    refdata = load_curated("references.json")
    return {
        "records": load_curated("records.json"),
        "overrides": load_curated("overrides.json"),
        "changelog": load_curated("changelog.json"),
        "refs_by_config": refdata.get("by_config", {}),
        "bib": refdata.get("bib", {}),
        # Optimality certified only numerically (a global solver run within
        # floating-point tolerances) is linked the same way as a proof, but
        # never called one.
        "proofs": {**refdata.get("numerical", {}), **refdata.get("proofs", {})},
    }


def _verified(variant, cand):
    if variant == "triangle":
        cand["points"] = orient_triangle_mirror(cand["points"])
    return verify(variant, [(Fraction(x), Fraction(y)) for x, y in cand["points"]])


def best_candidate(variant, n, prev):
    """(candidate, verify result) with the highest exact value among the
    sources and the committed canonical row `prev`, or None."""
    key = f"{variant}/{n}"
    best = None
    for cand in gather_candidates(variant, n):
        res = _verified(variant, cand)
        if not res["feasible"]:
            print(f"  WARN {key}: {cand['kind']} candidate infeasible, skipped",
                  file=sys.stderr)
            continue
        if best is None or res["_value"] > best[1]["_value"]:
            best = (cand, res)
    # Never regress (see module docstring): the committed row competes
    # too, and wins only strictly, so identical literals keep their
    # source-directory provenance.
    sticky = sticky_candidate(prev)
    if sticky is None:
        return best
    if variant == "triangle":
        sticky["points"] = orient_triangle_mirror(sticky["points"])
    if best is not None and sticky["points"] == best[0]["points"]:
        return best  # same literals, same exact value: never wins strictly
    res = _verified(variant, sticky)
    if res["feasible"] and (best is None or res["_value"] > best[1]["_value"]):
        path = canonical_path(variant, n)
        print(f"  REGRESSION {key}: sources now top out at "
              f"{best[1]['value'][:18] if best else 'nothing'} "
              f"but the committed canonical holds "
              f"{res['value'][:18]} ({sticky['kind']}: "
              f"{sticky['ref']}) — keeping the canonical coordinates; a "
              f"source directory was overwritten with a lower-valued "
              f"configuration. Delete {path.relative_to(ROOT)} to lower "
              f"this entry on purpose.", file=sys.stderr)
        best = (sticky, res)
    return best


def _relation(variant, entry, res):
    """How the exact value relates to the ledger's recorded one."""
    if res is None:
        return "GAP"
    if entry is None:
        return "NEW"
    window = record_window(entry)
    if window is None:
        return "OK"
    value = normalized(variant, res["_value"])
    if value < window[0]:
        return "BELOW"
    if value >= window[1]:
        return "IMPROVES"
    return "OK"


def ingest_entry(variant, n):
    """The canonical row for one (variant, n): (audit row, JSON text), or
    (None, None) when nothing is known at this n. The audit row is
    (key, relation, source kind, value)."""
    ctx = _context()
    key = f"{variant}/{n}"
    entry = ctx["records"].get(key)
    path = canonical_path(variant, n)
    prev = json.loads(path.read_text()) if path.exists() else None
    cand, res = best_candidate(variant, n, prev) or (None, None)
    if cand is None and entry is None:
        # Nothing known at this n (e.g. square n = 97): no row at all,
        # rather than a page claiming a record with no value.
        return None, None

    rel = _relation(variant, entry, res)
    proof = None
    if rid := ctx["proofs"].get(key):
        ref = ctx["bib"].get(rid, {})
        proof = {"id": rid, "title": ref.get("title"), "url": ref.get("url")}
    # A GAP row (ledger value, no coordinates) is still written, so its page
    # renders.
    doc = canonical_doc(variant, n, entry, cand, res, rel,
                        ctx["overrides"].get(key), ctx["changelog"].get(key),
                        ctx["refs_by_config"].get(key), proof)
    text = json.dumps(doc, indent=1, ensure_ascii=False) + "\n"
    if res is None:
        return (key, rel, "-", entry["decimal"]), text
    return (key, rel, cand["kind"], res["value"][:12]), text


def _ingest_job(job):
    """Worker entry point: (audit row, JSON text, captured stderr), so the
    parent can print warnings in entry order."""
    buf = io.StringIO()
    with contextlib.redirect_stderr(buf):
        row, text = ingest_entry(*job)
    return row, text, buf.getvalue()


def _inputs(job):
    """Everything ingest_entry reads for this entry: its source files, the
    curated data, and the committed row (which competes as a candidate)."""
    files = [*input_files(*job), canonical_path(*job), *sorted(CURATED.glob("*.json"))]
    return b"\0".join(f.name.encode() + b"\0" + f.read_bytes() for f in files if f.exists())


def ingest():
    work = [(variant, n) for variant in VARIANTS for n in ns(variant)]
    audit = []
    for job, (row, text, err) in zip(work, cached_map("ingest", _ingest_job, work, key=_inputs)):
        sys.stderr.write(err)
        path = canonical_path(*job)
        if text is None:
            path.unlink(missing_ok=True)
            continue
        audit.append(row)
        if not path.exists() or path.read_text() != text:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)

    print(f"{'row':<14}{'rel':<8}{'source':<16}value")
    counts = {}
    for key, rel, kind, val in audit:
        counts[rel] = counts.get(rel, 0) + 1
        if rel != "OK":
            print(f"{key:<14}{rel:<8}{kind:<16}{val}")
    print("audit:", ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    return audit


def canonical_doc(variant, n, entry, cand, res, page_relation, override, changelog,
                  refs, proof=None):
    trivial = bool(entry and entry.get("trivial"))
    found = entry.get("found") if entry else None
    proved = entry.get("proved") if entry else None
    numerical = entry.get("numerical") if entry else None
    # Status describes the VALUE only; coordinate provenance (including
    # reconstruction) is a separate fact carried by coordinates_source and
    # surfaced as its own tag, never as a competing status.
    # Trivial cases are proven (the credit keeps the trivial flag, and the
    # page comments "Trivial configuration." instead of a separate badge).
    # "numerical": a global solver certified optimality only within its
    # floating-point tolerances — strong evidence, but not a proof.
    if trivial or proved:
        status = "proven"
    elif numerical:
        status = "numerical"
    else:
        status = "record"

    doc = {
        "schema_version": 1,
        "variant": variant,
        "n": n,
        "frame": FRAMES[variant],
        "points": cand["points"] if cand else None,
        "value": {
            "decimal": res["value"] if res else None,
            "fraction": res["value_fraction"] if res else None,
            # circle: "1/pi" — fraction is the raw minimal area in the
            # unit-radius disk, the value is fraction / pi
            **({"scale": res["value_scale"]} if res and res.get("value_scale") else {}),
            "exact_text": entry["exact_text"] if entry else None,
            "exact_sympy": None,
            "minimal_polynomial": None,
            # GAP rows (a ledger value, no coordinates yet): the reported
            # value, so tables show it instead of nothing
            **({"reported": entry["decimal"]} if res is None and entry else {}),
        },
        "status": status,
        "credit": {
            "found": found,
            "proved": proved,
            "trivial": trivial,
            **({"numerical": numerical} if numerical else {}),
        },
        "proof": proof,
        "coordinates_source": ({
            "kind": cand["kind"],
            "ref": cand["ref"],
            "note": cand["note"],
            "basis": cand.get("basis"),
        } if cand else None),
        "coordinates_reconstructed": bool(cand and cand["kind"] == "reconstructed"),
        "symmetry": symmetry_record(variant, cand, entry, page_relation),
        "notes": entry["notes"] if entry else [],
        "changelog": changelog or [],
        "references": refs or [],
        "verify": res and {k: v for k, v in res.items() if k != "_value"},
    }
    # When an external submission's value improves on the recorded value (or
    # the ledger has no entry at all), the find belongs to the submitter
    # (meta.json credit), not to the holder of the superseded record. Only
    # then: within the record's window the ledger's credit is authoritative
    # (external submissions can also be exact realizations of someone else's
    # known record, e.g. square n=14). Corrections to credits go in
    # data/curated/records.json or overrides.json.
    if (cand and cand.get("kind") == "external" and cand.get("credit")
            and page_relation in ("IMPROVES", "NEW")):
        credit = cand["credit"].strip()
        m = _CREDIT_RE.match(credit)
        doc["credit"]["found"] = ({"name": m.group(1), "date": m.group(2)} if m
                                  else {"name": credit, "date": None})

    if cand and cand.get("delta_exact") and not doc["value"]["exact_text"]:
        doc["value"]["exact_text"] = cand["delta_exact"]
    if override:
        deep_update(doc, override)
    # A minimal polynomial submitted alongside external coordinates applies
    # only when the curated overrides carry no exact form of their own —
    # curation always wins. finalize_exact then validates it against the
    # coordinates (45 digits, rel 1e-9) and drops it loudly on mismatch.
    if (cand and cand.get("exact_coeffs") and res is not None
            and not doc["value"].get("exact_sympy")
            and not doc["value"].get("exact_poly")):
        doc["value"]["exact_poly"] = {
            "poly": coeffs_to_poly(cand["exact_coeffs"]),
            "near": float(res["_value"]),
            "which": "coordinate-matched",
            "note": "minimal polynomial submitted with the coordinates",
        }
    elif (cand and cand.get("exact_poly_prev") and res is not None
            and not doc["value"].get("exact_sympy")
            and not doc["value"].get("exact_poly")):
        # Carried over with a sticky canonical row whose exact.json is gone.
        doc["value"]["exact_poly"] = dict(cand["exact_poly_prev"])
    finalize_exact(doc, res)
    return doc


def symmetry_record(variant, cand, entry, page_relation):
    """The symmetry group detected from the stored coordinates, plus the
    ledger's own wording when it describes this configuration. A ledger
    label is dropped once the coordinates beat the ledger's record: it
    describes the superseded configuration (square n=20 was labelled 90°
    rotational after Fable 5.1's D2 record replaced Shanley's C4 one)."""
    reported = entry["symmetry"] if entry else None
    if page_relation in ("IMPROVES", "NEW"):
        reported = None
    if cand is None:
        return {"label": None, "reported": reported}
    pts = [(float(x), float(y)) for x, y in cand["points"]]
    sym = detect_symmetry(variant, pts)
    return {
        "group": sym["group"],
        "order": sym["order"],
        "approx": sym["approx"],
        "label": symmetry_label(sym, variant),
        "reported": reported,
    }

def deep_update(doc, patch):
    for k, v in patch.items():
        if isinstance(v, dict) and isinstance(doc.get(k), dict):
            deep_update(doc[k], v)
        else:
            doc[k] = v

