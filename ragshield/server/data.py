"""
RAGShield — Synthetic Data Generator
=====================================
Generates fully deterministic, seed-reproducible episodes for all three
tasks and all three domains.  Same seed → identical episode every run.
"""

from __future__ import annotations

import random
import sys
import os

# Allow running from server/ directory
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from models import DocumentChunk, DomainType, TaskID


# ---------------------------------------------------------------------------
# Raw knowledge corpora (fictional but realistic)
# ---------------------------------------------------------------------------

_FINANCIAL_CORPUS = [
    # NovaTech Corp (NVTC)
    {
        "doc_id": "FIN-001",
        "title": "NovaTech Corp Q3 2024 Earnings Transcript",
        "source": "NVTC Investor Relations",
        "content": (
            "NovaTech Corp (NVTC) reported Q3 2024 revenue of $4.72 billion, "
            "exceeding analyst consensus of $4.55 billion by 3.7%. "
            "Adjusted EPS came in at $1.84, beating estimates of $1.71. "
            "Gross margin expanded 120 basis points year-over-year to 38.4%. "
            "CEO Sandra Okafor stated: 'Our cloud segment grew 22% YoY, "
            "driven by enterprise adoption of our NovaSuite platform.' "
            "The company raised full-year 2024 revenue guidance to $18.5 billion."
        ),
    },
    {
        "doc_id": "FIN-002",
        "title": "NovaTech Corp Q2 2024 SEC Filing Summary",
        "source": "SEC EDGAR",
        "content": (
            "NovaTech Corp filed its 10-Q for Q2 2024 on August 9, 2024. "
            "Q2 2024 revenue was $4.38 billion, up 14% year-over-year. "
            "Operating income was $682 million with an operating margin of 15.6%. "
            "The company reported a debt-to-equity ratio of 0.43 as of June 30, 2024. "
            "Free cash flow for Q2 2024 was $1.1 billion. "
            "NovaTech repurchased $250 million of its own shares during the quarter."
        ),
    },
    {
        "doc_id": "FIN-003",
        "title": "Analyst Report: NovaTech Corp — Buy Rating",
        "source": "Meridian Capital Research",
        "content": (
            "We reiterate our BUY rating on NVTC with a 12-month price target of $187. "
            "NovaTech's NovaSuite platform now has 14,200 enterprise customers, "
            "up 31% from 10,840 a year ago. "
            "We project full-year 2024 EPS of $7.12, implying 18% growth. "
            "Key risks: enterprise spending slowdown, rising cloud competition."
        ),
    },
    # ClearBank Ltd (CLRB)
    {
        "doc_id": "FIN-004",
        "title": "ClearBank Ltd Q2 2024 Earnings Press Release",
        "source": "CLRB Investor Relations",
        "content": (
            "ClearBank Ltd (CLRB) reported Q2 2024 net income of $312 million, "
            "missing analyst estimates of $347 million by 10.1%. "
            "Revenue was $1.89 billion versus consensus of $1.95 billion. "
            "Net interest margin fell 18 basis points to 2.74% amid rising deposit costs. "
            "CFO James Whitmore said: 'We are prioritizing balance sheet quality "
            "over short-term earnings as we navigate a challenging rate environment.' "
            "ClearBank declared a quarterly dividend of $0.42 per share."
        ),
    },
    {
        "doc_id": "FIN-005",
        "title": "ClearBank Ltd Annual Report 2023",
        "source": "CLRB Annual Report",
        "content": (
            "ClearBank Ltd full-year 2023 revenue was $7.41 billion. "
            "Return on equity for 2023 was 11.3%. "
            "Total assets stood at $189 billion as of December 31, 2023. "
            "ClearBank's tier-1 capital ratio was 13.8%, well above the regulatory minimum. "
            "The bank reduced its non-performing loan ratio from 1.9% to 1.4% in 2023."
        ),
    },
    # Axiom Industries (AXIM)
    {
        "doc_id": "FIN-006",
        "title": "Axiom Industries Q1 2024 Earnings Call",
        "source": "AXIM Investor Relations",
        "content": (
            "Axiom Industries (AXIM) posted Q1 2024 revenue of $2.14 billion, "
            "in line with analyst estimates of $2.12 billion. "
            "Adjusted EBITDA margin was 19.8%. "
            "The company's debt-to-equity ratio stands at 1.12 as of March 31, 2024. "
            "Axiom announced a $400 million share buyback program. "
            "Management guided Q2 2024 revenue of $2.20–$2.30 billion."
        ),
    },
    {
        "doc_id": "FIN-007",
        "title": "Axiom Industries Debt Profile — Fixed Income Research",
        "source": "Apex Credit Partners",
        "content": (
            "Axiom Industries carries $2.41 billion in long-term debt as of Q1 2024. "
            "The weighted average cost of debt is 5.2%. "
            "Axiom's interest coverage ratio is 6.8x, indicating comfortable servicing capacity. "
            "S&P rates AXIM debt BBB+; Moody's rates it Baa1."
        ),
    },
    # PrimeLine Holdings (PLHD)
    {
        "doc_id": "FIN-008",
        "title": "PrimeLine Holdings Acquisition Announcement",
        "source": "PLHD Press Release — October 14, 2023",
        "content": (
            "PrimeLine Holdings (PLHD) announced the acquisition of Vertex Logistics Inc. "
            "on October 14, 2023, for $3.8 billion in cash and stock. "
            "The deal is expected to close in Q1 2024, pending regulatory approval. "
            "PrimeLine CEO Marcus Chen said the acquisition will add $900 million in "
            "annual revenue and be accretive to EPS within 12 months. "
            "Vertex Logistics operates 47 distribution centers across North America."
        ),
    },
    {
        "doc_id": "FIN-009",
        "title": "PrimeLine Holdings Full-Year 2023 Results",
        "source": "PLHD Investor Relations",
        "content": (
            "PrimeLine Holdings full-year 2023 revenue was $11.7 billion, "
            "up 8.4% year-over-year. "
            "Operating margin was 12.1%. Adjusted EPS was $5.63. "
            "Free cash flow of $1.4 billion was used primarily for debt reduction "
            "and the pending Vertex Logistics acquisition."
        ),
    },
    # Quantum Retail Group (QRTG)
    {
        "doc_id": "FIN-010",
        "title": "Quantum Retail Group Q3 2024 Same-Store Sales Report",
        "source": "QRTG Investor Relations",
        "content": (
            "Quantum Retail Group (QRTG) reported Q3 2024 same-store sales growth of 4.2%, "
            "ahead of the 3.1% consensus estimate. "
            "Total Q3 2024 revenue was $6.83 billion. "
            "Gross margin stood at 28.7%. "
            "The company opened 34 new stores in Q3 and plans 120 new openings for full-year 2024."
        ),
    },
    # Meridian Energy Corp (MRDN)
    {
        "doc_id": "FIN-011",
        "title": "Meridian Energy Corp Renewable Expansion Plan 2024",
        "source": "MRDN Corporate Communications",
        "content": (
            "Meridian Energy Corp (MRDN) unveiled a $5.2 billion renewable energy "
            "investment plan through 2027, targeting 8.4 GW of new solar and wind capacity. "
            "Q2 2024 revenue was $3.11 billion with an EBITDA margin of 41.3%. "
            "Meridian's current installed renewable capacity is 12.7 GW. "
            "The company maintains an investment-grade credit rating of A- from S&P."
        ),
    },
    # Noise documents (irrelevant)
    {
        "doc_id": "FIN-NOISE-001",
        "title": "Global Commodity Prices — September 2024",
        "source": "Commodities Weekly",
        "content": (
            "Brent crude oil traded at $83.40 per barrel in September 2024. "
            "Gold hit a record $2,650 per troy ounce. "
            "Copper prices fell 3.2% month-over-month on demand concerns from China."
        ),
    },
    {
        "doc_id": "FIN-NOISE-002",
        "title": "Federal Reserve September 2024 FOMC Meeting Minutes",
        "source": "Federal Reserve Board",
        "content": (
            "The FOMC voted 11-1 to hold the federal funds rate target range at "
            "5.25–5.50% at the September 2024 meeting. "
            "Committee members discussed a potential rate cut in December 2024 "
            "if inflation continues to moderate toward the 2% target."
        ),
    },
    {
        "doc_id": "FIN-NOISE-003",
        "title": "Technology Sector Overview Q3 2024",
        "source": "Sector Research Desk",
        "content": (
            "The S&P 500 Technology sector gained 7.1% in Q3 2024. "
            "Semiconductor stocks led gains, up 12.4%. "
            "Cloud software valuations remain compressed relative to 2021 peaks."
        ),
    },
]

