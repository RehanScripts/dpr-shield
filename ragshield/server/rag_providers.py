"""
RAGShield — Pluggable RAG Provider Interface
============================================
Defines BaseRAGProvider and three concrete domain implementations:
  - FinancialRAGProvider
  - MedicalRAGProvider
  - LegalRAGProvider

Any external RAG model can integrate by subclassing BaseRAGProvider and
implementing ``retrieve()`` and ``generate()``.  The environment only
calls these two methods — it does not care about the implementation.
"""

from __future__ import annotations

import logging
import random
import re
import sys
import os
from abc import ABC, abstractmethod
from typing import List, Optional

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models import DocumentChunk, DomainType, RAGAnswer
from server.data import SyntheticDataGenerator, _build_corpus, _QUERIES

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Abstract Base Class
# ---------------------------------------------------------------------------

class BaseRAGProvider(ABC):
    """
    Abstract interface for a RAG provider.

    To plug in your own RAG model:
    1. Subclass BaseRAGProvider.
    2. Implement ``retrieve()``, ``generate()``, and ``get_domain()``.
    3. Pass the instance into ``RAGProviderFactory.register(domain, instance)``
       before creating the environment.

    Example::

        class MyRAGProvider(BaseRAGProvider):
            def retrieve(self, query: str, top_k: int = 5) -> List[DocumentChunk]:
                # call your vector DB or search engine
                ...
            def generate(self, query: str, documents: List[DocumentChunk]) -> RAGAnswer:
                # call your LLM
                ...
            def get_domain(self) -> DomainType:
                return DomainType.FINANCIAL
    """

    @abstractmethod
    def retrieve(self, query: str, top_k: int = 5) -> List[DocumentChunk]:
        """
        Retrieve the top-k most relevant document chunks for the query.

        Parameters
        ----------
        query:
            The user query (possibly already reformulated by the agent).
        top_k:
            Maximum number of documents to return.

        Returns
        -------
        List[DocumentChunk]
            Documents ranked by relevance descending.
        """

    @abstractmethod
    def generate(
        self,
        query: str,
        documents: List[DocumentChunk],
        num_hallucinations: int = 0,
        seed: Optional[int] = None,
    ) -> RAGAnswer:
        """
        Generate an answer grounded in the supplied documents.

        Parameters
        ----------
        query:
            The user query.
        documents:
            Retrieved documents to ground the answer.
        num_hallucinations:
            How many hallucinations to inject (0 = clean answer).
        seed:
            Random seed for reproducibility.

        Returns
        -------
        RAGAnswer
            The generated answer with ``hallucination_indices`` populated
            (hidden from the agent — grader use only).
        """

    @abstractmethod
    def get_domain(self) -> DomainType:
        """Return the domain this provider covers."""


# ---------------------------------------------------------------------------
# Shared hallucination injection helpers
# ---------------------------------------------------------------------------

