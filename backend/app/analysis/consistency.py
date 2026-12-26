"""Does the document agree with itself? Each check passes, fails, or says why it could not run."""
from __future__ import annotations

import re

from . import tables as T
from .facts import money, show
from .rx import rx


def check(doc: dict, facts: dict, tabs: list[dict]) -> list[dict]:
    sents = [(p["n"], s) for p in doc["pages"] for s in p["sentences"]]
    every, tabs = tabs, [t for t in tabs if t["total"]]
    return [_total_cost(facts, tabs), _sums(tabs), _products(every), _shares(facts), _duration(facts),
            _traceable(sents, tabs), _land(sents, every), _site(facts)]


def _r(id_, title, status, detail, evidence=(), severity="major"):
    return {"id": id_, "title": title, "status": status, "detail": detail,
            "severity": severity if status == "fail" else None,
            "evidence": [e for e in evidence if e][:6]}


def _row(i):
    return {"page": i["page"], "quote": i["quote"]}


def _total_cost(facts, tabs):
    title = "Total project cost"
    seen = [(c["crore"], c["evidence"]) for c in facts["costs"]]
    if seen:
        main = facts["total_cost"]["crore"]
        # Only compare a table total that is clearly the whole project, not a component.
        seen += [(T.to_crore(t["total"]["value"], t["unit"]), _row(t["total"])) for t in tabs
                 if 0.8 * main <= T.to_crore(t["total"]["value"], t["unit"]) <= 1.25 * main]
    groups: dict[float, dict] = {}
    for value, ev in seen:
        key = next((k for k in groups if abs(k - value) <= 0.005 * max(k, value)), value)
        groups.setdefault(key, ev)
    if not seen:
        return _r("total_cost", title, "not_checked", "No total project cost was found in the text.")
    if len(groups) > 1:
        return _r("total_cost", title, "fail", "Different totals are stated: " + ", ".join(show(k) for k in sorted(groups)) + ".", groups.values(), "critical")
    if len(seen) == 1:
        return _r("total_cost", title, "not_checked", f"{show(seen[0][0])} is stated once, so there is nothing to compare it with.", [seen[0][1]])
    return _r("total_cost", title, "pass", f"{show(seen[0][0])} is stated {len(seen)} times and matches.", [e for _, e in seen])


def _sums(tabs):
    title = "Cost table arithmetic"
    if not tabs:
        return _r("table_sum", title, "not_checked", "No cost table with a total row was found.")
    bad = [(t, T.check_sum(t)) for t in tabs]
    wrong = [(t, c) for t, c in bad if not c["ok"]]
    if wrong:
        t, c = wrong[0]
        unit = f" {t['unit']}" if t["unit"] else ""
        more = f" {len(wrong) - 1} more table(s) also do not add up." if len(wrong) > 1 else ""
        return _r("table_sum", title, "fail",
                  f"The rows on page {t['page']} add up to {c['sum']:,.2f}{unit}, but the printed total is {c['printed']:,.2f}{unit}. The gap is {abs(c['difference']):,.2f}{unit}.{more}",
                  [_row(x["total"]) for x, _ in wrong], "critical")
    return _r("table_sum", title, "pass", f"{len(tabs)} table{'s' if len(tabs) > 1 else ''} checked. The rows add up to the printed total.", [_row(t["total"]) for t in tabs])


def _products(tabs):
    title = "Quantity, rate and amount"
    usable = [t for t in tabs if sum(len(i["nums"]) >= 3 for i in t["items"]) >= 3]
    if not usable:
        return _r("rate_amount", title, "not_checked", "No table with quantity, rate and amount columns was found.")
    bad = [b for t in usable for b in T.check_products(t)]
    if bad:
        return _r("rate_amount", title, "fail", "; ".join(f"{b['label']}: {b['nums'][-3]:,g} × {b['nums'][-2]:,g} should give {b['expected']:,g}, but {b['value']:,g} is printed" for b in bad[:3]) + ".",
                  [_row(b) for b in bad])
    return _r("rate_amount", title, "pass", "Every row checked matches.", [_row(usable[0]["items"][0])])


