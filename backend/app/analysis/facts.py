"""Read the project's basic facts out of the text. Every fact keeps its page and quote."""
from __future__ import annotations

import re

from . import geo

UNIT = {"crore": 1.0, "crores": 1.0, "cr": 1.0, "lakh": 0.01, "lakhs": 0.01, "lac": 0.01, "lacs": 0.01,
        "million": 0.1, "billion": 100.0, "thousand": 0.0001}
_UNITS = "|".join(sorted(UNIT, key=len, reverse=True))
MONEY = re.compile(
    rf"(?P<cur>₹|\bRs\.?|\bINR|\bRupees)\s*(?P<a>\d[\d,]*(?:\.\d+)?)\s*(?:/-)?\s*(?P<ua>{_UNITS})?\b"
    rf"|\b(?P<b>\d[\d,]*(?:\.\d+)?)\s*(?P<ub>crores?|cr|lakhs?|lacs?)\b\.?(?!\s*(?:direct|indirect|people|persons|beneficiar|households|population|litres?|trees|man|person|commuters|residents))",
    re.I)


def money(text: str) -> list[dict]:
    """Amounts in a string, converted to crore rupees."""
    out = []
    for m in MONEY.finditer(text):
        raw, unit = (m["a"], m["ua"]) if m["a"] else (m["b"], m["ub"])
        value = float(raw.replace(",", ""))
        out.append({"crore": value * UNIT[unit.lower()] if unit else value / 1e7,
                    "text": m.group(0).strip(), "start": m.start(), "end": m.end()})
    return out


def show(crore: float) -> str:
    if crore < 1:
        return f"₹{crore * 100:,.2f} lakh".replace(".00 ", " ")
    return f"₹{crore:,.2f} crore".replace(".00 ", " ")


def _ev(page: int, quote: str) -> dict:
    return {"page": page, "quote": quote.strip()[:400]}


SECTORS = {
    "roads": r"\b(road|highway|bridge|culvert|pavement|carriageway|NH-?\d+)s?\b",
    "water": r"\b(water supply|drinking water|water treatment|pipeline|overhead tank|intake well|tap connection)s?\b",
    "health": r"\b(hospital|health cent(?:re|er)|medical college|dispensary|PHC|CHC|patients?)\b",
    "education": r"\b(school|college|university|classroom|hostel|students?)s?\b",
    "power": r"\b(substation|transmission line|kV|electrification|solar|hydro(?:electric| power)|megawatt|MW)\b",
    "tourism": r"\b(tourism|tourists?|eco-?park|heritage circuit|ropeway)\b",
    "agriculture": r"\b(agricultur\w+|horticultur\w+|cold storage|livelihood|bamboo|farmers?|fisher(?:y|ies))\b",
    "sports": r"\b(stadium|sports complex|playground|athletic)\b",
    "irrigation": r"\b(irrigation|flood (?:control|protection)|embankment|check dam|watershed)\b",
    "telecom": r"\b(optical fibre|telecom|broadband|mobile tower)\b",
    "aviation": r"\b(airport|airstrip|runway|helipad)\b",
    "industry": r"\b(industrial (?:estate|park)|warehous\w+|haat|market complex)\b",
}


def gather(doc: dict) -> dict:
    sents = [(p["n"], s) for p in doc["pages"] for s in p["sentences"]]
    text = "\n".join(p["text"] for p in doc["pages"])
    facts = {
        "title": _title(doc),
        "sector": _sector(text, doc),
        "costs": _costs(sents),
        "shares": _shares(sents),
        "durations": _durations(sents),
        "agency": _agency(sents),
        "beneficiaries": _beneficiaries(sents),
        "length_km": _length(sents),
        "contingency": _contingency(sents, doc),
        "location": geo.locate(sents, text),
    }
    total = _main(facts["costs"], "crore")
    facts["total_cost"] = total
    facts["duration"] = _main(facts["durations"], "months")
    if total and facts["length_km"] and facts["sector"] == "roads":
        facts["unit_cost"] = {"value": round(total["crore"] / facts["length_km"]["km"], 2), "unit": "₹ crore per km"}
    return facts


