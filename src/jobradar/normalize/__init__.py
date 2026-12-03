"""Normalization: RawJob (as a source sees it) -> Job (uniform fields).

The implementation lives in `job.py`; it is imported lazily because `dedup` uses
`normalize.text` and `normalize.job` uses `dedup`.
"""

from __future__ import annotations


def normalize(raw):
    from .job import normalize as _normalize

    return _normalize(raw)


__all__ = ["normalize"]
