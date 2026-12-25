"""All checks. Each one takes an Evidence object and returns Check values, nothing else."""

from __future__ import annotations

from ..model import GROUPS, Check, Evidence
from . import docs, market, sample, stats, structure

_ORDER = {"error": 0, "warning": 1, "not_checked": 2, "pass": 3}


def run_checks(ev: Evidence) -> list[Check]:
    found = [c for module in (structure, stats, sample, market, docs) for c in module.run(ev)]
    return sorted(found, key=lambda c: (GROUPS.index(c.group), _ORDER[c.status]))
