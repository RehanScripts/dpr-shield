"""Rule-based risk score. Each factor has fixed points, a reason and, where possible, a quote.

The points are reviewers' judgement written down as rules. They are not a trained
model and not a probability. `changes` lets the what-if panel rerun the same rules
as if a gap had been closed.
"""
from __future__ import annotations

from .rx import rx

WEIGHTS = {"cost": 0.3, "schedule": 0.3, "environment": 0.2, "delivery": 0.2}
LEVERS = [
    {"id": "fix_figures", "label": "Correct the cost figures", "help": "Totals, table sums and funding shares all agree"},
    {"id": "add_contingency", "label": "Show a contingency", "help": "As an amount and a percentage in the estimate"},
    {"id": "clearances", "label": "Obtain the clearances", "help": "Forest, environment and wildlife"},
    {"id": "land", "label": "Hand over the land", "help": "Free of encumbrance, with the certificate attached"},
    {"id": "milestones", "label": "Settle the schedule", "help": "One duration, dated milestones and work planned around the monsoon"},
    {"id": "om_plan", "label": "Fund four years of O&M", "help": "Inside the project cost, with a named agency after that"},
    {"id": "vetting", "label": "Complete technical vetting", "help": "By an institute of repute or the NEC"},
]


def assess(doc: dict, facts: dict, completeness: dict, checks: list[dict], changes: list[str] | None = None) -> dict:
    done = set(changes or [])
    item = {i["id"]: i for i in completeness["items"]}
    failed = {c["id"]: c for c in checks if c["status"] == "fail"}
    sents = [(p["n"], s) for p in doc["pages"] for s in p["sentences"]]
    loc = facts["location"]
    out = {k: [] for k in WEIGHTS}

    def find(pattern):
        return next(({"page": p, "quote": s[:400]} for p, s in sents if rx(pattern).search(s)), None)

    def add(cat, points, title, fix, evidence=None, lever=None):
        if lever not in done or lever is None:
            out[cat].append({"title": title, "points": points, "fix": fix, "evidence": evidence, "lever": lever})

    def gap(id_, cat, points, title, lever=None):
        i = item[id_]
        if i["status"] != "met":
            add(cat, points if i["status"] == "missing" else round(points * 0.6), title, i["ask"], i["evidence"], lever)

    for id_, points, title in (("total_cost", 25, "The document states more than one total cost"),
                               ("table_sum", 25, "The cost table does not add up"),
                               ("shares", 20, "Funding shares do not match the total"),
                               ("rate_amount", 15, "Some rows are multiplied wrongly"),
                               ("traceable", 10, "A budget amount cannot be traced to the table"),
                               ("land_cost", 20, "Land purchase is charged to the project")):
        if id_ in failed:
            add("cost", points, title, failed[id_]["detail"], (failed[id_]["evidence"] or [None])[0], "fix_figures")
    gap("cost_breakup", "cost", 25, "There is no itemised cost table")
    gap("sor", "cost", 15, "The Schedule of Rates is not pinned down")
    gap("contingency", "cost", 15, "No contingency is shown", "add_contingency")
    gap("gst", "cost", 8, "GST is not split into CGST and SGST")

    if not facts["duration"]:
        add("schedule", 30, "No project duration is stated", "State the duration in months.", None, "milestones")
    if "duration" in failed:
        add("schedule", 15, "The document states more than one duration", failed["duration"]["detail"], failed["duration"]["evidence"][0], "milestones")
    if facts["duration"] and item["timeline"]["status"] != "met":
        gap("timeline", "schedule", 20, "The timeline has no milestones", "milestones")
    gap("land", "schedule", 30, "Land is not confirmed", "land")
    gap("env_clearance", "schedule", 25, "Clearances are not confirmed", "clearances")
    monsoon = find(r"\bmonsoon|rainy season\b")
    if loc["in_north_east"] and not monsoon:
        add("schedule", 12, "The plan does not mention the monsoon", "Show which work stops from June to September.", None, "milestones")

    forest = next(({"page": p, "quote": s[:400]} for p, s in sents
                   if rx(r"(diversion|clearing|felling)[^.]{0,60}(forest|trees)|(forest land)[^.]{0,60}(divert|required|hectare|ha\b)").search(s)
                   and not rx(r"\bno\b[^.]{0,40}(forest|trees)").search(s)), None)
    if forest:
        add("environment", 30, "Forest land must be diverted", "Attach the forest clearance and the compensatory afforestation plan.", forest, "clearances")
    if loc["parks"] and loc["parks"][0]["edge_km"] <= 10:
        p = loc["parks"][0]
        add("environment", 25, f"{p['name']} is about {p['edge_km']:g} km away", "Check whether the site is in an eco-sensitive zone and whether wildlife clearance applies.", None, "clearances")
    if "site_state" in failed:
        add("environment", 20, "The coordinates do not match the stated location", failed["site_state"]["detail"], failed["site_state"]["evidence"][0])
    gap("coordinates", "environment", 15, "Site coordinates are missing")
    if not find(r"environment\w* (impact|management)|\bEIA\b|\bEMP\b"):
        add("environment", 20, "No environmental assessment is described", "Add an environmental impact section, or state why none is needed.", None, "clearances")
    if loc["in_north_east"] and facts["sector"] in {"roads", "health", "education", "water", "power", "aviation", "sports"} and not find(r"seismic|earthquake|IS[: ]?1893|IS[: ]?13920"):
        add("environment", 12, "Earthquake design is not mentioned", "State the seismic zone and the design code. The region is highly seismic.")

    if not facts["agency"]:
        add("delivery", 20, "No implementing agency is named", "Name the agency responsible for the work.")
    gap("om_four_years", "delivery", 20, "Four years of O&M are not in the project cost", "om_plan")
    gap("om_mechanism", "delivery", 15, "Nobody is named to maintain the asset", "om_plan")
    gap("vetting", "delivery", 20, "Technical vetting is not shown", "vetting")
    gap("monitoring", "delivery", 12, "Monitoring is not described")
    gap("kpis", "delivery", 13, "Outcomes have no baseline or target")

    cats = [{"id": k, "score": min(100, sum(f["points"] for f in v)), "factors": sorted(v, key=lambda f: -f["points"])} for k, v in out.items()]
    for c in cats:
        c["level"] = level(c["score"])
    score = round(sum(WEIGHTS[c["id"]] * c["score"] for c in cats))
    used = {f["lever"] for v in out.values() for f in v if f["lever"]}
    return {"score": score, "level": level(score), "categories": cats, "levers": [l for l in LEVERS if l["id"] in used | done]}


def level(score: float) -> str:
    return "high" if score >= 55 else "medium" if score >= 25 else "low"
