"""Content-addressed cache for the slow, deterministic build steps
(exact verification, symmetry analysis, social cards, compression), in
.cache/build/.

A product is keyed by its input and by everything that could change how the
input is turned into bytes: every source file of the build package, the
Python version, and the versions of the libraries that do the work. Editing
build code therefore starts from an empty cache; editing data, templates or
assets recomputes only what actually changed. HEILBRONN_CACHE=0 turns the
cache off.
"""

import hashlib
import os
import pathlib
import pickle
import sys
from importlib import metadata

from .config import CACHE
from .parallel import pmap

_used = set()
_MISS = object()


def _enabled():
    return os.environ.get("HEILBRONN_CACHE", "1") != "0"


def _salt():
    h = hashlib.sha256(sys.version.encode())
    for dist in ("Pillow", "Brotli", "sympy", "mpmath"):
        h.update(f"{dist}={metadata.version(dist)};".encode())
    for src in sorted(pathlib.Path(__file__).parent.glob("*.py")):
        h.update(src.name.encode() + b"\0" + src.read_bytes())
    return h.digest()


_SALT = _salt()


def _path(kind, payload):
    key = hashlib.sha256(_SALT + kind.encode() + b"\0" + payload).hexdigest()
    _used.add(key)
    return CACHE / key[:2] / key


def cached_map(kind, fn, items, *, key=repr, chunksize=1):
    """[fn(item) for item in items], served from the cache where possible,
    the rest computed across the worker pool. `kind` names the product;
    key(item) must determine fn(item) completely."""
    items = list(items)
    if not _enabled():
        return pmap(fn, items, chunksize)
    paths = []
    for item in items:
        k = key(item)
        paths.append(_path(kind, k if isinstance(k, bytes) else k.encode()))
    results = [pickle.loads(p.read_bytes()) if p.exists() else _MISS for p in paths]
    missing = [i for i, r in enumerate(results) if r is _MISS]
    for i, data in zip(missing, pmap(fn, [items[i] for i in missing], chunksize)):
        results[i] = data
        paths[i].parent.mkdir(parents=True, exist_ok=True)
        tmp = paths[i].with_suffix(".tmp")
        tmp.write_bytes(pickle.dumps(data))
        tmp.replace(paths[i])
    return results


def prune():
    """Drop every entry the current build did not ask for. Call after a
    complete build only."""
    if not CACHE.exists():
        return
    for p in CACHE.glob("*/*"):
        if p.name not in _used:
            p.unlink()
