"""Answer comparison used by the evaluation harness.

Results arrive in the JSON form produced by the sandbox (scalars, lists, dicts,
``__series__`` and ``__dataframe__`` markers). ``normalize`` maps these onto
scalars / lists / dicts, then ``answers_match`` compares them with tolerance.
"""
from __future__ import annotations

import math

REL_TOL = 1e-3
ABS_TOL = 0.011  # tolerates rounding to 2 decimals


def key_norm(k) -> str:
    if isinstance(k, float) and k.is_integer():
        k = int(k)
    s = str(k).strip().casefold()
    try:
        f = float(s)
        if f.is_integer():
            return str(int(f))
    except ValueError:
        pass
    return s


def normalize(v):
    if isinstance(v, dict) and v.get("__series__"):
        return {key_norm(i): normalize(x) for i, x in zip(v["index"], v["values"])}
    if isinstance(v, dict) and v.get("__dataframe__"):
        cols, rows = v["columns"], v["rows"]
        if len(cols) == 2:
            return {key_norm(r[0]): normalize(r[1]) for r in rows}
        if len(cols) == 1:
            return [normalize(r[0]) for r in rows]
        return [[normalize(x) for x in r] for r in rows]
    if isinstance(v, dict):
        return {key_norm(k): normalize(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        items = [normalize(x) for x in v]
        return items[0] if len(items) == 1 and not isinstance(items[0], (list, dict)) else items
    return v


def _scalar_eq(a, b) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return math.isclose(a, b, rel_tol=REL_TOL, abs_tol=ABS_TOL)
    if isinstance(a, (int, float)) and isinstance(b, str):
        try:
            return _scalar_eq(a, float(b.replace(",", "").strip().rstrip("%")))
        except ValueError:
            return False
    if isinstance(b, (int, float)) and isinstance(a, str):
        return _scalar_eq(b, a)
    return str(a).strip().casefold() == str(b).strip().casefold()


def _eq(t, p, ordered: bool) -> bool:
    if isinstance(t, dict):
        if not isinstance(p, dict) or set(t) != set(p):
            return False
        return all(_eq(t[k], p[k], ordered) for k in t)
    if isinstance(t, list):
        if not isinstance(p, list):
            p = [p]
        if len(t) != len(p):
            return False
        if ordered:
            return all(_eq(a, b, ordered) for a, b in zip(t, p))
        remaining = list(p)
        for a in t:
            for i, b in enumerate(remaining):
                if _eq(a, b, ordered):
                    del remaining[i]
                    break
            else:
                return False
        return True
    if isinstance(p, (dict, list)):
        if isinstance(p, list) and len(p) == 1:
            return _eq(t, p[0], ordered)
        if isinstance(p, dict) and len(p) == 1:
            return _eq(t, next(iter(p.values())), ordered)
        return False
    return _scalar_eq(t, p)


def answers_match(truth, pred, ordered: bool = False) -> bool:
    if pred is None:
        return False
    return _eq(normalize(truth), normalize(pred), ordered)