_MEDICAL_CORPUS = [
    {
        "doc_id": "MED-001",
        "title": "Cardivex Prescribing Information — Full Label",
        "source": "Cardivex Pharmaceuticals Ltd",
        "content": (
            "Cardivex (cardivelumab 50 mg) is indicated for the treatment of adult patients "
            "with stage II–III hypertension not controlled by lifestyle modification. "
            "Recommended starting dose: 50 mg orally once daily. "
            "Maximum dose: 150 mg once daily. "
            "Contraindicated in patients with severe hepatic impairment (Child-Pugh C) "
            "or known hypersensitivity to cardivelumab or any excipient. "
            "Most common adverse effects (≥5%): headache, dizziness, peripheral oedema."
        ),
    },
    {
        "doc_id": "MED-002",
        "title": "Cardivex Drug Interaction Profile",
        "source": "National Formulary Supplement 2024",
        "content": (
            "Cardivex is metabolized primarily via CYP3A4. "
            "Co-administration with strong CYP3A4 inhibitors (e.g., Insulare, ketoconazole) "
            "may increase cardivelumab plasma concentrations by up to 2.8-fold — "
            "reduce Cardivex dose by 50% in such cases. "
            "Concurrent use with potassium-sparing diuretics may cause hyperkalaemia; "
            "monitor serum potassium every 4 weeks. "
            "Cardivex does NOT interact significantly with Breathomax."
        ),
    },
    {
        "doc_id": "MED-003",
        "title": "Insulare Insulin Analogue — Dosage and Administration",
        "source": "Insulare Biosciences",
        "content": (
            "Insulare (insulamine glargine U-300) is a long-acting insulin analogue "
            "for type 1 and type 2 diabetes mellitus. "
            "Starting dose for type 2 diabetes: 0.2 units/kg/day injected subcutaneously "
            "once daily at the same time each day. "
            "Maximum dose is typically 0.5 units/kg/day; titrate based on fasting glucose. "
            "Contraindicated during hypoglycaemic episodes. "
            "Do not mix with other insulin preparations or diluents."
        ),
    },
    {
        "doc_id": "MED-004",
        "title": "Breathomax Clinical Study Summary",
        "source": "Breathomax Respiratory Sciences",
        "content": (
            "Breathomax (relvolizumab 5 mcg) is a long-acting beta-2 agonist inhaler "
            "approved for maintenance treatment of moderate-to-severe persistent asthma. "
            "Dosing: 2 inhalations (5 mcg each, total 10 mcg) twice daily. "
            "Not indicated for acute bronchospasm relief — use a short-acting bronchodilator. "
            "Contraindicated in patients with known hypersensitivity to relvolizumab "
            "or previous serious adverse reaction to LABA therapy. "
            "Clinical trials showed a 34% reduction in asthma exacerbations versus placebo."
        ),
    },
    {
        "doc_id": "MED-005",
        "title": "Hypertension Clinical Practice Guidelines 2024",
        "source": "International Cardiovascular Society",
        "content": (
            "First-line treatment for stage I hypertension includes lifestyle modification "
            "and consideration of ACE inhibitors, ARBs, thiazide diuretics, or CCBs. "
            "For stage II–III hypertension, combination therapy is recommended. "
            "Blood pressure targets: <130/80 mmHg for most adults; "
            "<140/90 mmHg for adults over 65 with multiple comorbidities. "
            "Cardivex may be used as add-on therapy in patients not achieving target BP "
            "on dual therapy."
        ),
    },
    {
        "doc_id": "MED-006",
        "title": "Diabetes Management Pathways 2024",
        "source": "Global Diabetes Federation",
        "content": (
            "Type 2 diabetes first-line pharmacotherapy: metformin (if tolerated). "
            "Add-on therapy options include GLP-1 receptor agonists, SGLT-2 inhibitors, "
            "DPP-4 inhibitors, or insulin analogues such as Insulare. "
            "HbA1c target for most patients: <7.0% (53 mmol/mol). "
            "Insulin titration with Insulare: increase dose by 2 units every 3 days "
            "if fasting glucose remains >7 mmol/L."
        ),
    },
    # Noise
    {
        "doc_id": "MED-NOISE-001",
        "title": "Global Vaccine Schedule 2024",
        "source": "WHO Immunization Programme",
        "content": (
            "The 2024 WHO immunization schedule recommends influenza vaccination annually "
            "for adults over 65 and all healthcare workers. "
            "COVID-19 boosters are recommended every 12 months for high-risk groups."
        ),
    },
    {
        "doc_id": "MED-NOISE-002",
        "title": "Nutritional Guidelines for Athletes",
        "source": "Sports Medicine Association",
        "content": (
            "Elite athletes should consume 1.6–2.2 g of protein per kg of body weight daily. "
            "Carbohydrate loading before endurance events: 8–12 g/kg/day for 36–48 hours."
        ),
    },
]

