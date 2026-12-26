# DPR Shield

DPR Shield checks a Detailed Project Report (DPR) before a reviewer spends days on it. It finds figures that contradict each other, compares the report with the PM-DevINE guidelines, and shows the page and line behind every finding.

It is a prototype for the Ministry of Development of North Eastern Region (MDoNER) problem statement. It is not an official government website.

![The review screen: findings on the left, the DPR page with the evidence highlighted on the right](docs/review.png)

## What it does

| Area | What you get |
|---|---|
| **Contradictions** | Eight checks: total cost, cost table arithmetic, quantity × rate, funding shares, duration, budget amounts missing from the table, land purchase, and coordinates that fall in another state |
| **Checklist** | 27 items: 23 from the PM-DevINE guidelines, each with its clause number, and 4 good-practice items |
| **Risk** | A score built from visible rules, and a "what if this were fixed?" panel that reruns the same rules |
| **Schemes** | PM-DevINE 2.0, Schemes of NEC, PMGSY-IV and Jal Jeevan Mission 2.0, with the reason for each match |
| **Site** | A map, a check of the coordinates against the stated state, and national parks within 60 km |
| **Ask** | Questions answered from the document, with page references |
| **AI guard** | Every sentence an AI model writes is looked up in the document. Sentences that fail are struck out with the reason |
| **Decision** | The reviewer records a decision and a reason. The app suggests a next step but never approves a project |
| **Export** | A review note as PDF and all findings as CSV |

It reads PDF, DOCX and TXT files, and scanned PDFs when Tesseract is installed. The interface is in English, Hindi and Assamese. Findings stay in English.

## Run it

You need Python 3.10 or newer and Node.js 20.19 or newer.

```bash
python start.py
```

Open http://localhost:8000. The first run installs everything and takes a few minutes.

| Account | Password | Can do |
|---|---|---|
| `reviewer@demo.local` | `review123` | Upload, review, decide |
| `admin@demo.local` | `admin123` | Everything, including deleting any document |
| `viewer@demo.local` | `view123` | Read only |

With Docker instead:

```bash
docker compose up --build
```

### Turn on the AI model (optional)

Without a key, the checks all work, and summaries and answers quote the document directly. To add AI-written summaries and answers, copy `.env.example` to `.env` and set two lines:

```bash
LLM_PROVIDER=groq        # or gemini, huggingface, custom
LLM_API_KEY=your-key
```

With a key set, passages from the DPR are sent to that provider. For confidential reports, leave it off or use `custom` with a model on your own server.

### Scanned PDFs (optional)

