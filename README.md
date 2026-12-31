# Farm Assist 🌾

**A Marathi assistant that tells a farmer in Maharashtra which government schemes they are
eligible for, why, and how to apply, with every answer backed by scheme data with listed sources.**

![A farmer asks about a pension in Marathi, answers four short questions, sees they are eligible, then checks all 16 schemes](docs/media/demo.gif)

*Real screen recording, in Marathi with English captions. [Sharper MP4 version](docs/media/demo.mp4).*

![Python](https://img.shields.io/badge/Python-3.11-blue) ![FastAPI](https://img.shields.io/badge/FastAPI-ML%20service-009688) ![Node](https://img.shields.io/badge/Node.js-20-green) ![MongoDB](https://img.shields.io/badge/MongoDB-7-brightgreen) ![CI](https://github.com/mahekjikkar/farm-assist/actions/workflows/ci.yml/badge.svg)

---

## What it does

1. The farmer types or speaks a question in Marathi: *"शेतकऱ्यांना पेन्शन मिळते का?"* (do farmers get a pension?).
2. Search finds the matching schemes. If nothing matches, it says so and gives the helpline.
3. Rules in code decide *eligible*, *not eligible* (with the reason) or *needs information*.
   If a deciding fact is missing, it asks one short question, and "I don't know" is a valid answer.
4. The answer lists benefits, documents, how to apply, sources, and the date they were checked.

The farmer can also skip the question and check all **16 schemes** (7 central, 9 Maharashtra) at once.

## How the project got here

### Version 1: a search demo

A notebook that searched schemes with BGE-M3 and wrote answers with a fine-tuned Llama 3.2 1B
model, plus a Node API. It had no web page, so there is no screenshot of it.

**Where it broke**

- It never checked whether the farmer qualified for a scheme.
- The small model wrote fluent Marathi with wrong facts, such as wrong bank names in its own sample output.
- Its scores meant little: they came from training rows, and the ROUGE tool ignored Marathi letters.
- The backup search looked for the whole question as one exact phrase, and found the right scheme
  for 1 of 95 test questions.

### Version 2: correct, but hard to use

Eligibility rules, verified answers, a test set and a first web page. Using it the way a farmer would showed new problems:

| | Version 2 | Version 3 |
|---|---|---|
| **First screen.** Version 2 put a nine-field form before the question. Now the question and the microphone come first. | <img src="docs/media/v2-first-screen.png" width="260" alt="Version 2: a long form fills the phone screen"> | <img src="docs/media/v3-first-screen.png" width="260" alt="Version 3: one large question box with a microphone button"> |
| **Missing fact.** Version 2 sent the farmer back up to the form, and asked again forever if they didn't know. Now the question is answered in place, or skipped. | <img src="docs/media/v2-follow-up.png" width="260" alt="Version 2: the age field is highlighted inside the long form"> | <img src="docs/media/v3-follow-up.png" width="260" alt="Version 3: one question with an answer box and an I don't know option"> |

### Version 3: what was fixed

| What broke in version 2 | Fix |
|---|---|
| "I don't know" repeated the same question forever | Skipped facts are remembered; the scheme is shown as "needs information" |
| Accident relief did not mention the 30-day claim deadline | Added to how to apply |
| Farmers with 0.20 to 0.40 hectares were told they could get a new well | They are now told to confirm at the office, because a new well needs 0.40 hectares |
| Amounts were shown even where sources disagree | Removed, or marked "confirm at the office" |
| Asking about a scheme you don't qualify for could lead to a question about a different scheme | The scheme asked about is answered first |
| The default setup downloaded a 2.3 GB model | The default now needs no download; BGE-M3 is optional |
| BGE-M3 had never been measured | Measured on GitHub's servers ([results](#results)) |
| Tests used a stand-in for MongoDB | CI now starts the whole system with real MongoDB, and also tests it with the ML service stopped |

New in version 3: voice input, reading answers aloud, and checking every scheme at once.

![Version 3 on a computer](docs/media/v3-home.png)

## Architecture

```mermaid
flowchart LR
    U[Farmer<br/>web page] -->|question + profile| B[Node / Express<br/>backend]
    B -->|POST /ask| M[Python FastAPI<br/>ML service]
    B <--> D[(MongoDB)]
    M --> E[Eligibility rules]
    M --> R[Search<br/>character n-grams,<br/>optional BGE-M3]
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

Every search design was run on the same questions, on GitHub's servers
([workflow](.github/workflows/benchmark.yml), [raw numbers](docs/benchmarks)).

**Main test set** (95 farmer questions, 20 off-topic):

| Search | Right scheme first | In top 3 | Off-topic refused | Real questions wrongly refused |
|---|---|---|---|---|
| Version 1 backup search (exact phrase) | 1% | 1% | – | – |
| Version 1 main search (BGE-M3, one vector per scheme) | 76% | 95% | – | – |
| Character n-grams (**default**, no download) | 86% | 97% | 75% | 4% |
| BGE-M3, four chunks per scheme | 88% | 97% | 90% | 2% |
| Hybrid of both | **92%** | **99%** | 85% | 2% |

**Everyday wording** (24 farmer questions, 6 off-topic, written later in looser language):

| Search | Right scheme first | In top 3 | Off-topic refused | Real questions wrongly refused |
|---|---|---|---|---|
| Character n-grams (**default**) | 54% | 79% | 83% | 25% |
| BGE-M3, four chunks per scheme | **75%** | **92%** | 100% | 25% |
| Hybrid of both | 71% | 88% | 100% | 21% |

What this shows:

- **The default search is weaker on everyday wording.** It is the default because it runs anywhere.
  For real use, switch on hybrid (see below).
- **All designs wrongly refuse about 1 in 4 or 5 everyday questions.** This is the biggest open problem.
- The everyday set is small, so one question moves a score by about 4 points.
- These questions were written during development, not collected from farmers. Expect lower scores in real use.
  The default search's list of loanwords (सबसिडी → अनुदान) was written alongside the everyday set, so its
  refusal score there is flattered.
- Version 1's own data was never in the repository, so all designs search today's data.

## Quick start

### With Docker (everything in one command)

```bash
git clone https://github.com/mahekjikkar/farm-assist.git
cd farm-assist
cp ml-service/.env.example ml-service/.env      # add GEMINI_API_KEY (free at aistudio.google.com)
cp backend/.env.example backend/.env            # set JWT_SECRET to a long random string
docker compose up --build
```

Open http://localhost:5000. To use the stronger hybrid search (downloads BGE-M3, about 2.3 GB, once), set
`RETRIEVER=hybrid` in `ml-service/.env` and run `INSTALL_DENSE=true docker compose up --build`.

### Without Docker

```bash
# 1. ML service
cd ml-service
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt           # requirements-dense.txt for BGE-M3
cp .env.example .env                      # add GEMINI_API_KEY; RETRIEVER=hybrid for BGE-M3
uvicorn app.main:app --port 8000 --env-file .env   # API docs at http://localhost:8000/docs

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
cd ml-service && pip install -r requirements-dev.txt && python -m pytest      # 79 tests
python -m scripts.evaluate --retriever sparse --sweep                          # search quality
cd ../backend && npm test                                                      # 13 tests
```

With the Docker setup running, `python scripts/smoke_test.py` checks the whole system.

CI (GitHub Actions) runs all of these with real MongoDB, and fails if Recall@3 drops below 0.90.

## API

**ML service** (`ml-service`, port 8000)

| Method | Path | Purpose |
|---|---|---|
| POST | `/ask` | `{question, profile, skip_fields}` → outcome (`answer`, `follow_up`, `no_match`, `none_eligible`), Marathi message, scheme cards with eligibility |
| POST | `/eligibility` | `{profile}` → every scheme, grouped by eligibility |
| GET | `/schemes`, `/schemes/{id}` | Scheme data |
| GET | `/health` | Retriever, model, threshold, data version |

**Backend** (`backend`, port 5000)

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/api/ask` | optional | Ask a question; uses the saved profile when logged in |
| POST | `/api/auth/register`, `/api/auth/login` | – | Account by mobile number; returns a JWT |
| GET / PUT | `/api/auth/me`, `/api/auth/me/profile` | JWT | Read or update the farmer profile |
| GET | `/api/schemes`, `/api/schemes/:schemeId` | – | Scheme list and details |
| POST | `/api/schemes/check` | – | Every scheme checked against the profile sent; nothing is stored |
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
│   ├── eval/heldout.jsonl     30 everyday-wording questions
│   ├── scripts/evaluate.py    Recall@k, MRR, refusal, threshold sweep
│   ├── scripts/benchmark.py   version 1 and 2 search designs, side by side
│   └── tests/
├── backend/                   Node/Express: accounts, profile, applications, feedback, web page
│   ├── src/                   app, routes, models, middleware, ML client
│   ├── public/                Marathi web page
│   ├── scripts/seed-schemes.js
│   └── tests/
├── docs/                      design decisions, benchmark numbers, demo media
├── scripts/smoke_test.py      end-to-end check of the running system
├── experiments/               the first version's Llama fine-tuning notebook
├── docker-compose.yml
└── .github/workflows/         tests, full-system check, search benchmark
```

## Data and limitations

- Scheme details were compiled on 28 December 2026 and partly corrected on 31 December 2026, from official portals (PM-KISAN, PIB, RBI,
  myScheme, MSEDCL, MahaDBT, Zilla Parishad pages) and are listed per scheme. Schemes change:
  check `verified_on` and the sources before relying on an amount.
- Facts were compared with published extracts of those sources, not with every original document.
- Voice uses the browser's own speech service (Chrome sends the audio to Google). It has been tested with
  simulated speech only, not with real voices or accents. The microphone is hidden where unsupported.
- The Marathi text needs review by a native speaker before real use.
- This is guidance, not an official decision: the final word is with the scheme's department.
  Kisan Call Centre: 1800-180-1551.

## Roadmap

- [ ] Refuse fewer real questions asked in everyday wording
- [ ] Native-speaker review of all Marathi text
- [ ] Add real farmer questions from the query log to the test set
- [ ] Fine-tune BGE-M3 on Marathi question → scheme pairs if real-question recall is low
- [ ] Test voice with real speakers; WhatsApp delivery
- [ ] More schemes, with a reminder when a scheme's data is over 6 months old

## Tech stack

**ML service:** Python, FastAPI, Pydantic, scikit-learn, sentence-transformers (BGE-M3), NumPy, httpx, Gemini API
**Backend:** Node.js, Express, MongoDB, Mongoose, zod, JWT, bcrypt
**Ops:** Docker Compose, GitHub Actions
