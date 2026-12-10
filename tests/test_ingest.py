"""Ingest invariants: frame conversion and canonical output sanity."""

import json
import pathlib
from fractions import Fraction

from build.ingest import record_window

ROOT = pathlib.Path(__file__).resolve().parent.parent


def test_record_window_accepts_rounded_and_truncated():
    entry = {"decimal": "0.08386", "lower_bound": True}
    low, high = record_window(entry)
    proven = Fraction("0.08385900900751340663796674354476")
    assert low <= proven < high


def test_canonical_docs_exist_and_verify_fields_match():
    count = 0
    for f in (ROOT / "data" / "canonical").glob("*/n*.json"):
        doc = json.loads(f.read_text())
        assert doc["schema_version"] == 1
        if doc["points"] is not None:
            assert doc["verify"]["feasible"] is True
            assert doc["value"]["fraction"] == doc["verify"]["value_fraction"]
            count += 1
    assert count >= 70  # 99 rows minus the gaps
