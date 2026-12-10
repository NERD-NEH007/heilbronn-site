"""Process-pool map for the per-entry build stages. Every job is a pure
function of its input, and results come back in input order, so the build's
output does not depend on the number of workers."""

import atexit
import concurrent.futures
import functools
import multiprocessing
import os

def jobs():
    """Worker processes: HEILBRONN_JOBS, else the CPU count.
    HEILBRONN_JOBS=1 runs everything in the calling process."""
    try:
        return max(1, int(os.environ.get("HEILBRONN_JOBS", "")))
    except ValueError:
        return os.cpu_count() or 1


@functools.cache
def _pool():
    """One pool for the whole build: workers are spawned once and keep
    their imports between stages."""
    pool = concurrent.futures.ProcessPoolExecutor(
        jobs(), mp_context=multiprocessing.get_context("spawn"))
    atexit.register(pool.shutdown)
    return pool


def pmap(fn, items, chunksize=1):
    """list(map(fn, items)) across jobs() processes, in input order. fn must
    be a module-level function (spawned workers import it by name)."""
    items = list(items)
    if jobs() == 1 or len(items) < 2:
        return [fn(it) for it in items]
    return list(_pool().map(fn, items, chunksize=chunksize))