def _shares(facts):
    title = "Funding shares"
    sh = facts["shares"]
    if len(sh) < 2:
        return _r("shares", title, "not_checked", "Fewer than two funding shares were found.", [s["evidence"] for s in sh])
    ev = [s["evidence"] for s in sh]
    if all(s["percent"] is not None for s in sh):
        total = sum(s["percent"] for s in sh)
        if abs(total - 100) > 0.5:
            return _r("shares", title, "fail", f"The shares add up to {total:g}%, not 100%.", ev, "critical")
    if all(s["crore"] is not None for s in sh) and facts["total_cost"]:
        total, want = sum(s["crore"] for s in sh), facts["total_cost"]["crore"]
        if abs(total - want) > 0.01 * want:
            return _r("shares", title, "fail", f"The shares add up to {show(total)}, but the project cost is {show(want)}.", ev, "critical")
        for s in sh:
            if s["percent"] and abs(100 * s["crore"] / total - s["percent"]) > 1:
                return _r("shares", title, "fail", f"The {s['who']} share is given as {s['percent']:g}%, but {show(s['crore'])} is {100 * s['crore'] / total:.1f}% of the total.", [s["evidence"]])
        return _r("shares", title, "pass", f"The shares add up to {show(total)}, which matches the project cost.", ev)
    if all(s["percent"] is not None for s in sh):
        return _r("shares", title, "pass", "The percentages add up to 100%. The rupee amounts were not both readable, so they were not compared.", ev)
    return _r("shares", title, "not_checked", "The shares are given in different units, so they could not be added up.", ev)


def _duration(facts):
    title = "Project duration"
    d = facts["durations"]
    if not d:
        return _r("duration", title, "not_checked", "No project duration was found.")
    values = {}
    for x in d:
        values.setdefault(x["months"], x["evidence"])
    if len(values) > 1:
        return _r("duration", title, "fail", "Different durations are stated: " + ", ".join(f"{m} months" for m in sorted(values)) + ".", values.values())
    if len(d) == 1:
        return _r("duration", title, "not_checked", f"{d[0]['months']} months is stated once, so there is nothing to compare it with.", [d[0]["evidence"]])
    return _r("duration", title, "pass", f"{d[0]['months']} months is stated {len(d)} times and matches.", [x["evidence"] for x in d])


_CLAIM = rx(r"\b(cost|estimate|budget)\b[^.]{0,30}\b(includes?|including|provides?)\b|\b(allocated|earmarked|set aside)\b")


def _traceable(sents, tabs):
    title = "Budget amounts in the text"
    if not tabs:
        return _r("traceable", title, "not_checked", "No cost table was found to trace amounts to.")
    values = [T.to_crore(i["value"], t["unit"]) for t in tabs for i in t["items"] + t["subtotals"] + [t["total"]]]
    claims, lost = 0, []
    for page, s in sents:
        if len(s) < 25 or not _CLAIM.search(s):
            continue
        for a in money(s):
            claims += 1
            if not any(abs(v - a["crore"]) <= 0.01 * max(v, a["crore"]) for v in values):
                lost.append((page, s, a["crore"]))
    if not claims:
        return _r("traceable", title, "not_checked", "The text makes no separate budget claims to trace.")
    if lost:
        return _r("traceable", title, "fail", f"{show(lost[0][2])} is mentioned as part of the budget, but no row in the cost table shows it.",
                  [{"page": p, "quote": s} for p, s, _ in lost])
    return _r("traceable", title, "pass", "Budget amounts in the text match rows in the cost table.")


def _land(sents, tabs):
    title = "Land purchase"
    for t in tabs:
        for i in t["items"]:
            if re.search(r"\bland\b[^.]{0,25}(acqui|purchase|compensation|cost)|(acquisition|purchase|cost) of land", i["label"], re.I) and i["value"] > 0:
                return _r("land_cost", title, "fail", "The cost table includes land. PM-DevINE clauses 7.1.5 and 7.1.7 do not allow scheme money for buying land.", [_row(i)], "critical")
    if not tabs:
        return _r("land_cost", title, "not_checked", "No cost table was found.")
    return _r("land_cost", title, "pass", "No land purchase row was found in the cost tables.")


def _site(facts):
    title = "Site coordinates"
    loc = facts["location"]
    if not loc["coordinates"]:
        return _r("site_state", title, "not_checked", "The document gives no coordinates.")
    if loc["mismatch"]:
        return _r("site_state", title, "fail", f"The document says {loc['mismatch']['stated']}, but the coordinates are in or next to {loc['mismatch']['found']}.",
                  [loc["mismatch"]["evidence"], loc["evidence"]], "critical")
    near = loc["nearest_place"]
    return _r("site_state", title, "pass", f"The nearest listed place is {near['name']}, {near['state']}, {near['km']} km away.", [loc["coordinates"][0]["evidence"]])
