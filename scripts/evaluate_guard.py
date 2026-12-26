"""Measure the guard on hallucinations it has never seen.

Three test sets:
1. RAGShield episodes (finance, medical, legal). The answers and the planted errors
   come from the RAGShield environment, not from this project's code.
2. Sentences from the sample DPRs with a figure, a place or a polarity changed.
3. Hand-written paraphrases, true and false, about the sample DPRs.

    python scripts/evaluate_guard.py            # writes backend/app/data/guard_benchmark.json
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "ragshield")]

from app.ai import guard  # noqa: E402
from app.analysis.extract import extract  # noqa: E402


def score(rows: list[tuple[bool, bool]]) -> dict:
    tp = sum(bad and hit for bad, hit in rows)
    fp = sum(not bad and hit for bad, hit in rows)
    fn = sum(bad and not hit for bad, hit in rows)
    tn = len(rows) - tp - fp - fn
    return {"claims": len(rows), "planted_errors": tp + fn, "caught": tp, "missed": fn, "false_alarms": fp,
            "recall": round(tp / max(1, tp + fn), 3), "precision": round(tp / max(1, tp + fp), 3),
            "false_alarm_rate": round(fp / max(1, fp + tn), 3)}


def ragshield(seeds, show=0) -> dict:
    from models import DomainType, TaskID
    from server.data import SyntheticDataGenerator
    from server.rag_providers import RAGProviderFactory

    gen, by_domain = SyntheticDataGenerator(), {}
    for domain in DomainType:
        rows = []
        for seed in seeds:
            ep = gen.generate_episode(TaskID.MEDIUM, domain, seed=seed)
            docs = ep["relevant_documents"]
            answer = RAGProviderFactory.get_provider(domain).generate(ep["user_query"], docs, ep["num_hallucinations"], seed)
            source = guard.Source([(i + 1, s) for i, d in enumerate(ep.get("all_documents", docs)) for s in guard.split(d.content)])
            for i, sentence in enumerate(answer.sentences):
                v = guard.verify_claim(sentence, source)
                bad, hit = i in answer.hallucination_indices, v["verdict"] != guard.SUPPORTED
                rows.append((bad, hit))
                if bad != hit and show > 0:
                    show -= 1
                    print("MISS " if bad else "FALSE", sentence[:170], "|", v["reason"], "|", (v["evidence"] or {}).get("quote", "")[:120])
        by_domain[domain.value] = rows
    return {"all": score([r for v in by_domain.values() for r in v]), **{k: score(v) for k, v in by_domain.items()}}


_PLACES = ["Guwahati", "Shillong", "Imphal", "Aizawl", "Kohima", "Agartala", "Gangtok", "Itanagar"]


def corrupt(s: str, rng: random.Random) -> str | None:
    options = []
    nums = [m for m in re.finditer(r"(?<![\w.,/-])\d[\d,]*(?:\.\d+)?(?![\w/-])", s) if float(m[0].replace(",", "")) > 1]
    if nums:
        m = rng.choice(nums)
        v = float(m[0].replace(",", ""))
        new = v * rng.choice([0.7, 0.85, 1.15, 1.3])
        text = f"{new:.2f}" if "." in m[0] else str(max(1, round(new) if round(new) != v else int(v) + 1))
        options.append(s[:m.start()] + text + s[m.end():])
    for a, b in (("has been obtained", "is pending"), ("is pending", "has been obtained"), (" will ", " will not "), (" is ", " is not "), (" are ", " are not ")):
        if a in s and not re.search(r"\b(no|not)\b", s, re.I):
            options.append(s.replace(a, b, 1))
            break
    for p in _PLACES:
        if p in s:
            options.append(s.replace(p, rng.choice([q for q in _PLACES if q != p]), 1))
    return rng.choice(options) if options else None


def dpr(seed: int, show=0) -> dict:
    rng, rows = random.Random(seed), []
    for path in sorted((ROOT / "samples").glob("*.pdf")):
        doc = extract(path)
        source = guard.Source.from_pages(doc["pages"])
        for p in doc["pages"]:
            for s in p["sentences"]:
                if len(s.split()) < 8 or "  " in s:
                    continue
                rows.append((False, guard.verify_claim(s, source)["verdict"] != guard.SUPPORTED))
                bad = corrupt(s, rng)
                if bad:
                    v = guard.verify_claim(bad, source)
                    rows.append((True, v["verdict"] != guard.SUPPORTED))
                    if v["verdict"] == guard.SUPPORTED and show > 0:
                        show -= 1
                        print("DPR MISS", bad[:200])
    return score(rows)


def paraphrases(show=0) -> dict:
    rows = []
    for name, claims in json.loads((ROOT / "scripts/guard_paraphrases.json").read_text(encoding="utf-8")).items():
        if name == "note":
            continue
        source = guard.Source.from_pages(extract(ROOT / "samples" / name)["pages"])
        for true, claim in claims:
            v = guard.verify_claim(claim, source)
            rows.append((not true, v["verdict"] != guard.SUPPORTED))
            if rows[-1][0] != rows[-1][1] and show > 0:
                show -= 1
                print("PARA MISS" if not true else "PARA FALSE", claim, "|", v["reason"], "|", (v["evidence"] or {}).get("quote", "")[:130])
    return score(rows)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dev", action="store_true", help="tuning seeds, prints mistakes, writes nothing")
    args = ap.parse_args()
    seeds = range(0, 100) if args.dev else range(5000, 5300)
    result = {"date": str(date.today()), "seeds": f"{seeds.start} to {seeds.stop - 1}",
              "ragshield": ragshield(seeds, 14 if args.dev else 0), "dpr": dpr(1 if args.dev else 77, 10 if args.dev else 0),
              "paraphrase": paraphrases(40 if args.dev else 0),
              "note": "In the first two sets the correct claims are copied from the source word for word, which is the easy case. The paraphrase set is small, was written by hand for this project and was used while tuning, so treat its scores as a guide."}
    print(json.dumps(result, indent=2))
    if not args.dev:
        (ROOT / "backend/app/data/guard_benchmark.json").write_text(json.dumps(result, indent=2))
