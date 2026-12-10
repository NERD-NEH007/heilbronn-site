"""The stylesheet repeats colors that the build also draws with (figures,
charts, cards). Both must name the same values."""

import re

from build import palette
from build.config import ASSETS

CSS = (ASSETS / "css" / "site.css").read_text()
LIGHT_CSS, DARK_CSS = CSS.split("@media (prefers-color-scheme: dark)", 1)


def test_page_tokens_match():
    for tokens, css in ((palette.LIGHT, LIGHT_CSS), (palette.DARK, DARK_CSS)):
        for name, color in tokens.items():
            assert re.search(rf"--{name}: (#\w+);", css).group(1) == color, name


def test_categorical_slots_match():
    chips = re.findall(r"\.cc-(\d) \{ --chip: (#\w+); \}", CSS)
    n = len(palette.CATEGORICAL_LIGHT)
    assert [c for _, c in chips[:n]] == palette.CATEGORICAL_LIGHT
    assert [c for _, c in chips[n:]] == palette.CATEGORICAL_DARK
