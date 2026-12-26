"""Compare the project with each scheme's public criteria."""
from __future__ import annotations

import json
import re
from functools import lru_cache

from ..config import DATA
from .facts import show


@lru_cache
def library() -> dict:
    return json.loads((DATA / "schemes.json").read_text(encoding="utf-8"))


def match(facts: dict, text: str) -> list[dict]:
    cost = facts["total_cost"]["crore"] if facts["total_cost"] else None
    loc, sector = facts["location"], facts["sector"]
    out = []
    for s in library()["schemes"]:
        tests = []

        def test(name, ok, detail):
            tests.append({"name": name, "result": "unknown" if ok is None else "yes" if ok else "no", "detail": detail})

        if s["regions"] == "NE":
            test("Region", loc["in_north_east"], f"{loc['state']} is {'' if loc['in_north_east'] else 'not '}a North Eastern state" if loc["state"] else "No state was found")
        limited = s.get("conditional", {}).get(sector)
        if limited:
            test("Sector", None, limited)
        else:
            test("Sector", sector in s["sectors"] if sector else None, f"The project looks like {sector}" if sector else "The sector is unclear")
        if s["min_cr"] or s["max_cr"]:
            limits = f"{show(s['min_cr'])} to {show(s['max_cr'])}" if s["max_cr"] else f"at least {show(s['min_cr'])}"
            ok = None if cost is None else (cost >= (s["min_cr"] or 0) and cost <= (s["max_cr"] or 1e9))
            test("Project cost", ok, f"{show(cost)} against {limits}" if cost is not None else f"No cost was found. The limit is {limits}")
        if s.get("keywords"):
            hits = [k for k in s["keywords"] if re.search(rf"\b{re.escape(k)}", text, re.I)]
            test("Scope", bool(hits) or None, ("Mentions " + ", ".join(hits[:3])) if hits else "No mention of " + " or ".join(s["keywords"][:2]))
        results = [t["result"] for t in tests]
        fit = "no" if "no" in results else "possible" if "unknown" in results else "yes"
        out.append({k: s[k] for k in ("id", "name", "ministry", "funding", "period", "summary", "caveat", "sources")} | {"fit": fit, "tests": tests})
    return sorted(out, key=lambda s: ["yes", "possible", "no"].index(s["fit"]))