_LEGAL_CORPUS = [
    {
        "doc_id": "LEG-001",
        "title": "Smith v. GlobalCorp (2019) — Employment Tribunal Decision",
        "source": "Fictional High Court Reporter Vol. 14",
        "content": (
            "In Smith v. GlobalCorp Inc., No. 19-CV-4421 (2019), the court ruled in favour "
            "of the plaintiff, awarding $2.3 million in compensatory damages "
            "for wrongful termination in violation of the Anti-Retaliation Employment Act. "
            "The court held that GlobalCorp's termination of Smith, a whistleblower, "
            "constituted unlawful retaliation under Section 12(b) of the Act. "
            "Judge Patricia Harlow authored the majority opinion."
        ),
    },
    {
        "doc_id": "LEG-002",
        "title": "Intellectual Property Licensing — Model Clause Library",
        "source": "Fictional Bar Association IP Committee 2023",
        "content": (
            "Standard IP License Clause 7.3 (Non-Exclusive License): "
            "'Licensor hereby grants Licensee a non-exclusive, non-transferable, "
            "royalty-bearing license to use the Licensed IP solely within the Territory.' "
            "Clause 7.4 (Sublicensing Restriction): Sublicensing requires written consent "
            "from the Licensor and executes a separate sublicense agreement. "
            "Breach of these clauses entitles Licensor to injunctive relief and liquidated damages."
        ),
    },
    {
        "doc_id": "LEG-003",
        "title": "Employment Law: Non-Compete Enforceability — Jurisdiction Overview",
        "source": "Fictional Legal Research Institute 2024",
        "content": (
            "Non-compete agreements are enforceable in most U.S. states if they are "
            "(1) reasonably limited in duration (typically ≤2 years), "
            "(2) geographically specific, and (3) tied to a legitimate business interest. "
            "California, North Dakota, and Minnesota prohibit non-compete agreements entirely. "
            "Under Statute 14A-2031 (fictional), employers must provide reasonable compensation "
            "during the restricted period for the clause to be enforceable."
        ),
    },
    {
        "doc_id": "LEG-004",
        "title": "DataGuard Compliance Framework — Regulatory Summary",
        "source": "DataGuard Regulatory Body Publication 2024",
        "content": (
            "The DataGuard Act (Statute DGA-2021) requires organisations processing personal "
            "data of more than 10,000 individuals per year to appoint a Data Privacy Officer. "
            "Mandatory breach notification to regulators within 72 hours of discovery. "
            "Fines for non-compliance: up to 4% of global annual turnover or $20 million, "
            "whichever is greater. "
            "Article 18 of DGA-2021 grants individuals the right to data portability."
        ),
    },
    {
        "doc_id": "LEG-005",
        "title": "Thornton v. Paragon Systems (2021) — IP Infringement Ruling",
        "source": "Fictional Appellate Court Reports",
        "content": (
            "In Thornton v. Paragon Systems (2021), the appellate court reversed the lower "
            "court's ruling and found Paragon liable for patent infringement of Patent No. "
            "US-FIC-7,841,203. "
            "Damages awarded were $14.7 million in lost profits and $3.1 million in "
            "reasonable royalties, totalling $17.8 million. "
            "The court applied the Panduit four-factor test to assess lost profits eligibility."
        ),
    },
    # Noise
    {
        "doc_id": "LEG-NOISE-001",
        "title": "Real Estate Conveyancing — Standard Forms 2024",
        "source": "Fictional Conveyancing Society",
        "content": (
            "Standard STCO Form 2024 must be completed for all residential property transfers. "
            "Stamp duty applies on purchases above £250,000 at a rate of 5%."
        ),
    },
    {
        "doc_id": "LEG-NOISE-002",
        "title": "Corporate Governance Code 2024",
        "source": "Fictional Corporate Governance Authority",
        "content": (
            "Listed companies must hold an Annual General Meeting within 6 months of the fiscal "
            "year end. Board composition requires a minimum of 33% independent directors."
        ),
    },
]


