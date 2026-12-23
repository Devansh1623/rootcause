"""Is the agent's result the same as the correct one?

The agent may name or order columns differently and may add extra ones. So each
column of the correct result must match some column of the agent's, row by row.
"""
import math
import numbers
import re
from datetime import date
from itertools import permutations

import pandas as pd

NUMBER = re.compile(r"-?\d+(\.\d+)?")


def normalise(value):
    if isinstance(value, str):
        text = value.strip().lower()
        return float(text) if NUMBER.fullmatch(text) else text  # "16" is the number 16
    if value is None or pd.isna(value):
        return None
    if isinstance(value, date):  # also covers timestamps
        first_of_month = value.day == 1 and getattr(value, "hour", 0) == 0
        return value.strftime("%Y-%m" if first_of_month else "%Y-%m-%d")
    if isinstance(value, numbers.Number):
        return float(value)
    return str(value)


def same(expected, got) -> bool:
    if not (isinstance(expected, float) and isinstance(got, float)):
        return expected == got
    if math.isclose(expected, got, rel_tol=1e-9, abs_tol=1e-6):
        return True
    # The agent may round: 4.09 for 4.0864, or 981051 for 981051.06.
    places = [1, 2, 3, 4] + ([0] if abs(expected) >= 100 else [])
    return any(math.isclose(round(expected, p), got, rel_tol=0, abs_tol=1e-9) for p in places)


def _sort_key(row):
    return [(0, v, "") if isinstance(v, float) else (1, 0.0, str(v)) for v in row]


def results_match(expected: pd.DataFrame, got: pd.DataFrame, ordered: bool = False) -> bool:
    if len(expected) != len(got) or got.shape[1] < expected.shape[1]:
        return False
    want = [[normalise(v) for v in row] for row in expected.itertuples(index=False)]
    if not ordered:
        want = sorted(want, key=_sort_key)
    for columns in permutations(range(got.shape[1]), expected.shape[1]):
        rows = [[normalise(got.iat[r, c]) for c in columns] for r in range(len(got))]
        if not ordered:
            rows = sorted(rows, key=_sort_key)
        if all(same(a, b) for left, right in zip(want, rows) for a, b in zip(left, right)):
            return True
    return False
