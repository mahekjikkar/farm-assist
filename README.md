# Farm Assist 🌾

**A Marathi assistant that tells a farmer in Maharashtra which government schemes they are
eligible for, why, and how to apply, with every answer backed by official scheme text.**

A farmer fills in a short profile (district, land, category, age...) and asks in Marathi, for
example *"मला ठिबक सिंचनासाठी अनुदान मिळेल का?"* (can I get a subsidy for drip irrigation?).
Farm Assist finds the matching schemes by meaning, checks eligibility with exact rules, and
answers in simple Marathi: which schemes apply, which don't and why, the benefits, the
documents needed and where to apply. If a deciding fact is missing, it asks one question. If
nothing matches, it says so instead of guessing.

![Python](https://img.shields.io/badge/Python-3.11-blue) ![FastAPI](https://img.shields.io/badge/FastAPI-ML%20service-009688) ![Node](https://img.shields.io/badge/Node.js-20-green) ![MongoDB](https://img.shields.io/badge/MongoDB-7-brightgreen) ![BGE-M3](https://img.shields.io/badge/Embeddings-BGE--M3-orange)

---

## What's inside

- **16 schemes** (9 central, 7 Maharashtra): PM-KISAN, Namo Shetkari, crop insurance, Kisan
  Credit Card, drip and sprinkler subsidy, farmer pension, soil health card, Agriculture
  Infrastructure Fund, farm mechanisation, Gopinath Munde accident relief, Magel Tyala solar
  pump, Baliraja free power, Magel Tyala farm pond, Dr. Babasaheb Ambedkar Krushi Swavalamban,
  Birsa Munda Krishi Kranti, Bhausaheb Fundkar orchard. Each has Marathi and English text,
  eligibility rules as data, documents, the official link, sources and a verification date.
- **Eligibility engine** in plain, tested code: *eligible*, *not eligible* (with the reason in
  Marathi), or *unknown* (with the missing fact), including Konkan-specific land limits.
- **Hybrid retrieval**: BGE-M3 multilingual embeddings plus character n-grams (robust to
  Marathi word endings), fused by rank.
- **Grounded answers**: a language model (Gemini by default) writes the Marathi answer from the
  retrieved records only; a check rejects any answer with a scheme or number not in the source,
  and falls back to a template built from official fields.
- **Evaluation**: 115 labelled questions, Recall@k / MRR / refusal metrics, and a quality gate
  in CI.
- **Web app**: a Marathi page that works on a phone, accounts by mobile number, application
  checklist, answer feedback, and a database search fallback if the ML service is down.

## Architecture

```mermaid
flowchart LR
    U[Farmer<br/>web page] -->|question + profile| B[Node / Express<br/>backend]
    B -->|POST /ask| M[Python FastAPI<br/>ML service]
    B <--> D[(MongoDB)]
    M --> E[Eligibility rules]
    M --> R[Hybrid retrieval<br/>BGE-M3 + char n-grams]
    M --> L[LLM writer<br/>+ grounding check]
    S[schemes.json] --> M
    S -->|seed| D
```

How one question is answered:

```mermaid
flowchart TD
    A[Question + profile] --> B[Add facts found in the question]
    B --> C[Retrieve schemes]
    C --> D{Good match?}
    D -- no --> N[Say no match,<br/>give the helpline]
    D -- yes --> E[Check eligibility rules]
    E --> F{All undecided<br/>for one missing fact?}
    F -- yes --> Q[Ask that one question]
    F -- no --> G[LLM writes the answer<br/>from the records only]
    G --> H{Schemes and numbers<br/>all in the sources?}
    H -- yes --> R[Answer + scheme cards<br/>+ sources]
    H -- no --> T[Template answer<br/>from official fields]
```

Every design choice and its reason is in **[docs/DESIGN.md](docs/DESIGN.md)**.

## Results

Measured with `python -m scripts.evaluate --retriever sparse --sweep` on 95 in-domain and 20
off-topic questions:

| Retriever | Recall@1 | Recall@3 | MRR | Off-topic refused | Real questions refused |
|---|---|---|---|---|---|
| Character n-grams (baseline) | 0.863 | 0.968 | 0.917 | 75% | 3.2% |
| Hybrid with BGE-M3 | run the command with `--retriever hybrid` | | | | |

The test questions were written alongside the data, so these numbers are optimistic; real
farmer questions from the query log should be added over time.

## Quick start

### With Docker (everything in one command)

```bash
git clone https://github.com/mahekjikkar/farm-assist.git
cd farm-assist
cp ml-service/.env.example ml-service/.env      # add GEMINI_API_KEY (free at aistudio.google.com)
cp backend/.env.example backend/.env            # set JWT_SECRET to a long random string
docker compose up --build
```

Open http://localhost:5000. The first start downloads BGE-M3 (about 2 GB) into a cache volume.
For a small, fast image without BGE-M3: `INSTALL_DENSE=false docker compose up --build` and set
`RETRIEVER=sparse` in `ml-service/.env`.

### Without Docker

```bash
# 1. ML service
cd ml-service
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dense.txt     # or requirements.txt for the no-download baseline
cp .env.example .env                      # add GEMINI_API_KEY; RETRIEVER=sparse to skip BGE-M3
uvicorn app.main:app --port 8000          # API docs at http://localhost:8000/docs

# 2. Backend (needs MongoDB running locally)
cd ../backend
npm install
cp .env.example .env                      # set JWT_SECRET
npm run seed                              # load the schemes into MongoDB
npm start                                 # http://localhost:5000
```

Without an API key, everything still works: answers use the template instead of the LLM.

## Tests and evaluation

```bash
cd ml-service && pip install -r requirements-dev.txt && python -m pytest      # 74 tests
python -m scripts.evaluate --retriever hybrid --sweep                          # retrieval quality
cd ../backend && npm test                                                      # 12 tests
```

CI (GitHub Actions) runs all tests and fails if Recall@3 drops below 0.90.

## API

**ML service** (`ml-service`, port 8000)

| Method | Path | Purpose |
|---|---|---|
| POST | `/ask` | `{question, profile}` → outcome (`answer`, `follow_up`, `no_match`, `none_eligible`), Marathi message, scheme cards with eligibility |
| POST | `/eligibility` | `{profile}` → eligibility for every scheme, no question needed |
| GET | `/schemes`, `/schemes/{id}` | Scheme data |
| GET | `/health` | Retriever, model, threshold, data version |

**Backend** (`backend`, port 5000)

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/api/ask` | optional | Ask a question; uses the saved profile when logged in |
| POST | `/api/auth/register`, `/api/auth/login` | – | Account by mobile number; returns a JWT |
| GET / PUT | `/api/auth/me`, `/api/auth/me/profile` | JWT | Read or update the farmer profile |
| GET | `/api/schemes`, `/api/schemes/:schemeId` | – | Scheme list and details |
| GET | `/api/schemes/eligible` | JWT | Every scheme checked against the saved profile |
| GET / PUT | `/api/applications` | JWT | The farmer's application checklist |
| POST | `/api/feedback` | optional | "Was this answer helpful?" |

## Project structure

```
farm-assist/
├── ml-service/                Python: eligibility, retrieval, grounded answers
│   ├── app/
│   │   ├── schemes.py         data model and validation
│   │   ├── eligibility.py     rules engine (eligible / not eligible / unknown)
│   │   ├── profile.py         farmer profile, unit conversion, facts from the question
│   │   ├── chunking.py        each scheme → 4 focused chunks
│   │   ├── retrieval.py       sparse, dense (BGE-M3), hybrid (RRF), optional re-ranker
│   │   ├── answer.py          prompt, grounding check, template fallback
│   │   ├── llm.py             Gemini and OpenAI-compatible clients
│   │   ├── pipeline.py        the per-question decision flow
│   │   └── main.py            FastAPI endpoints
│   ├── data/schemes.json      16 schemes with rules and sources
│   ├── eval/questions.jsonl   115 labelled test questions
│   ├── scripts/evaluate.py    Recall@k, MRR, refusal, threshold sweep
│   └── tests/
├── backend/                   Node/Express: accounts, profile, applications, feedback, web page
│   ├── src/                   app, routes, models, middleware, ML client
│   ├── public/                Marathi web page
│   ├── scripts/seed-schemes.js
│   └── tests/
├── docs/DESIGN.md             design decisions and reasons
├── experiments/               the first version's Llama fine-tuning notebook
├── docker-compose.yml
└── .github/workflows/ci.yml
```

## Data and limitations

- Scheme details were compiled on 28 December 2026 from official portals (PM-KISAN, PIB, RBI,
  myScheme, MSEDCL, MahaDBT, Zilla Parishad pages) and are listed per scheme. Schemes change:
  check `verified_on` and the sources before relying on an amount.
- The Marathi text needs review by a native speaker before real use.
- This is guidance, not an official decision: the final word is with the scheme's department.
  Kisan Call Centre: 1800-180-1551.

## Roadmap

- [ ] Measure hybrid retrieval with BGE-M3 and tune its threshold
- [ ] Native-speaker review of all Marathi text
- [ ] Add real farmer questions from the query log to the test set
- [ ] Fine-tune BGE-M3 on Marathi question → scheme pairs if real-question recall is low
- [ ] Voice input (Indic speech-to-text) and WhatsApp delivery
- [ ] More schemes, with a reminder when a scheme's data is over 6 months old

## Tech stack

**ML service:** Python, FastAPI, Pydantic, scikit-learn, sentence-transformers (BGE-M3), NumPy, httpx, Gemini API
**Backend:** Node.js, Express, MongoDB, Mongoose, zod, JWT, bcrypt
**Ops:** Docker Compose, GitHub Actions
