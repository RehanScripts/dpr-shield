"""The hallucination guard: check AI text against the document, one claim at a time.

It uses RAGShield's actions. Each sentence goes through verify_claim, bad ones
through flag_hallucination, and the answer ends in approve, rewrite_answer,
escalate or reject.

A claim is supported only when one passage of the source contains its numbers,
its names and most of its meaningful words, with the same polarity.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher

from .retrieval import Index, tokens

SUPPORTED, CONTRADICTED, UNSUPPORTED = "supported", "contradicted", "unsupported"

_SPLIT = re.compile(r"(?<=[.!?।])\s+(?=[A-Z0-9₹\"'\u0900-\u09ff])|\n+")
_ABBR = re.compile(r"\b(Rs|No|Nos|Dr|Mr|Mrs|vs|viz|etc|approx|Fig|v|Cl|Dist|Govt|Ltd|Inc)\.$")

_SCALE = {"crore": ("inr", 1.0), "crores": ("inr", 1.0), "lakh": ("inr", 0.01), "lakhs": ("inr", 0.01),
          "km": ("km", 1.0), "kilometre": ("km", 1.0), "kilometer": ("km", 1.0), "metre": ("km", 0.001), "meter": ("km", 0.001), "m": ("km", 0.001),
          "month": ("time", 1.0), "year": ("time", 12.0), "%": ("%", 1.0), "percent": ("%", 1.0), "per cent": ("%", 1.0),
          "mg": ("mg", 1.0), "mcg": ("mg", 0.001), "billion": ("big", 1000.0), "million": ("big", 1.0), "hectare": ("ha", 1.0), "ha": ("ha", 1.0)}
_UNIT_WORDS = {"crore", "lakh", "km", "kilometre", "kilometer", "metre", "meter", "month", "year", "percent", "per", "cent", "mg", "mcg", "billion", "million", "hectare", "ha", "rs", "inr"}
_NUM = re.compile(r"(₹|\bRs\.?|\$|Q(?=\d)|Section\s|Article\s)?\s*(\d[\d,]*(?:\.\d+)?)\s*-?\s*(crores?|lakhs?|km|kilomet(?:re|er)s?|met(?:re|er)s?|m\b|months?|years?|%|per ?cent|mg|mcg|billion|million|hectares?|ha\b)?", re.I)

_OPPOSITE = [
    ({"beat", "exceed", "above", "exceeded"}, {"miss", "fall", "short", "below", "fell"}),
    ({"obtained", "granted", "received", "completed", "acquired"}, {"pending", "await", "awaited", "submitted", "applied", "unavailable"}),
    ({"plaintiff"}, {"defendant"}), ({"contraindicat"}, {"recommend", "recommended"}),
    ({"increase", "rise", "grew", "growth"}, {"decrease", "decline", "declin", "drop"}),
    ({"twice"}, {"once"}), ({"include"}, {"exclude"}), ({"approv", "recommend", "endors"}, {"reject", "refus"}), ({"favour", "favor"}, {"against"}),
]
_NEG = re.compile(r"\b(no|not|never|without|cannot|neither|nor|lacks?|absent|missing|yet to be)\b|n't\b", re.I)
_NAME = re.compile(r"\b[A-Z][\w&'-]+(?:\s+(?:of|and|the|v\.?|vs\.?)\s+(?=[A-Z])|\s+(?=[A-Z]))?")
_NAME_OK = set("The This That These It Its A An In On At For From By As Of And Or But If When While With Under Over No Not There However According Based Total Project Document DPR Detailed Report Page Section Crore Lakh Rs INR".lower().split())


def split(text: str) -> list[str]:
    out: list[str] = []
    for part in _SPLIT.split(text):
        part = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s+", "", part or "").strip()
        if not part:
            continue
        if out and _ABBR.search(out[-1]):
            out[-1] += " " + part
        else:
            out.append(part)
    return out


def _numbers(text: str) -> list[tuple[str, float, str]]:
    out = []
    for m in _NUM.finditer(text):
        value = float(m[2].replace(",", "")) if m[2].replace(",", "") else 0
        unit = re.sub(r"s$", "", (m[3] or "").lower()) or ""
        kind, scale = _SCALE.get(unit, ("", 1.0))
        if (m[1] or "").strip().lower() in {"₹", "rs", "rs."} and not kind:
            kind, scale = "inr", 1e-7
        out.append((kind, value * scale, m.group(0).strip()))
    return out


def _same(a: float, b: float) -> bool:
    return abs(a - b) <= 0.0051 * max(abs(a), abs(b), 1e-9)


def _unmatched(nums, there) -> list:
    """Figures in the claim with no partner in the passage. Each source figure can be used once."""
    left, lost = list(there), []
    for n in nums:
        hit = next((h for h in left if _same(n[1], h[1]) and (not n[0] or not h[0] or n[0] == h[0])), None)
        left.remove(hit) if hit else lost.append(n)
    return lost


def _swapped(claim: str, text: str) -> tuple[str, str] | None:
    """Near-identical sentences where one name or figure has been exchanged for another."""
    a, b = (re.findall(r"[\w.%&-]*\w%?", t) for t in (claim, text))
    m = SequenceMatcher(None, [w.lower() for w in a], [w.lower() for w in b], autojunk=False)
    if m.ratio() < 0.75:
        return None
    for op, i1, i2, j1, j2 in m.get_opcodes():
        if op == "replace" and i2 - i1 == j2 - j1:
            for x, y in zip(a[i1:i2], b[j1:j2]):
                if (x[0].isupper() and y[0].isupper()) or (x[0].isdigit() and y[0].isdigit()):
                    if not (x[0].isdigit() and _same(float(re.sub(r"[^\d.]", "", x).strip(".") or 0), float(re.sub(r"[^\d.]", "", y).strip(".") or 0))):
                        return x, y
    return None


def _flat(text: str) -> str:
    return re.sub(r"[^\w&\s]", "", text).lower()


def _names(text: str, known: set[str] = frozenset()) -> set[str]:
    """Capitalised names. A sentence's first word counts only if the source treats it as a name."""
    out = set()
    for m in _NAME.finditer(text):
        w = re.sub(r"[^\w&]", "", m.group(0).split()[0])
        start = m.start() == 0 or text[:m.start()].rstrip()[-1:] in ".!?:\"'("
        if w.lower() in _NAME_OK or len(w) < 3 or (start and not w.isupper() and w.lower() not in known):
            continue
        out.add(w.lower())
    return out


