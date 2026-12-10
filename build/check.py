"""Post-build check: every internal link and asset reference in the built
pages resolves to a file in dist/."""

import re
import urllib.parse

from .config import DIST, DIST_ROOT

_LINK = re.compile(r'''\s(?:href|src)="([^"]+)"''')


def broken_links():
    errors = []
    exists = {}  # most links repeat on every page
    for page in DIST.rglob("*.html"):
        for link in set(_LINK.findall(page.read_text())):
            u = urllib.parse.urlparse(link)
            if u.scheme in ("http", "https", "data") or link.startswith("#"):
                continue
            target = (DIST_ROOT / u.path.lstrip("/") if u.path.startswith("/")
                      else page.parent / u.path)
            if u.path.endswith("/"):
                target /= "index.html"
            if target not in exists:
                exists[target] = target.exists()
            if not exists[target]:
                errors.append(f"{page.relative_to(DIST_ROOT)}: broken link {link}")
    return errors
