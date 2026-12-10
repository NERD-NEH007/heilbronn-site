"""Structured SVG figures. One SVG per configuration, used inline on the
per-n page (where viewer.js enhances it) and standalone as figure.svg /
thumbnails — so all styling lives in a <style> block inside the SVG itself,
including the dark-mode variants (prefers-color-scheme applies to SVG loaded
via <img> too). Site CSS never needs to reach inside.

Layer structure the viewer depends on:
    g.domain    — container outline (a <circle> for the circle variant,
                  a <polygon> otherwise)
    g.mintris   — <polygon class="mintri cc-K" data-tri="i,j,k" data-cc="K">
    g.points    — <circle data-idx="i">
    g.sym       — display:none; symmetry axes (line.sym-axis) + rotation marker

Congruence classes are color-coded only when there are at most MAX_CC of
them (validated categorical palette, fixed slot order); beyond that — or
when there is no congruence structure at all — every minimal triangle gets
the single neutral series color, which reads far better than a cycled
rainbow.
"""

import math

from . import palette
from .derive import SQ3
from .format import coord as _fmt
from .verify_exact import convex_hull

SIZE = 1000
PAD = 40

MAX_CC = len(palette.CATEGORICAL_LIGHT)


def single_color(classes):
    """True when the minimal triangles are drawn in one color: too many
    congruence classes for the palette, or no two triangles congruent."""
    return len(classes) > MAX_CC or all(len(c["triangles"]) == 1 for c in classes)


def _style(class_count):
    def slots(colors):
        return "".join(f".cc-{i}{{fill:{c};stroke:{c}}}"
                       for i, c in enumerate(colors[:class_count]))
    light, dark = palette.LIGHT, palette.DARK
    free_light, free_dark = palette.CATEGORICAL_LIGHT[1], palette.CATEGORICAL_DARK[1]
    return (
        "<style>"
        f".domain{{fill:none;stroke:{palette.OUTLINE_LIGHT};stroke-width:2.5}}"
        ".mintri{fill-opacity:.3;stroke-width:2;stroke-linejoin:round}"
        f".points circle{{fill:{palette.POINT_LIGHT};stroke:{light['bg']};stroke-width:2.5}}"
        f".points circle.orbit-hl{{stroke:{light['accent']};stroke-width:4}}"
        f".points circle.free{{fill:{free_light}}}"
        f".traces polyline{{fill:none;stroke:{free_light};stroke-width:2.5;"
        "stroke-dasharray:3 8;opacity:.9}"
        ".sym{display:none}"
        f".sym line{{stroke:{light['accent']};stroke-width:2;stroke-dasharray:10 8}}"
        f".sym circle{{fill:none;stroke:{light['accent']};stroke-width:2}}"
        + slots(palette.CATEGORICAL_LIGHT) +
        "@media(prefers-color-scheme:dark){"
        f".domain{{stroke:{palette.OUTLINE_DARK}}}"
        f".points circle{{fill:{dark['fg']};stroke:{dark['bg']}}}"
        f".points circle.orbit-hl{{stroke:{dark['accent']}}}"
        f".points circle.free{{fill:{free_dark}}}"
        f".traces polyline{{stroke:{free_dark}}}"
        f".sym line,.sym circle{{stroke:{dark['accent']}}}"
        + slots(palette.CATEGORICAL_DARK) +
        "}"
        "</style>"
    )


def _square_tf():
    s = SIZE - 2 * PAD
    return lambda x, y: (PAD + x * s, SIZE - PAD - y * s)


def _equilateral_tf():
    # Equilateral frame (0,0),(1,0),(1/2,√3/2) -> canvas, centered vertically.
    s = SIZE - 2 * PAD
    oy = (SIZE - s * SQ3 / 2) / 2
    return lambda ex, ey: (PAD + ex * s, SIZE - oy - ey * s)


def _triangle_tf():
    # Right frame -> equilateral display frame -> canvas.
    eq = _equilateral_tf()
    return lambda x, y: eq(x + y / 2, y * SQ3 / 2)


def _circle_tf():
    # Unit-radius disk centered at the origin -> canvas.
    s = (SIZE - 2 * PAD) / 2
    c = SIZE / 2
    return lambda x, y: (c + x * s, c - y * s)


