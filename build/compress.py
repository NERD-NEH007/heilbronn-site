"""Emit .gz and .br siblings for every text asset in dist, so Caddy's
`file_server precompressed` serves compressed bytes with zero CPU."""

import gzip

import brotli

from .cache import cached_map
from .config import DIST_ROOT

TEXT_SUFFIXES = {".html", ".css", ".js", ".svg", ".json", ".txt", ".csv", ".xml"}


def _pack(data):
    """(.gz, .br) of one file. No gzip timestamp: same input, same bytes."""
    return gzip.compress(data, 9, mtime=0), brotli.compress(data, quality=11)


def compress_all():
    files = sorted(f for f in DIST_ROOT.rglob("*")
                   if f.is_file() and f.suffix in TEXT_SUFFIXES)
    contents = [f.read_bytes() for f in files]
    for f, (gz, br) in zip(files, cached_map("pack", _pack, contents, key=bytes, chunksize=16)):
        f.with_name(f.name + ".gz").write_bytes(gz)
        f.with_name(f.name + ".br").write_bytes(br)
    return len(files)
