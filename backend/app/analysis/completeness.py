"""Check the document against the DPR checklist. Every 'met' carries a page and a quote."""
from __future__ import annotations

import json
import re
from functools import lru_cache

from ..config import DATA
from .rx import rx

_PENDING = re.compile(
    r"\b(yet to be|not (?:yet )?(?:been )?(?:obtained|available|received|completed|acquired|applied|identified|finali[sz]ed)|pending|awaited|under process|in process|"
    r"will be (?:obtained|acquired|applied|submitted|attached|identified|sought)|to be (?:obtained|acquired|submitted|identified|finali[sz]ed|sought)|"
    r"has applied|applied for|requires? (?:the )?(?:diversion|acquisition)|delays? in)\b", re.I)
_ABSENT = re.compile(r"\b(no|without|not)\s+(?:\w+\s+){0,3}?(provision|plan|evaluation|schedule|arrangement|details?|mechanism|indicators?)\b", re.I)


@lru_cache
def checklist() -> dict:
    data = json.loads((DATA / "checklist.json").read_text(encoding="utf-8"))
    for item in data["items"]:
        item["_mention"] = [rx(p) for p in item["mention"]]
        item["_met"] = [rx(p) for p in item["met"]]
    return data


def check(doc: dict, facts: dict, tables: list[dict]) -> dict:
    sents = [(p["n"], s) for p in doc["pages"] for s in p["sentences"]]
    headings = {h["text"] for h in doc["headings"]}
    results = []
    for item in checklist()["items"]:
        status, ev, note = _special(item, facts, tables) if item.get("special") else (None, None, None)
        if status is None:
            status, ev, note = _scan(item, sents, headings)
        results.append({k: item[k] for k in ("id", "title", "clause", "weight", "group", "ask")}
                       | {"status": status, "evidence": ev, "note": note})
    weight = sum(r["weight"] for r in results)
    got = sum(r["weight"] * {"met": 1, "partial": 0.5, "missing": 0}[r["status"]] for r in results)
    return {"score": round(100 * got / weight), "items": results,
            "counts": {s: sum(r["status"] == s for r in results) for s in ("met", "partial", "missing")}}


def _scan(item, sents, headings):
    pending = mention = None
    for page, s in sents:
        if s in headings:
            continue
        if any(r.search(s) for r in item["_met"]):
            if _ABSENT.search(s):
                mention = mention or (page, s)
            elif item.get("pending") and _PENDING.search(s):
                pending = pending or (page, s)
            else:
                return "met", _ev(page, s), None
        elif any(r.search(s) for r in item["_mention"]):
            if item.get("pending") and _PENDING.search(s):
                pending = pending or (page, s)
            mention = mention or (page, s)
    if pending:
        return "partial", _ev(*pending), "Mentioned, but the document says it is still pending."
    if mention:
        return "partial", _ev(*mention), "Mentioned, but the required detail was not found."
    return "missing", None, "Not found in the document."


def _special(item, facts, tables):
    kind = item["special"]
    if kind == "coordinates" and facts["location"]["coordinates"]:
        return "met", facts["location"]["coordinates"][0]["evidence"], None
    if kind == "cost_table" and any(t["total"] for t in tables):
        t = next(t for t in tables if t["total"])
        return "met", _ev(t["total"]["page"], t["total"]["quote"]), None
    if kind == "contingency":
        if facts["contingency"]:
            return "met", facts["contingency"]["evidence"], None
        for t in tables:
            for i in t["items"]:
                if re.search("contingenc", i["label"], re.I):
                    return "met", _ev(i["page"], i["quote"]), None
    if kind == "timeline" and not facts["duration"]:
        return "missing", None, "No project duration was found."
    if kind == "timeline":
        return None, None, None
    return None, None, None


def _ev(page, quote):
    return {"page": page, "quote": quote[:400]}