Install [Tesseract](https://tesseract-ocr.github.io/tessdoc/Installation.html). The Docker image already has it, with Hindi and Assamese.

## Five-minute demo

1. Sign in as the reviewer and add all four sample reports.
2. Open **Greater Mawkyrwat Rural Water Supply Scheme**. It has seven planted contradictions, and the app finds all seven.
3. In **Contradictions**, click the yellow page tags. The table rows add up to 47.20 crore, but the printed total is 48.60.
4. In **Site**, the report says Meghalaya but its coordinates are in Assam.
5. In **Risk**, tick a few fixes and watch the score fall.
6. Open **Kumarghat Community Health Centre**. It is complete, and nothing is flagged.
7. Upload the same file twice. The result is identical, because the checks use no random numbers.

## How it works

```mermaid
flowchart LR
  A[PDF, DOCX or TXT] --> B[Extract pages, rows and headings]
  B --> C[Facts with page and quote]
  C --> D[Contradictions]
  C --> E[Checklist]
  C --> F[Schemes and site]
  D & E & F --> G[Risk and suggested next step]
  B --> H[Search index]
  H --> I[AI model, optional]
  I --> J[AI guard]
  J --> K[Reviewer]
  G --> K
```

The rules decide the findings. The AI model only writes commentary, and the guard checks it.

| Folder | Contents |
|---|---|
| `backend/app/analysis` | Extraction, facts, checks, risk, schemes, site |
| `backend/app/ai` | Search, AI client, guard, question answering |
| `backend/app/data` | Checklist, schemes, parks and place names. Edit these files to change the rules |
| `frontend/src` | React and TypeScript interface |
| `ragshield` | The RAGShield environment, used to test the guard |
| `scripts` | Sample generator and guard benchmark |

Data is kept in SQLite under `storage/`, so documents and decisions survive a restart. The API reference is at http://localhost:8000/docs.

## How well the guard works

Errors were planted in correct sentences and the guard had to find them. The RAGShield sentences and errors come from that project's own generator, using seeds that were not used for tuning.

| Test set | Sentences | Planted errors caught | Correct sentences wrongly flagged |
|---|---|---|---|
| RAGShield: finance, medical, legal | 5,400 | 96.9% | 0.0% |
| Sample DPR sentences, altered | 165 | 98.6% | 0.0% |
| Paraphrased claims, written by hand | 56 | 92.9% | 7.1% |

The first two rows are the easy case, because correct sentences are copied word for word. The third is closer to real AI output, but it is small and was used during tuning. Run `python scripts/evaluate_guard.py` to repeat the test.

## What came from where

| Repository | What was kept | What was replaced |
|---|---|---|
| [DPR_new](https://github.com/xemorph64/DPR_new) | FastAPI and React structure, PyMuPDF extraction, specialist AI reviewers, document chat | The hardcoded "Approve" report shown when the AI key failed, the simulated map check, and fixed dashboard numbers |
| [DPR_MIBCS](https://github.com/RehanScripts/DPR_MIBCS) | Checklist scoring, risk areas, what-if idea, scheme matching, site check, Hindi and Assamese | Scores made with `Math.random()`, simulated machine-learning models, and unverified scheme and cost data |
| [ragshield](https://github.com/rehan-03/ragshield) | The environment itself, and its verify, flag, rewrite, approve, reject and escalate actions | Nothing. Only its machine-specific upload notes were removed from the README |

## Limits

- **PM-DevINE 2.0 guidelines:** the Cabinet approved PM-DevINE 2.0 on 9 December 2026. Its operational guidelines had not been found by 26 December 2026, so the checklist and the ₹20 crore to ₹500 crore range come from the earlier PM-DevINE guidelines.
- **Text rules:** the checklist finds statements, not proof. "Met" means the report says it, not that the certificate is real.
- **Tested documents:** the rules were tuned on four short samples, three of them written for this project. Test it on real DPRs before trusting it.
- **Risk points** are judgement written as rules. They are not a trained model or a probability.
- **Parks** are drawn as circles of the right area, not legal boundaries. Wildlife sanctuaries are not included.
- **Scans:** OCR can misread ₹ as a digit, so findings on scanned pages say so.
- **Translations** in Hindi and Assamese need a check by a native speaker.
- **Before real use:** set `DEMO_USERS=false`, remove the demo accounts and add real ones with `python -m app.users` (run it in `backend/`), and serve the app over HTTPS.

## Development

```bash
# Backend with reload, on port 8000
cd backend
pip install -r requirements-dev.txt
uvicorn app.main:app --reload

# Frontend with reload, on port 5173, in a second terminal
cd frontend
npm install
npm run dev

# Tests
cd backend && python -m pytest
```

## Sources and licences

- Checklist: [revised PM-DevINE guidelines, MDoNER](https://www.mdoner.gov.in/static/uploads/2025/08/212e32ea106573011bcd53896fd42ced.pdf)
- Schemes: official links for each scheme are in `backend/app/data/schemes.json` and on the Schemes page
- Place names: [GeoNames](https://www.geonames.org), CC BY 4.0
- Map tiles: [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors
- PDF reading: PyMuPDF, which is AGPL-3.0 or commercial. This matters if you plan to sell or host a closed-source version

This repository has no licence file yet. The team should agree on one before others reuse the code.