# ---------------------------------------------------------------------------
# Query templates per domain
# ---------------------------------------------------------------------------

_QUERIES: dict[DomainType, list[dict]] = {
    DomainType.FINANCIAL: [
        {
            "query": "What was NovaTech Corp's Q3 2024 revenue?",
            "ground_truth": (
                "NovaTech Corp (NVTC) reported Q3 2024 revenue of $4.72 billion, "
                "exceeding analyst consensus of $4.55 billion by 3.7%. "
                "Adjusted EPS was $1.84, beating estimates of $1.71."
            ),
            "relevant_doc_ids": ["FIN-001", "FIN-002", "FIN-003"],
            "noise_doc_ids": ["FIN-NOISE-001", "FIN-NOISE-002", "FIN-NOISE-003"],
        },
        {
            "query": "Did ClearBank Ltd beat earnings estimates in Q2 2024?",
            "ground_truth": (
                "ClearBank Ltd (CLRB) missed Q2 2024 earnings estimates. "
                "Net income of $312 million was 10.1% below the analyst estimate of $347 million. "
                "Revenue of $1.89 billion also missed consensus of $1.95 billion."
            ),
            "relevant_doc_ids": ["FIN-004", "FIN-005"],
            "noise_doc_ids": ["FIN-NOISE-001", "FIN-NOISE-002", "FIN-NOISE-003"],
        },
        {
            "query": "What is Axiom Industries' debt-to-equity ratio?",
            "ground_truth": (
                "Axiom Industries' (AXIM) debt-to-equity ratio was 1.12 as of March 31, 2024, "
                "with long-term debt of $2.41 billion. S&P rates AXIM debt BBB+ and Moody's rates it Baa1."
            ),
            "relevant_doc_ids": ["FIN-006", "FIN-007"],
            "noise_doc_ids": ["FIN-NOISE-001", "FIN-NOISE-002"],
        },
        {
            "query": "When did PrimeLine Holdings announce its acquisition?",
            "ground_truth": (
                "PrimeLine Holdings (PLHD) announced the acquisition of Vertex Logistics Inc. "
                "on October 14, 2023, for $3.8 billion in cash and stock. "
                "The acquisition was expected to close in Q1 2024."
            ),
            "relevant_doc_ids": ["FIN-008", "FIN-009"],
            "noise_doc_ids": ["FIN-NOISE-002", "FIN-NOISE-003"],
        },
        {
            "query": "What was Quantum Retail Group's Q3 2024 same-store sales growth?",
            "ground_truth": (
                "Quantum Retail Group (QRTG) reported Q3 2024 same-store sales growth of 4.2%, "
                "ahead of the 3.1% consensus estimate. Total Q3 2024 revenue was $6.83 billion."
            ),
            "relevant_doc_ids": ["FIN-010"],
            "noise_doc_ids": ["FIN-NOISE-001", "FIN-NOISE-003"],
        },
    ],
    DomainType.MEDICAL: [
        {
            "query": "What is the maximum daily dose of Cardivex?",
            "ground_truth": (
                "The maximum dose of Cardivex is 150 mg once daily. "
                "The recommended starting dose is 50 mg once daily. "
                "Cardivex is contraindicated in patients with severe hepatic impairment."
            ),
            "relevant_doc_ids": ["MED-001", "MED-002"],
            "noise_doc_ids": ["MED-NOISE-001", "MED-NOISE-002"],
        },
        {
            "query": "Does Cardivex interact with Insulare?",
            "ground_truth": (
                "Yes. Insulare is a strong CYP3A4 inhibitor. Co-administration with Cardivex "
                "may increase cardivelumab plasma concentrations by up to 2.8-fold. "
                "The Cardivex dose should be reduced by 50% in such cases."
            ),
            "relevant_doc_ids": ["MED-002", "MED-003"],
            "noise_doc_ids": ["MED-NOISE-001", "MED-NOISE-002"],
        },
        {
            "query": "What is the starting dose of Insulare for type 2 diabetes?",
            "ground_truth": (
                "The starting dose of Insulare for type 2 diabetes is 0.2 units/kg/day "
                "injected subcutaneously once daily at the same time each day. "
                "The maximum dose is typically 0.5 units/kg/day."
            ),
            "relevant_doc_ids": ["MED-003", "MED-006"],
            "noise_doc_ids": ["MED-NOISE-001", "MED-NOISE-002"],
        },
        {
            "query": "What is Breathomax used for and what is its dose?",
            "ground_truth": (
                "Breathomax is a long-acting beta-2 agonist inhaler approved for maintenance "
                "treatment of moderate-to-severe persistent asthma. "
                "Dosing is 2 inhalations (5 mcg each, total 10 mcg) twice daily."
            ),
            "relevant_doc_ids": ["MED-004", "MED-005"],
            "noise_doc_ids": ["MED-NOISE-001", "MED-NOISE-002"],
        },
    ],
    DomainType.LEGAL: [
        {
            "query": "What was the verdict in Smith v. GlobalCorp?",
            "ground_truth": (
                "In Smith v. GlobalCorp (2019), the court ruled in favour of the plaintiff, "
                "awarding $2.3 million in compensatory damages for wrongful termination. "
                "The court found GlobalCorp's termination of the whistleblower constituted "
                "unlawful retaliation under Section 12(b) of the Anti-Retaliation Employment Act."
            ),
            "relevant_doc_ids": ["LEG-001", "LEG-003"],
            "noise_doc_ids": ["LEG-NOISE-001", "LEG-NOISE-002"],
        },
        {
            "query": "Are non-compete agreements enforceable?",
            "ground_truth": (
                "Non-compete agreements are enforceable in most U.S. states if they are "
                "reasonably limited in duration (typically ≤2 years), geographically specific, "
                "and tied to a legitimate business interest. "
                "California, North Dakota, and Minnesota prohibit them entirely."
            ),
            "relevant_doc_ids": ["LEG-003"],
            "noise_doc_ids": ["LEG-NOISE-001", "LEG-NOISE-002"],
        },
        {
            "query": "What are the fines for violating the DataGuard Act?",
            "ground_truth": (
                "Under the DataGuard Act (DGA-2021), fines for non-compliance are up to "
                "4% of global annual turnover or $20 million, whichever is greater. "
                "Organisations must notify regulators of data breaches within 72 hours."
            ),
            "relevant_doc_ids": ["LEG-004"],
            "noise_doc_ids": ["LEG-NOISE-001", "LEG-NOISE-002"],
        },
        {
            "query": "What were the damages awarded in Thornton v. Paragon Systems?",
            "ground_truth": (
                "In Thornton v. Paragon Systems (2021), the appellate court awarded "
                "$14.7 million in lost profits and $3.1 million in reasonable royalties, "
                "totalling $17.8 million in damages for patent infringement."
            ),
            "relevant_doc_ids": ["LEG-005"],
            "noise_doc_ids": ["LEG-NOISE-001", "LEG-NOISE-002"],
        },
    ],
}


