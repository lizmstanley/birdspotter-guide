"""Deterministic name normalization for bird taxonomy lookup."""

from __future__ import annotations

import re

_POSSESSIVE_AFTER_S = re.compile(r"s['\u2019]s\b")


def normalize_name(name: str) -> str:
    """Fold case, possessives, hyphens, and punctuation to letters only.

    @param name: raw common, historical, or scientific bird name.
    @returns normalized lowercase letter-only lookup key.
    """
    folded = _POSSESSIVE_AFTER_S.sub("s", name.casefold())
    return "".join(ch for ch in folded if ch.isalpha())
