"""The review note as a PDF."""
from __future__ import annotations

import io
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

_FONTS = Path(__file__).parent / "assets"
pdfmetrics.registerFont(TTFont("DV", str(_FONTS / "DejaVuSans.ttf")))
pdfmetrics.registerFont(TTFont("DVB", str(_FONTS / "DejaVuSans-Bold.ttf")))
INK, GREEN, GREY = colors.HexColor("#17251e"), colors.HexColor("#1f5b45"), colors.HexColor("#5c6b63")
BODY = ParagraphStyle("body", fontName="DV", fontSize=9, leading=13.5, textColor=INK, spaceAfter=4)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=7.8, leading=11, textColor=GREY)
CELL = ParagraphStyle("cell", parent=BODY, fontSize=8, leading=11, spaceAfter=0)
BOLD = ParagraphStyle("bold", parent=CELL, fontName="DVB")
H1 = ParagraphStyle("h1", fontName="DVB", fontSize=16, leading=21, textColor=INK, spaceAfter=6)
H2 = ParagraphStyle("h2", fontName="DVB", fontSize=11, leading=15, textColor=GREEN, spaceBefore=12, spaceAfter=5)
DECISION = {"forward": "Forward for appraisal", "clarify": "Ask for clarification", "return": "Return for correction"}
STATUS = {"met": "Met", "partial": "Partly met", "missing": "Missing", "pass": "Matches", "fail": "Problem", "not_checked": "Not checked"}


def _p(text, style=CELL):
    return Paragraph(escape(str(text)), style)


def _table(rows, widths):
    t = Table([[c if not isinstance(c, str) else _p(c, BOLD if i == 0 else CELL) for c in r] for i, r in enumerate(rows)], colWidths=[w * mm for w in widths], repeatRows=1)
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.3, colors.HexColor("#c9d2cc")),
                           ("LINEBELOW", (0, 0), (-1, 0), 0.8, GREEN), ("LEFTPADDING", (0, 0), (-1, -1), 2), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
    return t


def _where(ev):
    return f"p. {ev['page']}" if ev else ""


def pdf(d: dict) -> bytes:
    r, f = d["result"], d["result"]["facts"]
    title = (f["title"] or {}).get("value") or d["filename"]
    s = [_p(title, H1), _p(f"File: {d['filename']}. {r['pages']} pages. Uploaded by {d['uploaded_by']} on {d['created_at'][:10]}.", SMALL),
         _p(f"Suggested next step: {r['outcome']['label']}", H2)]
    s += [_p("• " + x, BODY) for x in r["outcome"]["reasons"]]
    if r["outcome"]["more"]:
        s.append(_p(f"More reasons listed below: {r['outcome']['more']}.", SMALL))

    facts = [["Fact", "Value", "Where"]]
    loc = f["location"]
    for name, item, value in (("Total cost", f["total_cost"], lambda i: i["display"]), ("Duration", f["duration"], lambda i: i["display"]),
                              ("Implementing agency", f["agency"], lambda i: i["value"]), ("Beneficiaries", f["beneficiaries"], lambda i: i["value"])):
        facts.append([name, value(item) if item else "Not found", _where(item["evidence"] if item else None)])
    facts.append(["Location", ", ".join(x for x in (loc["place"], loc["state"]) if x) or "Not found", _where(loc["evidence"])])
    s += [_p("Project facts", H2), _table(facts, [40, 110, 20])]

    s += [_p("Does the document agree with itself?", H2),
          _table([["Check", "Result", "Detail", "Where"]] + [[c["title"], STATUS[c["status"]], c["detail"], _where(c["evidence"][0] if c["evidence"] else None)] for c in r["consistency"]], [50, 22, 82, 16])]

    c = r["completeness"]
    s += [_p(f"Guideline checklist: {c['score']}%", H2), _p(f"{c['counts']['met']} met, {c['counts']['partial']} partly met, {c['counts']['missing']} missing.", BODY),
          _table([["Item", "Clause", "Status", "What to do", "Where"]] + [[i["title"], i["clause"], STATUS[i["status"]], "" if i["status"] == "met" else i["ask"], _where(i["evidence"])] for i in c["items"]], [50, 30, 18, 56, 16])]

    k = r["risk"]
    s += [_p(f"Risk: {k['score']} of 100 ({k['level']})", H2),
          _p("Points come from fixed rules, not from a trained model. They are not a probability.", SMALL)]
    rows = [["Area", "Reason", "Points", "What to do"]] + [[cat["id"].title(), x["title"], str(x["points"]), x["fix"]] for cat in k["categories"] for x in cat["factors"]]
    s.append(_table(rows, [24, 58, 14, 74]) if len(rows) > 1 else _p("No risk rule was triggered.", BODY))

    s += [_p("Schemes that may fit", H2),
          _table([["Scheme", "Fit", "Why"]] + [[x["name"], {"yes": "Fits", "possible": "Possible", "no": "Does not fit"}[x["fit"]], "; ".join(t["detail"] for t in x["tests"])] for x in r["schemes"]], [50, 24, 96])]

    if d["decisions"]:
        s.append(KeepTogether([_p("Reviewer decisions", H2)] + [_p(f"{x['created_at'][:16].replace('T', ' ')} UTC, {x['decided_by']}: {DECISION[x['decision']]}. {x['note']}", BODY) for x in d["decisions"]]))
    s += [Spacer(1, 8), _p("Prepared by DPR Shield, a prototype. It supports a reviewer and does not approve or reject projects. Check each finding on the page shown before acting on it.", SMALL)]

    def foot(cv, doc):
        cv.setFont("DV", 7)
        cv.setFillColor(GREY)
        cv.drawString(20 * mm, 10 * mm, "DPR Shield review note")
        cv.drawRightString(190 * mm, 10 * mm, f"Page {doc.page}")

    out = io.BytesIO()
    SimpleDocTemplate(out, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=17 * mm, bottomMargin=17 * mm, title=f"Review: {title}", author="DPR Shield").build(s, onFirstPage=foot, onLaterPages=foot)
    return out.getvalue()
