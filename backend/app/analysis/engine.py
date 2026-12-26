"""Run every deterministic check. The same file always gives the same result."""
from __future__ import annotations

from . import completeness, consistency, facts as F, risk, schemes, tables


def analyse(doc: dict) -> dict:
    facts = F.gather(doc)
    tabs = tables.find(doc)
    complete = completeness.check(doc, facts, tabs)
    checks = consistency.check(doc, facts, tabs)
    scanned = {p["n"] for p in doc["pages"] if p["ocr"]}
    for c in checks:
        if c["status"] == "fail" and any(e["page"] in scanned for e in c["evidence"]):
            c["detail"] += " This page is a scan, so check that the figures were read correctly."
    text = "\n".join(p["text"] for p in doc["pages"])
    result = {
        "facts": facts,
        "cost_table": _public_table(tabs, facts),
        "completeness": complete,
        "consistency": checks,
        "risk": risk.assess(doc, facts, complete, checks),
        "schemes": schemes.match(facts, text),
        "pages": len(doc["pages"]),
        "ocr_pages": [p["n"] for p in doc["pages"] if p["ocr"]],
        "skipped_pages": doc["skipped_pages"],
    }
    result["outcome"] = outcome(result)
    return result


def _public_table(tabs, facts) -> dict | None:
    tabs = [t for t in tabs if t["total"]]
    if not tabs:
        return None
    want = facts["total_cost"]["crore"] if facts["total_cost"] else None
    best = min(tabs, key=lambda t: abs(tables.to_crore(t["total"]["value"], t["unit"]) - want)) if want else max(tabs, key=lambda t: len(t["items"]))
    return {"unit": best["unit"], "page": best["page"], **tables.check_sum(best),
            "items": [{"label": i["label"], "value": i["value"], "page": i["page"], "quote": i["quote"]} for i in best["items"]]}


def outcome(r: dict) -> dict:
    """A suggestion for the reviewer. It never says 'approve': that is a person's decision."""
    critical = [c for c in r["consistency"] if c["status"] == "fail" and c["severity"] == "critical"]
    major = [c for c in r["consistency"] if c["status"] == "fail" and c["severity"] == "major"]
    missing = [i for i in r["completeness"]["items"] if i["status"] == "missing" and i["weight"] == 3]
    partial = [i for i in r["completeness"]["items"] if i["status"] != "met" and i["group"] == "guideline"]
    reasons = [c["detail"] for c in critical + major] + [f"{i['title']}: not found." for i in missing]
    if critical or len(missing) >= 3:
        code, label = "return", "Return for correction"
    elif major or missing or len(partial) > 4:
        code, label = "clarify", "Ask for clarification"
    else:
        code, label = "ready", "Ready for detailed appraisal"
        reasons = ["No contradictions were found and the main guideline items are present."]
    return {"code": code, "label": label, "reasons": reasons[:6], "more": max(0, len(reasons) - 6)}
