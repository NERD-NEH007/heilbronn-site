"""The circle variant: unit-radius disk, exact x² + y² ≤ 1 feasibility, value
= raw minimal area / π. The exact rational stays the raw area (value_scale
"1/pi"), so comparisons between circle configurations remain exact."""

import math
from fractions import Fraction

from build.derive import detect_symmetry
from build.sources import exact_constructions
from build.verify_exact import PI, verify

constructions = exact_constructions()


def pts(c):
    return [(Fraction(x), Fraction(y)) for x, y in c["points"]]


def test_pi_constant():
    assert abs(float(PI) - math.pi) < 1e-15
    assert str(PI.numerator).startswith("31415926535897932384626433832795028841971")


def test_boundary_exact():
    inside = [(Fraction(1), Fraction(0)), (Fraction("0.6"), Fraction("0.8")),
              (Fraction(0), Fraction(-1))]
    assert verify("circle", inside)["feasible"]
    outside = inside[:2] + [(Fraction("0.6"), Fraction("-0.8000000000000000000001"))]
    res = verify("circle", outside)
    assert not res["feasible"]
    assert "x^2 + y^2" in res["violations"][0]


def test_value_is_raw_area_over_pi():
    res = verify("circle", pts(constructions.get("circle", 6)))
    assert res["value_scale"] == "1/pi"
    # raw area of three consecutive hexagon vertices is √3/4
    assert abs(float(res["_value"]) - math.sqrt(3) / 4) < 1e-15
    assert res["value"].startswith("0.13783222385544801")  # √3/(4π)
    assert res["num_min_ties"] == 6


def test_other_variants_have_no_scale_key():
    res = verify("square", [(Fraction(0), Fraction(0)), (Fraction(1), Fraction(0)),
                            (Fraction(0), Fraction(1))])
    assert "value_scale" not in res


def test_constructions_hit_closed_forms():
    expect = {
        3: 3 * math.sqrt(3) / (4 * math.pi),
        4: 1 / math.pi,
        7: 2 * math.sin(math.pi / 7) ** 2 * math.sin(2 * math.pi / 7) / math.pi,
        8: math.sin(math.pi / 7) / (2 * math.pi),
        10: 2 * math.sin(math.pi / 9) ** 2 * math.sin(2 * math.pi / 9) / math.pi,
    }
    for n, v in expect.items():
        res = verify("circle", pts(constructions.get("circle", n)))
        assert res["feasible"], n
        assert abs(float(res["value"]) / v - 1) < 1e-14, n


def test_heptagon_plus_center_is_d7():
    p = [(float(x), float(y)) for x, y in pts(constructions.get("circle", 8))]
    sym = detect_symmetry("circle", p)
    assert sym["group"] == "D7"
    assert sym["rotation"]["center"] == (0.0, 0.0)


def test_off_center_polygon_is_not_symmetric_in_circle():
    # A regular pentagon shifted off the disk's center keeps its own D5 but
    # not within the container's symmetry group about the origin.
    p = [(0.5 * math.cos(2 * math.pi * k / 5) + 0.2, 0.5 * math.sin(2 * math.pi * k / 5))
         for k in range(5)]
    assert detect_symmetry("circle", p, tol=1e-6)["group"] in ("C1", "D1")
