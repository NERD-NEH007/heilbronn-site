"""Colors shared by everything the build draws: figures, charts, social
cards, icons. The stylesheet (assets/css/site.css) repeats the page tokens
and the categorical slots; tests/test_palette.py keeps the two in step."""

# Validated categorical palette (dataviz reference instance, fixed order),
# stepped separately for light and dark surfaces.
CATEGORICAL_LIGHT = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4", "#008300"]
CATEGORICAL_DARK = ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#008300"]

# Page tokens, as in site.css (:root and its dark-scheme override).
LIGHT = {"bg": "#fdfcfa", "fg": "#1c1c22", "muted": "#6a6a72",
         "line": "#e4e2dc", "accent": "#b33c1a"}
DARK = {"bg": "#16161a", "fg": "#e8e6e1", "muted": "#97959e",
        "line": "#2c2c33", "accent": "#ef7d54"}

# Figure inks: container outline and point fill.
OUTLINE_LIGHT, OUTLINE_DARK = "#a9a49b", "#4b4b54"
POINT_LIGHT = "#23232b"