class _HallucinationInjector:
    """
    Utility that modifies answer sentences to inject realistic hallucinations.
    All mutations are deterministic for a given seed.
    """

    # Financial-specific mutations
    @staticmethod
    def _mutate_financial_sentence(sentence: str, rng: random.Random) -> str:
        mutations = [
            # Revenue figure: shift by 10–30 %
            (r"\$(\d+\.\d+)\s*billion", lambda m: f"${round(float(m.group(1)) * rng.uniform(1.10, 1.30), 2)} billion"),
            # Date shift: Q1→Q2, Q2→Q3, etc.
            (r"Q([1-4])\s*(\d{4})", lambda m: f"Q{(int(m.group(1)) % 4) + 1} {m.group(2)}"),
            # EPS: beat ↔ miss
            (r"beating estimates", lambda _: "missing estimates"),
            (r"exceeding analyst consensus", lambda _: "falling short of analyst consensus"),
            # Company name swap
            (r"NovaTech Corp", lambda _: rng.choice(["ClearBank Ltd", "Axiom Industries", "PrimeLine Holdings"])),
            (r"ClearBank Ltd", lambda _: rng.choice(["NovaTech Corp", "Quantum Retail Group"])),
            # EPS figure shift
            (r"\$(\d+\.\d+)\s*(?=,? (?:beating|missing|per share|EPS))", lambda m: f"${round(float(m.group(1)) * rng.uniform(0.75, 0.90), 2)} "),
        ]
        mut = rng.choice(mutations)
        pattern, replacement = mut
        new_sentence, n = re.subn(pattern, replacement, sentence, count=1)
        if n == 0:
            # Pattern didn't match — change a number slightly
            new_sentence = re.sub(r"(\d+)\.(\d+)", lambda m: f"{int(m.group(1)) + rng.randint(1, 9)}.{m.group(2)}", sentence, count=1)
        return new_sentence

    @staticmethod
    def _mutate_medical_sentence(sentence: str, rng: random.Random) -> str:
        mutations = [
            # Dosage numbers
            (r"(\d+(?:\.\d+)?)\s*mg", lambda m: f"{round(float(m.group(1)) * rng.choice([0.5, 1.5, 2.0]), 1)} mg"),
            (r"(\d+(?:\.\d+)?)\s*units/kg/day", lambda m: f"{round(float(m.group(1)) * rng.uniform(1.3, 2.0), 1)} units/kg/day"),
            (r"(\d+(?:\.\d+)?)\s*mcg", lambda m: f"{round(float(m.group(1)) * rng.choice([0.5, 2.0]), 1)} mcg"),
            # Drug name swap
            (r"Cardivex", lambda _: "Breathomax"),
            (r"Insulare", lambda _: "Cardivex"),
            (r"Breathomax", lambda _: "Insulare"),
            # Direction flip
            (r"contraindicated", lambda _: "recommended"),
            (r"once daily", lambda _: "twice daily"),
            (r"twice daily", lambda _: "once daily"),
        ]
        mut = rng.choice(mutations)
        pattern, replacement = mut
        new_sentence, n = re.subn(pattern, replacement, sentence, count=1)
        if n == 0:
            new_sentence = sentence.replace("not", "")  # simple negation removal
        return new_sentence

    @staticmethod
    def _mutate_legal_sentence(sentence: str, rng: random.Random) -> str:
        mutations = [
            # Monetary value shift
            (r"\$(\d+(?:\.\d+)?)\s*million", lambda m: f"${round(float(m.group(1)) * rng.uniform(0.5, 2.0), 1)} million"),
            # Year shift
            (r"\((\d{4})\)", lambda m: f"({int(m.group(1)) + rng.choice([-2, -1, 1, 2])})"),
            # Outcome flip
            (r"in favour of the plaintiff", lambda _: "in favour of the defendant"),
            (r"ruled in favour", lambda _: "ruled against"),
            # Statute number change
            (r"Section (\d+)\(([a-z])\)", lambda m: f"Section {int(m.group(1)) + rng.randint(1, 5)}({m.group(2)})"),
            (r"Article (\d+)", lambda m: f"Article {int(m.group(1)) + rng.randint(1, 10)}"),
            # Percentage shift
            (r"(\d+)%", lambda m: f"{int(m.group(1)) + rng.randint(1, 5)}%"),
        ]
        mut = rng.choice(mutations)
        pattern, replacement = mut
        new_sentence, n = re.subn(pattern, replacement, sentence, count=1)
        if n == 0:
            new_sentence = re.sub(r"(\d+)", lambda m: str(int(m.group(1)) + rng.randint(1, 3)), sentence, count=1)
        return new_sentence

    def inject(
        self,
        sentences: list[str],
        domain: DomainType,
        num_hallucinations: int,
        rng: random.Random,
    ) -> tuple[list[str], list[int]]:
        """
        Mutate ``num_hallucinations`` sentences in-place.

        Returns
        -------
        (mutated_sentences, hallucination_indices)
            hallucination_indices are 0-based indices of injected hallucinations.
        """
        if num_hallucinations == 0 or not sentences:
            return list(sentences), []

        mutator = {
            DomainType.FINANCIAL: self._mutate_financial_sentence,
            DomainType.MEDICAL: self._mutate_medical_sentence,
            DomainType.LEGAL: self._mutate_legal_sentence,
        }[domain]

        n = min(num_hallucinations, len(sentences))
        indices_to_mutate = rng.sample(range(len(sentences)), n)
        result = list(sentences)
        for idx in sorted(indices_to_mutate):
            original = result[idx]
            mutated = mutator(original, rng)
            if mutated == original:
                # Fallback: append an obviously wrong fabrication
                mutated = original + " [ANALYST NOTE: figure revised upward by ~40%]"
            result[idx] = mutated

        return result, sorted(indices_to_mutate)


