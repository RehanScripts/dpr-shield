"""BM25 search over the document's own passages. No downloads, no vector database, same answer every time."""
from __future__ import annotations

import math
import re
from collections import Counter

STOP = set("a an and are as at be been by can did do does for from had has have how i in is it its of on or shall that the their there these this to was were what when where which who will with would you your about any give me tell please project dpr document".split())
_SYN = {"price": ["cost"], "budget": ["cost"], "expenditure": ["cost"], "deadline": ["duration", "month"], "timeline": ["duration", "month"],
        "schedule": ["duration", "month"], "long": ["duration", "month"], "place": ["location", "latitude", "district"], "location": ["latitude", "district"],
        "site": ["latitude", "location"], "o&m": ["maintenance"], "upkeep": ["maintenance"], "maintain": ["maintenance"], "people": ["beneficiary", "household", "serve"],
        "benefit": ["people", "household", "serve", "beneficiary"], "beneficiary": ["people", "household", "serve"], "villager": ["people", "village"],
        "fund": ["share", "central"], "pay": ["share", "fund", "tariff"], "risk": ["mitigation", "pending"], "agency": ["department", "implement"], "job": ["employment", "person"]}


def stem(w: str) -> str:
    for end, rep in (("ies", "y"), ("sses", "ss"), ("ing", ""), ("ed", ""), ("es", ""), ("s", "")):
        if w.endswith(end) and len(w) - len(end) >= 4:
            return w[: -len(end)] + rep
    return w


def tokens(text: str) -> list[str]:
    words = re.findall(r"o&m|\d+(?:[.,]\d+)*|[^\W\d_]+", text.lower().replace("o & m", "o&m"))
    return [stem(w) for w in words if w not in STOP]


def passages(pages: list[dict], size: int = 700) -> list[dict]:
    """Group sentences into passages, never crossing a page so the citation stays exact."""
    out = []
    for p in pages:
        buf, n = [], 0
        for s in p["sentences"]:
            if buf and n + len(s) > size:
                out.append({"page": p["n"], "sentences": buf})
                buf, n = buf[-1:], len(buf[-1])
            buf.append(s)
            n += len(s)
        if buf:
            out.append({"page": p["n"], "sentences": buf})
    for i, c in enumerate(out):
        c["id"], c["text"] = i, " ".join(c["sentences"])
    return out


class Index:
    def __init__(self, texts: list[str]):
        self.docs = [Counter(tokens(t)) for t in texts]
        self.len = [sum(d.values()) or 1 for d in self.docs]
        self.avg = sum(self.len) / max(1, len(self.len))
        df = Counter(t for d in self.docs for t in d)
        self.idf = {t: math.log(1 + (len(self.docs) - n + 0.5) / (n + 0.5)) for t, n in df.items()}

    def search(self, query: str, k: int = 5) -> list[tuple[int, float]]:
        q = tokens(query)
        extra = [x for t in q for x in _SYN.get(t, []) if x not in q]
        weight = {**{stem(t): 0.45 for t in extra}, **{t: 1.0 for t in q}}
        scores = []
        for i, d in enumerate(self.docs):
            s = sum(w * self.idf[t] * d[t] * 2.4 / (d[t] + 1.4 * (0.4 + 0.6 * self.len[i] / self.avg)) for t, w in weight.items() if t in d)
            if s > 0:
                scores.append((i, s))
        return sorted(scores, key=lambda x: -x[1])[:k]