class Source:
    """The document, indexed as overlapping windows of one and two sentences."""

    def __init__(self, sentences: list[tuple[int, str]]):
        windows = []
        for i, (page, s) in enumerate(sentences):
            windows.append((page, s, s))
            if i + 1 < len(sentences) and sentences[i + 1][0] == page:
                windows.append((page, s + " " + sentences[i + 1][1], s))
        self.windows = windows
        self.index = Index([w[1] for w in windows])
        text = " ".join(re.sub(r"[^\w&\s]", "", s) for _, s in sentences).split()
        lower = {w for w in text if w.islower()}
        self.names = {w.lower() for w in text if w[:1].isupper()} - lower

    @classmethod
    def from_pages(cls, pages: list[dict]) -> "Source":
        return cls([(p["n"], s) for p in pages for s in p["sentences"]])


def verify_claim(claim: str, source: Source) -> dict:
    # Figures and their units are checked separately, so 4,860 lakh can match 48.60 crore.
    want = [t for t in tokens(claim) if not t[0].isdigit() and t not in _UNIT_WORDS]
    if not want and not _numbers(claim):
        return _v(claim, SUPPORTED, "Nothing to check.", None)
    idf = source.index.idf
    rare = max(idf.values(), default=1.0)
    usual = sum(idf.values()) / max(1, len(idf))
    nums, names = _numbers(claim), _names(claim, source.names)
    best = None
    for i, _ in source.index.search(claim, 14):
        page, text, quote = source.windows[i]
        have = set(source.index.docs[i])
        lost = _unmatched(nums, _numbers(text))
        # A figure that matches counts as one ordinary word.
        total = sum(idf.get(t, rare) for t in want) + usual * len(nums)
        cover = (sum(idf.get(t, rare) for t in want if t in have) + usual * (len(nums) - len(lost))) / total
        gone = [n for n in names if n not in _flat(text)]
        flip = _flipped(claim, text) if cover > 0.45 else None
        problems = 0.25 * len(lost) + 0.15 * len(gone) + (0.3 if flip else 0)
        # One sentence that says nearly the same thing settles it. A neighbour must not lend it a figure.
        close = text == quote and cover >= 0.7
        rank = cover - problems + (1 if close else 0)
        if best is None or rank > best["rank"]:
            best = {"rank": rank, "cover": cover, "lost": lost, "gone": gone, "flip": flip, "page": page, "quote": quote, "text": text}
    if best is None or best["cover"] < 0.3:
        return _v(claim, UNSUPPORTED, "Nothing in the document says this.", None)
    ev = {"page": best["page"], "quote": best["quote"][:400]}
    if best["lost"]:
        n = best["lost"][0]
        rival = [h for h in _numbers(best["text"]) if h[0] == n[0] and not any(_same(h[1], x[1]) for x in nums)]
        if rival and best["cover"] >= 0.45:
            return _v(claim, CONTRADICTED, f"The claim says {n[2]}. The document says {rival[0][2]}.", ev)
        return _v(claim, UNSUPPORTED, f"The figure {n[2]} is not in the matching passage.", ev)
    if best["gone"]:
        return _v(claim, UNSUPPORTED, f"'{best['gone'][0].title()}' is not in the matching passage.", ev)
    if best["flip"]:
        return _v(claim, CONTRADICTED, best["flip"], ev)
    swap = _swapped(claim, best["quote"])
    if swap:
        return _v(claim, CONTRADICTED, f"The claim says {swap[0]}. The document says {swap[1]}.", ev)
    if best["cover"] < 0.55:
        return _v(claim, UNSUPPORTED, "Only part of this claim is in the document.", ev)
    return _v(claim, SUPPORTED, "Found in the document.", ev)