def _convex_tf(points):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    w = max(xs) - min(xs) or 1.0
    h = max(ys) - min(ys) or 1.0
    s = (SIZE - 2 * PAD) / max(w, h)
    ox = (SIZE - w * s) / 2 - min(xs) * s
    oy = (SIZE - h * s) / 2
    ymax = max(ys)
    return lambda x, y: (ox + x * s, oy + (ymax - y) * s)


def transform_for(variant, points):
    if variant == "square":
        return _square_tf()
    if variant == "triangle":
        return _triangle_tf()
    if variant == "circle":
        return _circle_tf()
    return _convex_tf(points)


def _poly(pts, **attrs):
    p = " ".join(f"{_fmt(x)},{_fmt(y)}" for x, y in pts)
    a = "".join(f' {k.replace("_", "-")}="{v}"' for k, v in attrs.items())
    return f'<polygon points="{p}"{a}/>'


def domain_outline(variant, points, tf):
    if variant == "circle":
        cx, cy = tf(0, 0)
        r = tf(1, 0)[0] - cx
        return (f'<circle class="outline" cx="{_fmt(cx)}" cy="{_fmt(cy)}" '
                f'r="{_fmt(r)}"/>')
    if variant == "square":
        corners = [(0, 0), (1, 0), (1, 1), (0, 1)]
    elif variant == "triangle":
        corners = [(0, 0), (1, 0), (0, 1)]  # maps to the equilateral outline
    else:
        corners = convex_hull([(float(x), float(y)) for x, y in points])
    return _poly([tf(x, y) for x, y in corners], **{"class": "outline"})


def family_svg(variant, points_str, derived, fam, svg_id="famfig"):
    """Second figure for entries with a proven family: the stored member plus
    dashed traces of each moving point across the family. Returns
    (svg, payload) where payload carries canvas-space samples for family.js.
    """
    pts = [(float(x), float(y)) for x, y in points_str]
    sample_pts = [[(float(x), float(y)) for x, y in s] for s in fam["samples"]]
    if variant == "convex":
        allpts = [p for s in sample_pts for p in s] + pts
        tf = _convex_tf(allpts)
    else:
        tf = transform_for(variant, pts)

    # 3 decimals: at 1e-2 the coordinate quantization perturbs tie areas by
    # ~1e-4 relative — the same order as the display tie tolerance, making
    # persistent ties flicker while scrubbing.
    canvas_samples = [[[round(c, 3) for c in tf(x, y)] for (x, y) in s]
                      for s in sample_pts]

    hull_order = None
    if variant == "convex":
        hull = convex_hull(pts)
        lookup = {(x, y): i for i, (x, y) in enumerate(pts)}
        hull_order = [lookup[tuple(h)] for h in hull]
        domain = _poly([tf(x, y) for x, y in hull], **{"class": "outline"})
    else:
        domain = domain_outline(variant, points_str, tf)

    mintris = []
    for t in derived["ties"]:
        tri = [tf(*pts[i]) for i in t]
        mintris.append(_poly(tri, **{"class": "mintri cc-0",
                                     "data_tri": ",".join(map(str, t))}))

    traces = []
    for i in fam["moving"]:
        path = " ".join(f"{x:.2f},{y:.2f}"
                        for s in canvas_samples for x, y in [s[i]])
        traces.append(f'<polyline points="{path}"/>')

    circles = []
    for i, (x, y) in enumerate(pts):
        cx, cy = tf(x, y)
        free = " free" if i in fam["moving"] else ""
        circles.append(f'<circle class="pt{free}" data-idx="{i}" '
                       f'cx="{_fmt(cx)}" cy="{_fmt(cy)}" r="7"/>')

    payload = {
        "samples": canvas_samples,
        "moving": fam["moving"],
        "hull": hull_order,
        "param": fam["param"],
        "tieTol": 1e-3,
    }
    svg = (
        f'<svg id="{svg_id}" xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {SIZE} {SIZE}" role="img" class="single" '
        f'aria-label="family of optimal configurations, {variant} n = {len(pts)}">'
        + _style(1)
        + f'<g class="domain">{domain}</g>'
        f'<g class="mintris">{"".join(mintris)}</g>'
        f'<g class="traces">{"".join(traces)}</g>'
        f'<g class="points">{"".join(circles)}</g>'
        f'</svg>'
    )
    return svg, payload


