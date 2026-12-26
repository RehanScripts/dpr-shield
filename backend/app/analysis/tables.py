"""Find cost tables and check their arithmetic."""
from __future__ import annotations

import re

_NUM = re.compile(r"^(?:₹|Rs\.?)?\s*\(?(\d[\d,]*(?:\.\d+)?)\)?\s*(?:/-)?$", re.I)
_TOTAL = re.compile(r"\b(grand total|sub[- ]?total|total)\b", re.I)
_UNIT = re.compile(r"\b(crores?|cr|lakhs?|lacs?)\b", re.I)
_MONEYISH = re.compile(r"\b(cost|amount|rs|₹|crore|lakh|estimate|budget|outlay)\b|₹", re.I)


_HEADER = re.compile(r"\b(amount|rate|quantity|qty|particulars|description|item|component|head|unit cost)\b", re.I)


def _n(cell: str):
    m = _NUM.match(cell.strip())
    return float(m[1].replace(",", "")) if m else None


def find(doc: dict) -> list[dict]:
    """Cost tables. `total` is None when no total row follows. Rows without a trailing number may sit between items (wrapped text)."""
    tables, items, header, misses, sub = [], [], [], 0, []

    def reset(keep=True):
        nonlocal items, header, misses, sub
        if keep and len(items) >= 3:
            tables.append({"items": items, "subtotals": sub, "total": None, "page": items[0]["page"], "unit": _unit(header)})
        items, header, misses, sub = [], [], 0, []

    for page in doc["pages"]:
        for row in page["rows"]:
            cells = row["cells"]
            value = _n(cells[-1]) if len(cells) > 1 else None
            if value is None:
                if row["heading"] or (items and _HEADER.search(row["text"]) and len(cells) > 1):
                    reset()
                misses += 1
                if misses > 3 and items:
                    reset()
                header = (header + [row["text"]])[-5:] if not items else header
                continue
            misses = 0
            label = " ".join(c for c in cells[:-1] if _n(c) is None).strip()
            if not label:
                continue
            if items and re.match(r"1[.)]?$", cells[0]) and re.match(r"\d", items[-1]["cells0"]):
                reset()
            nums = [x for x in map(_n, cells) if x is not None]
            entry = {"label": re.sub(r"^\d+[.)]?\s+", "", label), "value": value, "nums": nums,
                     "page": page["n"], "quote": row["text"][:300], "cells0": cells[0]}
            if _TOTAL.search(label) and len(items) >= 2:
                head = " ".join(header)
                if re.search(r"sub", _TOTAL.search(label)[0], re.I):
                    sub.append({**entry, "from": len(items)})
                    continue
                if _MONEYISH.search(head + " " + label + " " + " ".join(i["label"] for i in items)):
                    tables.append({"items": items, "subtotals": sub, "total": entry, "page": items[0]["page"], "unit": _unit([label] + header)})
                reset(keep=False)
            else:
                items.append(entry)
    reset()
    return tables


def _unit(lines: list[str]) -> str | None:
    """The unit nearest the table wins, so read upwards from the header row."""
    for line in reversed(lines):
        found = _UNIT.findall(line)
        if found:
            return "crore" if found[-1].lower().startswith("cr") else "lakh"
    return None


def to_crore(value: float, unit: str | None) -> float:
    return value if unit == "crore" else value / 100 if unit == "lakh" else value / 1e7


def check_sum(table: dict) -> dict:
    """Compare the printed total with the sum of the rows above it."""
    got = sum(i["value"] for i in table["items"])
    subs = sum(s["value"] for s in table["subtotals"])
    want = table["total"]["value"]
    tol = max(0.02, 0.002 * want)
    # A table may add its last items (GST, contingency) to a subtotal; summing all items covers that too.
    ok = abs(got - want) <= tol or (table["subtotals"] and abs(subs - want) <= tol)
    return {"ok": ok, "sum": round(got, 2), "printed": want, "difference": round(want - got, 2)}


def check_products(table: dict) -> list[dict]:
    """Quantity x rate = amount, only where most rows of the table follow that pattern."""
    rows = [i for i in table["items"] if len(i["nums"]) >= 3]
    if len(rows) < 3:
        return []
    good, bad = [], []
    for i in rows:
        qty, rate, amount = i["nums"][-3:]
        # Rates are often in rupees while amounts are in lakh or crore.
        ok = any(abs(qty * rate / k - amount) <= max(0.02, 0.006 * amount) for k in (1, 1e5, 1e7, 100))
        (good if ok else bad).append(i)
    if len(good) < 0.6 * len(rows):
        return []
    scale = next(k for k in (1, 1e5, 1e7, 100)
                 if abs(good[0]["nums"][-3] * good[0]["nums"][-2] / k - good[0]["nums"][-1]) <= max(0.02, 0.006 * good[0]["nums"][-1]))
    return [{**i, "expected": round(i["nums"][-3] * i["nums"][-2] / scale, 2)} for i in bad]