def _flipped(claim: str, text: str) -> str | None:
    c, t = set(tokens(claim)) | set(claim.lower().split()), set(tokens(text)) | set(text.lower().split())

    def has(words, bag):
        return any(b.startswith(w) for w in words for b in bag)

    for a, b in _OPPOSITE:
        if (has(a, c) and not has(a, t) and has(b, t) and not has(b, c)) or (has(b, c) and not has(b, t) and has(a, t) and not has(a, c)):
            return "The document says the opposite."
    if bool(_NEG.search(claim)) != bool(_NEG.search(text)):
        # A negation somewhere else in a long passage is not a contradiction, so look only at shared context.
        side = text if _NEG.search(text) else claim
        other = c if _NEG.search(text) else t
        m = _NEG.search(side)
        near = [w for w in tokens(side[m.end():m.end() + 45])][:3]
        if near and all(any(o.startswith(w) for o in other) for w in near):
            return "One says it is so and the other says it is not."
    return None


def _v(claim, verdict, reason, ev):
    return {"claim": claim, "verdict": verdict, "reason": reason, "evidence": ev}


def review(text: str, source: Source) -> dict:
    """Check a whole answer. Only supported sentences survive into `text`."""
    claims = [verify_claim(s, source) for s in split(text)]
    kept = [c["claim"] for c in claims if c["verdict"] == SUPPORTED]
    contradicted = sum(c["verdict"] == CONTRADICTED for c in claims)
    if not claims or not kept:
        action = "reject"
    elif len(kept) == len(claims):
        action = "approve"
    elif contradicted > len(kept):
        action = "escalate"
    else:
        action = "rewrite_answer"
    return {"action": action, "text": " ".join(kept), "claims": claims,
            "supported": len(kept), "flagged": len(claims) - len(kept)}