def _tesseract_cc(ties):
    """For square n=16: color min triangles by parallelogram group.
    cc-0 (blue) = axis-aligned tesseract faces, cc-1 (orange) = diagonal, cc-2 (green) = stray.
    Indices are in the canonical file ordering (matched via coordinate lookup)."""
    AXIS = [{0,2,6,10},{0,4,7,15},{2,9,11,12},{4,8,12,14},
            {3,8,10,13},{1,5,6,14},{5,9,13,15},{1,3,7,11}]
    DIAG = [{0,10,12,14},{4,5,8,9},{6,7,12,13},{7,8,10,15},{6,9,11,14},{1,11,13,15}]
    cc_of = {}
    for t in ties:
        s = set(t)
        if any(s.issubset(f) for f in AXIS):
            cc_of[t] = 0
        elif any(s.issubset(f) for f in DIAG):
            cc_of[t] = 1
        else:
            cc_of[t] = 2
    return cc_of


def figure_svg(variant, points_str, derived, svg_id="fig"):
    pts = [(float(x), float(y)) for x, y in points_str]
    tf = transform_for(variant, pts)

    classes = derived["classes"]
    single = single_color(classes)
    if variant == "square" and len(pts) == 16:
        # The tesseract shadow is colored by parallelogram group instead.
        cc_of = _tesseract_cc(derived["ties"])
        single = False
        class_count = 3
    elif single:
        cc_of = dict.fromkeys(derived["ties"], 0)
        class_count = 1
    else:
        cc_of = {t: ci for ci, cls in enumerate(classes) for t in cls["triangles"]}
        class_count = len(classes)

    mintris = []
    for t in derived["ties"]:
        ci = cc_of[t]
        tri = [tf(*pts[i]) for i in t]
        mintris.append(_poly(tri, **{
            "class": f"mintri cc-{ci}",
            "data_tri": ",".join(map(str, t)),
            "data_cc": str(ci),
        }))

    orbit_of = {}
    for oi, orbit in enumerate(derived.get("orbits", [])):
        for i in orbit:
            orbit_of[i] = oi
    circles = []
    for i, (x, y) in enumerate(pts):
        cx, cy = tf(x, y)
        circles.append(f'<circle data-idx="{i}" data-orbit="{orbit_of.get(i, i)}" '
                       f'cx="{_fmt(cx)}" cy="{_fmt(cy)}" r="7"/>')

    sym_elems = []
    sym = derived["symmetry"]
    # Triangle symmetry elements are reported in the equilateral frame.
    sym_tf = _equilateral_tf() if variant == "triangle" else tf
    if sym["rotation"]:
        cx, cy = sym_tf(*sym["rotation"]["center"])
        sym_elems.append(
            f'<circle class="sym-center" data-order="{sym["rotation"]["order"]}" '
            f'cx="{_fmt(cx)}" cy="{_fmt(cy)}" r="6"/>')
    half = SIZE * 0.75
    for ai, ax in enumerate(sym["axes"]):
        cx, cy = sym_tf(*ax["center"])
        # Canvas y is flipped, so the displayed axis angle is negated.
        dx, dy = math.cos(-ax["angle"]), math.sin(-ax["angle"])
        sym_elems.append(
            f'<line class="sym-axis" data-axis="{ai}" '
            f'x1="{_fmt(cx - dx * half)}" y1="{_fmt(cy - dy * half)}" '
            f'x2="{_fmt(cx + dx * half)}" y2="{_fmt(cy + dy * half)}"/>')

    return (
        f'<svg id="{svg_id}" xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {SIZE} {SIZE}" role="img" '
        f'aria-label="{variant} configuration, n = {len(pts)}"'
        + (' class="single">' if single else '>')
        + _style(class_count)
        + f'<g class="domain">{domain_outline(variant, points_str, tf)}</g>'
        f'<g class="mintris">{"".join(mintris)}</g>'
        f'<g class="sym">{"".join(sym_elems)}</g>'
        f'<g class="points">{"".join(circles)}</g>'
        f'</svg>'
    )