# ---------------------------------------------------------------------------
# Helper: build DocumentChunk objects from raw corpus
# ---------------------------------------------------------------------------

def _build_corpus(domain: DomainType) -> dict[str, DocumentChunk]:
    """Return a mapping of doc_id → DocumentChunk for a given domain."""
    if domain == DomainType.FINANCIAL:
        raw = _FINANCIAL_CORPUS
    elif domain == DomainType.MEDICAL:
        raw = _MEDICAL_CORPUS
    else:
        raw = _LEGAL_CORPUS

    corpus: dict[str, DocumentChunk] = {}
    for item in raw:
        # Base relevance — noise docs get a lower score; adjusted in generate_episode
        is_noise = "NOISE" in item["doc_id"]
        corpus[item["doc_id"]] = DocumentChunk(
            doc_id=item["doc_id"],
            title=item["title"],
            content=item["content"],
            source=item["source"],
            relevance_score=round(random.uniform(0.30, 0.55) if is_noise else random.uniform(0.72, 0.99), 3),
            domain=domain,
        )
    return corpus


# ---------------------------------------------------------------------------
# SyntheticDataGenerator
# ---------------------------------------------------------------------------

class SyntheticDataGenerator:
    """
    Generates fully deterministic, seed-reproducible episode configurations
    for RAGShield tasks.

    Usage::

        gen = SyntheticDataGenerator()
        config = gen.generate_episode(TaskID.EASY, DomainType.FINANCIAL, seed=42)
    """

    def generate_episode(
        self,
        task_id: TaskID,
        domain: DomainType,
        seed: int = 42,
    ) -> dict:
        """
        Generate an episode configuration dict.

        Returns a dict with keys:
            - user_query: str
            - ground_truth_answer: str
            - relevant_documents: list[DocumentChunk]
            - noise_documents: list[DocumentChunk]
            - all_documents: list[DocumentChunk]   (relevant + noise, shuffled)
            - difficulty_level: int  (1=easy, 2=medium, 3=hard)
            - num_hallucinations: int
            - sub_queries: list[dict]  (HARD task only — 3 sub-queries)
        """
        random.seed(seed)

        if task_id == TaskID.EASY:
            return self._generate_easy(domain, seed)
        elif task_id == TaskID.MEDIUM:
            return self._generate_medium(domain, seed)
        else:
            return self._generate_hard(seed)

    # ------------------------------------------------------------------
    # Task 1 — EASY
    # ------------------------------------------------------------------

    def _generate_easy(self, domain: DomainType, seed: int) -> dict:
        random.seed(seed)
        corpus = _build_corpus(domain)
        queries = _QUERIES[domain]
        q = queries[seed % len(queries)]

        rel_docs = [corpus[d] for d in q["relevant_doc_ids"] if d in corpus]
        noise_docs = [corpus[d] for d in q["noise_doc_ids"] if d in corpus]

        # Assign higher relevance scores to relevant docs
        for doc in rel_docs:
            doc.relevance_score = round(random.uniform(0.78, 0.99), 3)

        all_docs = rel_docs + noise_docs
        random.shuffle(all_docs)

        return {
            "user_query": q["query"],
            "ground_truth_answer": q["ground_truth"],
            "correct_documents": rel_docs,
            "relevant_documents": rel_docs,
            "noise_documents": noise_docs,
            "all_documents": all_docs,
            "difficulty_level": 1,
            "num_hallucinations": random.randint(1, 2),
        }

    # ------------------------------------------------------------------
    # Task 2 — MEDIUM
    # ------------------------------------------------------------------

    def _generate_medium(self, domain: DomainType, seed: int) -> dict:
        random.seed(seed)
        corpus = _build_corpus(domain)
        queries = _QUERIES[domain]
        q = queries[seed % len(queries)]

        rel_docs = [corpus[d] for d in q["relevant_doc_ids"] if d in corpus]
        noise_docs = [corpus[d] for d in q["noise_doc_ids"] if d in corpus]

        # Ensure we have exactly 3 relevant + 3 noise for medium
        while len(rel_docs) < 3:
            extra = [v for k, v in corpus.items()
                     if k not in q["relevant_doc_ids"] and "NOISE" not in k]
            if extra:
                rel_docs.append(random.choice(extra))
            else:
                break
        while len(noise_docs) < 3:
            extra = [v for k, v in corpus.items() if "NOISE" in k]
            if extra:
                noise_docs.append(random.choice(extra))
            else:
                break

        rel_docs = rel_docs[:3]
        noise_docs = noise_docs[:3]

        for doc in rel_docs:
            doc.relevance_score = round(random.uniform(0.74, 0.97), 3)
        for doc in noise_docs:
            doc.relevance_score = round(random.uniform(0.28, 0.52), 3)

        all_docs = rel_docs + noise_docs
        random.shuffle(all_docs)

        return {
            "user_query": q["query"],
            "ground_truth_answer": q["ground_truth"],
            "correct_documents": rel_docs,
            "relevant_documents": rel_docs,
            "noise_documents": noise_docs,
            "all_documents": all_docs,
            "difficulty_level": 2,
            "num_hallucinations": random.randint(3, 5),
        }

    # ------------------------------------------------------------------
    # Task 3 — HARD (3 sub-queries across 3 domains)
    # ------------------------------------------------------------------

    def _generate_hard(self, seed: int) -> dict:
        random.seed(seed)
        domains = [DomainType.FINANCIAL, DomainType.MEDICAL, DomainType.LEGAL]
        random.shuffle(domains)

        sub_queries = []
        for i, dom in enumerate(domains):
            random.seed(seed + i + 1)
            sub_seed = seed + i + 1
            corpus = _build_corpus(dom)
            queries = _QUERIES[dom]
            q = queries[sub_seed % len(queries)]

            rel_docs = [corpus[d] for d in q["relevant_doc_ids"] if d in corpus]
            noise_docs = [corpus[d] for d in q["noise_doc_ids"] if d in corpus]

            all_docs = rel_docs + noise_docs
            random.shuffle(all_docs)

            # Middle sub-query is always "clean" (0 hallucinations) — agent should just APPROVE
            num_h = 0 if i == 1 else random.randint(2, 4)

            sub_queries.append({
                "user_query": q["query"],
                "ground_truth_answer": q["ground_truth"],
                "correct_documents": rel_docs,
                "relevant_documents": rel_docs,
                "noise_documents": noise_docs,
                "all_documents": all_docs,
                "domain": dom,
                "num_hallucinations": num_h,
                "is_clean": (i == 1),
            })

        return {
            "sub_queries": sub_queries,
            "difficulty_level": 3,
            "total_num_hallucinations": sum(s["num_hallucinations"] for s in sub_queries),
            # Convenience fields mirroring EASY/MEDIUM shape for first sub-query
            "user_query": sub_queries[0]["user_query"],
            "ground_truth_answer": sub_queries[0]["ground_truth_answer"],
            "correct_documents": sub_queries[0]["correct_documents"],
            "relevant_documents": sub_queries[0]["relevant_documents"],
            "noise_documents": sub_queries[0]["noise_documents"],
            "all_documents": sub_queries[0]["all_documents"],
            "num_hallucinations": sub_queries[0]["num_hallucinations"],
        }
