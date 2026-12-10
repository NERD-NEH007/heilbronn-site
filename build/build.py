"""Build orchestrator: ingest → render → compress → check.

ingest    data/sources + data/curated  ->  data/canonical (committed)
render    data/canonical               ->  dist/ (pages, figures, downloads)
compress  .gz and .br next to every text file in dist/
check     internal links in dist/ resolve
"""

import sys
import time

from .config import DIST_ROOT

STAGES = ("ingest", "render", "compress", "check")


def run(stages=None):
    t0 = time.time()
    stages = stages or STAGES

    if "ingest" in stages:
        from .ingest import ingest
        ingest()

    if "render" in stages:
        from .pages import render
        render()

    if "compress" in stages:
        from .compress import compress_all
        print(f"precompressed {compress_all()} files (.gz + .br)")

    if "check" in stages:
        from .check import broken_links
        errors = broken_links()
        for e in errors:
            print("CHECK:", e, file=sys.stderr)
        if errors:
            sys.exit(f"{len(errors)} check failure(s)")

    if set(stages) >= {"render", "compress"}:
        from .cache import prune
        prune()

    print(f"build ok in {time.time() - t0:.1f}s -> {DIST_ROOT}")
