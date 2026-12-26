"""Regex helper: '[^.]' should mean 'within a sentence', so let it cross decimals such as 2.5 and Rs. 15."""
from __future__ import annotations

import re
from functools import lru_cache


@lru_cache(maxsize=None)
def rx(pattern: str) -> re.Pattern:
    return re.compile(pattern.replace("[^.]", r"(?:[^.]|\.(?=\d)|(?<=Rs)\.)"), re.I)