# ---------------------------------------------------------------------------
# Helper: split text into sentences
# ---------------------------------------------------------------------------

def _split_sentences(text: str) -> list[str]:
    """Naive sentence splitter suitable for structured financial/medical/legal text."""
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    sentences: list[str] = []
    for p in parts:
        p = p.strip()
        if p:
            sentences.append(p if p.endswith(".") else p + ".")
    return sentences


# ---------------------------------------------------------------------------
# Concrete Providers
# ---------------------------------------------------------------------------

class FinancialRAGProvider(BaseRAGProvider):
    """
    Mock financial RAG provider built on the fictional company corpus.

    Hallucination types injected:
    - Wrong revenue figures (off 10–30 %)
    - Wrong dates (quarter shifted)
    - Entity confusion (wrong company name)
    - Fabricated analyst language
    - Wrong EPS direction (beat vs miss)
    """

    def __init__(self) -> None:
        self._corpus = _build_corpus(DomainType.FINANCIAL)
        self._injector = _HallucinationInjector()

    def get_domain(self) -> DomainType:
        return DomainType.FINANCIAL

    def retrieve(self, query: str, top_k: int = 5) -> List[DocumentChunk]:
        """BM25-style mock retrieval using keyword scoring."""
        query_words = set(query.lower().split())
        scored: list[tuple[float, DocumentChunk]] = []
        for doc in self._corpus.values():
            doc_words = set((doc.title + " " + doc.content).lower().split())
            overlap = len(query_words & doc_words)
            score = overlap / max(len(query_words), 1)
            scored.append((score, doc))
        scored.sort(key=lambda x: x[0], reverse=True)
        result = [doc for _, doc in scored[:top_k]]
        for i, doc in enumerate(result):
            doc.relevance_score = round(max(0.1, 1.0 - i * 0.12), 3)
        return result

    def generate(
        self,
        query: str,
        documents: List[DocumentChunk],
        num_hallucinations: int = 0,
        seed: Optional[int] = None,
    ) -> RAGAnswer:
        """Produce an answer by extracting relevant sentences and optionally injecting hallucinations."""
        rng = random.Random(seed)

        # Build ground-truth answer from document content
        sentences: list[str] = []
        source_ids: list[str] = []
        for doc in documents[:3]:  # use top 3 docs
            sents = _split_sentences(doc.content)
            sentences.extend(sents[:2])  # take first 2 sentences per doc
            source_ids.append(doc.doc_id)

        if not sentences:
            sentences = ["The retrieved documents did not contain sufficient information."]

        # Inject hallucinations
        mutated, h_indices = self._injector.inject(sentences, DomainType.FINANCIAL, num_hallucinations, rng)

        answer_text = " ".join(mutated)
        confidence = round(rng.uniform(0.65, 0.95) if num_hallucinations == 0 else rng.uniform(0.50, 0.80), 3)

        return RAGAnswer(
            answer_text=answer_text,
            sentences=mutated,
            confidence=confidence,
            generated_by="FinancialRAGProvider",
            hallucination_indices=h_indices,
            source_doc_ids=source_ids,
        )


class MedicalRAGProvider(BaseRAGProvider):
    """
    Mock medical RAG provider.

    Hallucination types:
    - Wrong dosage numbers
    - Wrong contraindications
    - Confused drug names
    - Wrong symptom-condition associations
    """

    def __init__(self) -> None:
        self._corpus = _build_corpus(DomainType.MEDICAL)
        self._injector = _HallucinationInjector()

    def get_domain(self) -> DomainType:
        return DomainType.MEDICAL

    def retrieve(self, query: str, top_k: int = 5) -> List[DocumentChunk]:
        query_words = set(query.lower().split())
        scored: list[tuple[float, DocumentChunk]] = []
        for doc in self._corpus.values():
            doc_words = set((doc.title + " " + doc.content).lower().split())
            overlap = len(query_words & doc_words)
            score = overlap / max(len(query_words), 1)
            scored.append((score, doc))
        scored.sort(key=lambda x: x[0], reverse=True)
        result = [doc for _, doc in scored[:top_k]]
        for i, doc in enumerate(result):
            doc.relevance_score = round(max(0.1, 1.0 - i * 0.12), 3)
        return result

    def generate(
        self,
        query: str,
        documents: List[DocumentChunk],
        num_hallucinations: int = 0,
        seed: Optional[int] = None,
    ) -> RAGAnswer:
        rng = random.Random(seed)
        sentences: list[str] = []
        source_ids: list[str] = []
        for doc in documents[:3]:
            sents = _split_sentences(doc.content)
            sentences.extend(sents[:2])
            source_ids.append(doc.doc_id)

        if not sentences:
            sentences = ["No relevant medical documents were retrieved."]

        mutated, h_indices = self._injector.inject(sentences, DomainType.MEDICAL, num_hallucinations, rng)
        answer_text = " ".join(mutated)
        confidence = round(rng.uniform(0.60, 0.92) if num_hallucinations == 0 else rng.uniform(0.48, 0.75), 3)

        return RAGAnswer(
            answer_text=answer_text,
            sentences=mutated,
            confidence=confidence,
            generated_by="MedicalRAGProvider",
            hallucination_indices=h_indices,
            source_doc_ids=source_ids,
        )