def _main(items: list[dict], key: str) -> dict | None:
    """The figure stated most often, earliest first on a tie."""
    if not items:
        return None
    counts: dict[float, int] = {}
    for i in items:
        counts[round(i[key], 2)] = counts.get(round(i[key], 2), 0) + 1
    top = max(counts.values())
    return next(i for i in items if counts[round(i[key], 2)] == top)


_LABEL = re.compile(r"^(?:name of (?:the )?(?:project|work|scheme)|project (?:name|title)|project|title)\s*[:\-–]\s*(.+)", re.I)
_GENERIC = re.compile(r"^(detailed project report|dpr|final|draft|government|volume|table of|contents|sample|fictional|submitted|prepared|\W|\d)", re.I)


def _title(doc: dict) -> dict | None:
    for p in doc["pages"][:4]:
        for r in p["rows"]:
            m = _LABEL.match(re.sub(r"\s{2,}", " ", r["text"]))
            if m and len(m[1]) > 8:
                return {"value": m[1].strip(), "evidence": _ev(p["n"], r["text"])}
    rows = [r for r in doc["pages"][0]["rows"][:25] if len(r["text"]) > 10 and not _GENERIC.match(r["text"])]
    if not rows:
        return None
    best = max(rows, key=lambda r: (r["size"], r["bold"]))
    i = rows.index(best)
    text = best["text"]
    if i + 1 < len(rows) and rows[i + 1]["size"] == best["size"] and best["size"] > 11:
        text += " " + rows[i + 1]["text"]
    return {"value": text[:200], "evidence": _ev(1, best["text"])}


def _sector(text: str, doc: dict) -> str | None:
    head = " ".join(r["text"] for r in doc["pages"][0]["rows"][:8])
    scores = {k: len(re.findall(p, text, re.I)) + 6 * len(re.findall(p, head, re.I)) for k, p in SECTORS.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] >= 2 else None


_TOTAL = re.compile(r"\b(total|overall|estimated|proposed|sanctioned|capital)\s+(?:\w+\s+){0,3}?(cost|outlay|budget)\b|\b(project|scheme) cost\b|\bcost of the (project|scheme)\b", re.I)
_PART = re.compile(r"\b(per (km|unit|metre|sq|household|capita)|share|contingenc\w*|includes?|component|EMP|O\s?&\s?M|maintenance|land|evaluation|environment\w* management|allocated)\b", re.I)


def _costs(sents) -> list[dict]:
    out = []
    for page, s in sents:
        for m in _TOTAL.finditer(s):
            after = [a for a in money(s) if 0 <= a["start"] - m.end() <= 90]
            if not after:
                continue
            a = after[0]
            if _PART.search(s[m.end():a["start"]]) or a["crore"] < 0.05:
                continue
            if not any(o["evidence"]["page"] == page and o["evidence"]["quote"] == s[:400] and o["crore"] == a["crore"] for o in out):
                out.append({"crore": round(a["crore"], 4), "display": show(a["crore"]), "evidence": _ev(page, s)})
    return out


_SHARE = re.compile(r"\b(central|state|mdoner|goi|government of india|nec|beneficiary)(?:'s|\s+government(?:'s)?)?\s+(?:share|contribution|grant)\b", re.I)


def _shares(sents) -> list[dict]:
    out, seen = [], set()
    for page, s in sents:
        marks = list(_SHARE.finditer(s))
        for i, m in enumerate(marks):
            stop = marks[i + 1].start() if i + 1 < len(marks) else m.end() + 90
            chunk = s[m.end():stop]
            who = "state" if m[1].lower() == "state" else "central" if m[1].lower() != "beneficiary" else "beneficiary"
            amount = money(chunk)
            pct = re.search(r"(\d+(?:\.\d+)?)\s*(?:%|per ?cent)", chunk, re.I)
            if who in seen or not (amount or pct):
                continue
            seen.add(who)
            out.append({"who": who, "crore": round(amount[0]["crore"], 4) if amount else None,
                        "percent": float(pct[1]) if pct else None, "evidence": _ev(page, s)})
    return out


_WORDNUM = {"six": 6, "nine": 9, "twelve": 12, "eighteen": 18, "twenty four": 24, "twenty-four": 24, "thirty": 30,
            "thirty six": 36, "thirty-six": 36, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
_DUR = re.compile(rf"\b(\d{{1,3}}|{'|'.join(sorted(_WORDNUM, key=len, reverse=True))})\s*(?:\(\w+[\w -]*\)\s*)?(months?|years?)\b", re.I)
_DUR_CTX = re.compile(r"\b(complet\w+|implementation period|timeline|duration|construction period|project period|time schedule|executed (?:in|within|over)|period of implementation|implemented (?:in|over|within))\b", re.I)
_DUR_NOT = re.compile(r"\b(maintenance|O\s?&\s?M|defect|warranty|design (?:life|period)|after completion|experience|horizon|return period|monsoon|payback|evaluation|loan|delay\w*)\b", re.I)


def _durations(sents) -> list[dict]:
    out = []
    for page, s in sents:
        if not _DUR_CTX.search(s):
            continue
        for m in _DUR.finditer(s):
            near = s[max(0, m.start() - 70):m.end() + 40]
            if _DUR_NOT.search(near) or not _DUR_CTX.search(s[max(0, m.start() - 110):m.end() + 60]):
                continue
            n = _WORDNUM.get(m[1].lower()) or int(m[1])
            months = n * 12 if m[2].lower().startswith("year") else n
            if 3 <= months <= 180:
                out.append({"months": months, "display": f"{months} months", "evidence": _ev(page, s)})
                break
    return out


_AGENCY = re.compile(r"\b(?:implementing|executing|nodal)\s+(?:agency|department)\s*(?:is|will be|shall be|:|-|–|\s{2,})\s*(?:the\s+)?([A-Z][^.;\n]{4,90})", re.I)
_AGENCY2 = re.compile(r"\b(?:implemented|executed)\s+by\s+(?:the\s+)?([A-Z][^.;,\n]{4,90})")


def _agency(sents) -> dict | None:
    for rx in (_AGENCY, _AGENCY2):
        for page, s in sents:
            m = rx.search(s)
            if m:
                return {"value": re.split(r"\s{2,}|\s+(?:with|through|under|which|and will)\s", m[1])[0].strip(" ,"), "evidence": _ev(page, s)}
    return None


_BEN = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(lakh|crore|thousand|million)?\s*(?:direct\s+|rural\s+|tribal\s+|indirect\s+)*(beneficiar\w+|people|persons|residents|inhabitants|villagers|households|population)", re.I)


def _beneficiaries(sents) -> dict | None:
    for page, s in sents:
        m = _BEN.search(s)
        if m:
            return {"value": re.sub(r"\s+", " ", m.group(0)), "evidence": _ev(page, s)}
    return None


def _length(sents) -> dict | None:
    for page, s in sents:
        if re.search(r"\b(length|long|stretch|carriageway|road)\b", s, re.I):
            m = re.search(r"\b(\d+(?:\.\d+)?)\s*(km|kilomet(?:re|er)s?)\b", s, re.I)
            if m and float(m[1]) > 0:
                return {"km": float(m[1]), "evidence": _ev(page, s)}
    return None


def _contingency(sents, doc) -> dict | None:
    for page, s in sents:
        m = re.search(r"contingenc\w*[^.]{0,60}?(\d+(?:\.\d+)?)\s*(?:%|per ?cent)|(\d+(?:\.\d+)?)\s*(?:%|per ?cent)[^.]{0,40}contingenc", s, re.I)
        if m:
            return {"percent": float(m[1] or m[2]), "evidence": _ev(page, s)}
    return None