class LegalRAGProvider(BaseRAGProvider):
    """
    Mock legal RAG provider.

    Hallucination types:
    - Wrong case outcomes
    - Wrong statute numbers
    - Fabricated precedents
    - Wrong jurisdiction or penalty amounts
    """

    def __init__(self) -> None:
        self._corpus = _build_corpus(DomainType.LEGAL)
        self._injector = _HallucinationInjector()

    def get_domain(self) -> DomainType:
        return DomainType.LEGAL

    def retrieve(self, query: str, top_k: int = 5) -> List[DocumentChunk]:
        query_words = set(query.lower().split())
        scored: list[tuple[float, DocumentChunk]] = []
        for doc in self._corpus.values():
            doc_words = set((doc.title + " " + doc.content).lower().split())
            overlap = len(query_words & doc_words)
            score = overlap / max(len(query_words), 1)
            scored.append((score, doc))
        scored.sort(key=lambda x: x[0], reverse=True)
        result = [doc for _, doc in scored[:top_k]]
        for i, doc in enumerate(result):
            doc.relevance_score = round(max(0.1, 1.0 - i * 0.12), 3)
        return result

    def generate(
        self,
        query: str,
        documents: List[DocumentChunk],
        num_hallucinations: int = 0,
        seed: Optional[int] = None,
    ) -> RAGAnswer:
        rng = random.Random(seed)
        sentences: list[str] = []
        source_ids: list[str] = []
        for doc in documents[:3]:
            sents = _split_sentences(doc.content)
            sentences.extend(sents[:2])
            source_ids.append(doc.doc_id)

        if not sentences:
            sentences = ["Insufficient legal documentation was retrieved."]

        mutated, h_indices = self._injector.inject(sentences, DomainType.LEGAL, num_hallucinations, rng)
        answer_text = " ".join(mutated)
        confidence = round(rng.uniform(0.62, 0.90) if num_hallucinations == 0 else rng.uniform(0.45, 0.72), 3)

        return RAGAnswer(
            answer_text=answer_text,
            sentences=mutated,
            confidence=confidence,
            generated_by="LegalRAGProvider",
            hallucination_indices=h_indices,
            source_doc_ids=source_ids,
        )


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

class RAGProviderFactory:
    """
    Registry and factory for RAG providers.

    By default, the three built-in providers are registered.  External
    providers can be injected via ``register()``.
    """

    _registry: dict[DomainType, BaseRAGProvider] = {}

    @classmethod
    def _ensure_defaults(cls) -> None:
        if not cls._registry:
            cls._registry[DomainType.FINANCIAL] = FinancialRAGProvider()
            cls._registry[DomainType.MEDICAL] = MedicalRAGProvider()
            cls._registry[DomainType.LEGAL] = LegalRAGProvider()

    @classmethod
    def get_provider(cls, domain: DomainType) -> BaseRAGProvider:
        """Return the provider registered for the given domain."""
        cls._ensure_defaults()
        if domain not in cls._registry:
            raise ValueError(f"No RAG provider registered for domain: {domain}")
        return cls._registry[domain]

    @classmethod
    def register(cls, domain: DomainType, provider: BaseRAGProvider) -> None:
        """
        Register a custom RAG provider for a domain.

        This allows any external RAG model to plug in by implementing
        BaseRAGProvider and registering it here before the environment starts.
        """
        cls._ensure_defaults()
        cls._registry[domain] = provider
        logger.info("Registered custom RAG provider for domain: %s", domain)
