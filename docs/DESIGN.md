# Farm Assist: design and decisions

This document explains how Farm Assist is built and **why** each choice was made. Each
decision lists what was chosen, the reason, the alternatives considered, and what it costs.

## 1. Problem statement

> A Marathi voice-and-text assistant that tells a farmer in Maharashtra which government
> schemes they are **eligible** for, why, and how to apply, with every answer backed by
> official scheme text.

The first version was a "multilingual farmer scheme recommendation system", but it did not
recommend anything for a specific farmer: it matched a question to the most similar scheme
text, without checking whether the farmer qualified. The new statement adds three things:

| Change | Why it matters |
|---|---|
| Eligibility first | Whether a farmer qualifies depends on who they are (land, category, age, district), not on how they phrase the question. That is what makes it a recommendation. |
| Grounded answers | A wrong amount or condition costs a farmer money or a wasted trip. Every fact must trace to a source. |
| Next step | The answer ends with documents and where to apply, so the farmer can act. |

Voice works through the browser (D23). WhatsApp is planned (section 7), not built yet.

## 2. Requirements and constraints

**Must do:** take a Marathi (or English) question; know the facts that decide eligibility; return
the matching schemes with eligibility, benefits, documents and how to apply; say "no match" for
off-topic questions; ask one question when a deciding fact is missing.

**Must do well:** correct above all; honest when unsure; a few seconds per answer; free or
nearly free to run; works on a basic phone browser.

**Constraints:** a student budget, no GPU needed for serving, a small team, and no original
data files (the first version's spreadsheets were not in the repository, so the data was
rebuilt from official sources).

## 3. Splitting the problem into jobs

The key design rule: **use plain code where a job has an exact answer, and ML only where
human language is messy.**

| Job | Approach | Why |
|---|---|---|
| Understand the question | Retrieval (ML embeddings + character n-grams) | Farmers phrase things in endless ways and mix Marathi and English |
| Know the farmer | Form first; simple pattern matching for facts in the question | Most of it is just asking; patterns cannot invent a land size |
| Find related schemes | Search by character pieces, plus BGE-M3 when switched on | Must survive word endings and different wording |
| Check eligibility | **Rules in code** | "Land up to 2 hectares" has one right answer |
| Write the answer | Language model, checked, with a template fallback | Natural Marathi is what LLMs do well; the check keeps it honest |
| Deliver | Web page (WhatsApp later) | Ordinary software |

## 4. Architecture

```mermaid
flowchart LR
    U[Farmer<br/>web page] -->|question + profile| B[Node / Express<br/>backend]
    B -->|POST /ask| M[Python FastAPI<br/>ML service]
    B <--> D[(MongoDB<br/>users, applications,<br/>feedback, query log,<br/>scheme copy)]
    M --> E[Eligibility rules]
    M --> R[Search<br/>character n-grams,<br/>optional BGE-M3]
    M --> L[LLM writer<br/>+ grounding check]
    S[schemes.json<br/>single source of truth] --> M
    S -->|npm run seed| D
    B -. ML service down .-> D
```

**One question, step by step** (`ml-service/app/pipeline.py`):

1. Merge facts found in the question into the form profile (form values win).
2. Retrieve candidate schemes; roll chunk hits up to schemes.
3. If the best match is below the threshold, answer "no matching scheme" and give the
   Kisan Call Centre number.
4. Run the eligibility rules on the top schemes. Ruled-out schemes are listed with the reason.
5. If every remaining scheme is undecided because one fact is missing, ask that one question.
6. Otherwise write the answer from the chosen schemes only, and check it before sending.

## 5. Decisions

### D1. Curated, structured scheme data as the single source of truth

**Decision.** `ml-service/data/schemes.json`: 16 schemes (7 central, 9 Maharashtra), each with
Marathi and English text, eligibility **rules as data**, documents, how to apply, the official
link, source URLs and a `verified_on` date. It is validated with Pydantic at startup.

**Why.** Retrieval and answers can only be as correct as the data. Writing eligibility as
fields (`land_ha_max: 2.0`) instead of prose lets code apply it exactly. Sources and dates let
anyone re-check a fact. Validation at startup turns a typo into a startup error instead of a
wrong answer.

**Alternatives.** Scrape portals at query time (fragile, slow, pages change); keep only free
text (rules can't be applied by code); a database as the master copy (harder to review
changes; JSON diffs are readable in a pull request).

**Trade-off.** Someone must update the file when schemes change. Marathi text was written for
this project and is marked `needs_marathi_review`. Two schemes use secondary sources for
benefit ceilings and are marked so.

### D2. Eligibility is decided by plain code, with three outcomes

**Decision.** `app/eligibility.py` returns `eligible`, `not_eligible` (with Marathi reasons) or
`unknown` (with the missing facts).

**Why.** Eligibility has exact answers, so a model would only add risk. Code is testable: 32
eligibility test cases check each rule. The third value, `unknown`, is what lets the assistant
ask instead of guess.

**Alternatives.** Ask the LLM "is this farmer eligible?" (can be confidently wrong, can't be
unit-tested); two-valued yes/no (forces a guess when a fact is missing).

**Trade-off.** Rules written as data only cover conditions the schema knows (land, category,
age, district, water source, pump size, tax and government-job exclusions). Rarer conditions
stay in the text and are shown to the farmer, not checked.

### D3. Konkan-specific land limits, decided only when the answer is certain

**Decision.** Some schemes have different land limits in the Konkan division. If the district
is unknown, the rule is applied only when both regions give the same result; otherwise the
district becomes the missing fact.

**Why.** A farmer in Ratnagiri with 0.3 hectares qualifies for a farm pond; the same farmer in
Pune does not. Guessing the region would be wrong for one of them.

### D4. The profile comes from a form; the question only fills gaps

**Decision.** The farmer fills a short form (district, land with a unit picker in acres,
hectares or guntha, category, age...). Regular expressions also pick facts out of the question
("३ एकर", "आदिवासी", "३५ वर्षांचा"), but only for fields the form leaves empty.

**Why.** Form values are deliberate; the form wins. Pattern matching is free, instant, tested,
and cannot invent a number. Units are converted in one place (1 hectare = 2.471 acres, 40 guntha
= 1 acre) because farmers think in acres and guntha while scheme rules use hectares.

**Alternatives.** An LLM extracting the profile from free text (costly per request and can
hallucinate values); a long chat to collect every fact (tiring for the farmer).

### D5. Each scheme is split into four chunks

**Decision.** Overview, benefits, eligibility, and how-to-apply chunks, each starting with the
scheme name; URLs left out. 16 schemes become 64 chunks.

**Why.** One vector per whole scheme blurs details: a question about documents competes with
the whole description. Starting every chunk with the scheme name keeps each piece tied to its
scheme. URLs only add noise.

### D6. Character n-grams by default; hybrid with BGE-M3 for real use

**Decision.** The default, `RETRIEVER=sparse`, needs no download, so anyone can run the project in
minutes. `RETRIEVER=hybrid` is stronger and recommended for real use (section 6). It combines BGE-M3 dense vectors with TF-IDF over character
2- to 4-grams using Reciprocal Rank Fusion (k = 60). `dense` alone is also available.

**Why.**
- **BGE-M3** is a strong open multilingual embedding model (100+ languages including Marathi,
  inputs up to 8,192 tokens), so a Marathi question can match by meaning.
- **Character n-grams** catch exact terms (scheme names, "PMFBY", "७/१२") and survive Marathi
  inflection: "सिंचन", "सिंचनासाठी" and "सिंचनाचे" share most of their character pieces. It also
  needs no download, so it is the baseline, the CI default and the fallback if BGE-M3 cannot
  load.
- **Rank fusion** needs no tuning to make two different score scales comparable.

**Alternatives.** Dense only (misses exact names); word-level BM25 (fails on inflected
Marathi words); a paid embedding API (cost, data leaves the system).

### D7. A separate confidence score for the "no match" decision

**Decision.** Every hit has a `score` (used for ranking) and a `confidence` (a real cosine
similarity) used for the threshold. In hybrid mode the confidence is the BGE-M3 cosine.

**Why.** A fused rank score says where a result sits in the list, not how relevant it is: the
top result of a nonsense question still gets the top rank score. Putting a threshold on rank
scores would be meaningless. (This was a bug in the first draft of this design; it was found
while reading the evaluation numbers.)

**Threshold.** Chosen with `scripts/evaluate.py --sweep`, which tries every observed score and
picks the one that maximises off-topic refusals minus twice the false refusals. Refusing a real
farmer question is weighted as twice as bad, because a shown-but-unrelated scheme is clearly
labelled, while a refusal leaves the farmer with nothing. Cross-validation (choose on four fifths,
measure on the last fifth) checks that the threshold is not just fitted to its own questions.

**Relative cutoff.** Schemes scoring below 0.7 of the best match are dropped. With the default search
this shows 1.3 schemes per answer instead of 1.6 and loses no correct one. It was tuned on the
default search; BGE-M3 scores sit closer together, so there it removes little.

### D8. No vector database, and no FAISS file

**Decision.** Vectors are kept in memory as a NumPy matrix and searched exactly.

**Why.** 64 chunks take well under a millisecond to search exactly, and BGE-M3 encodes them at
startup in seconds. A vector database or an approximate index (FAISS IVF/HNSW, Qdrant) adds a
service and accuracy loss that only pay off at hundreds of thousands of vectors. Eligibility
filters run in code, so database-side filtering is not needed either.

**When to change.** Past about 50,000 chunks (all states, all departments), move to FAISS HNSW
or a vector database.

### D9. Retrieve first, then filter by eligibility

**Decision.** Relevance is computed first; the rules then sort relevant schemes into possible
and ruled out.

**Why.** Filtering first would silently hide a scheme the farmer asked about by name. Retrieving
first lets the reply start with "you asked about X, you don't qualify because ...". Every reply
leads with that note when a relevant scheme was ruled out.

### D10. One follow-up question at a time

**Decision.** When the top schemes are undecided, the assistant asks about the single missing
fact that would settle the most of them (ties broken by a fixed priority: land, category,
district, age...). The web page asks it in
place, with "I don't know" as an answer (D21). If the scheme the farmer asked about is already ruled
out, no question is asked.

**Why.** One clear question is easier for a farmer than a list, and the field chosen is the one
with the most effect.

### D11. A hosted language model writes the Marathi answer

**Decision.** Google Gemini (`gemini-2.5-flash` by default, free tier) via a small HTTP client,
temperature 0.2, JSON output. Any OpenAI-compatible API (Groq, OpenRouter, a local Ollama) can
be used instead by setting `LLM_PROVIDER=openai_compat`.

**Why.** Large hosted models write much better Marathi than a 1B model, cost nothing at this
scale on a free tier, and need no GPU. Plain HTTP (httpx) instead of vendor SDKs keeps
dependencies small and makes the call easy to mock in tests. The API key goes in a header,
never in the URL, so it does not end up in logs. Low temperature because the job is faithful
restatement, not creativity.

**Trade-off.** Questions are sent to a third-party API. The service works without any key (see
D12), so a deployment that must keep data in-house can run template-only or a local model.

### D12. Every generated answer is checked, with a safe fallback

**Decision.** Before an LLM answer is shown, two checks run (`app/answer.py`):
1. It may only mention schemes it was given.
2. Every number in it (rupees, %, hectares, ages) must appear in the source records or the
   question. Devanagari and ASCII digits are normalised, and list numbering is ignored.

If either check fails, the model times out, or no key is set, the farmer gets a template
answer built only from the official fields.

**Why.** Numbers are where a wrong answer costs a farmer money, and a number-level check is
exact and explainable. The template is less fluent but cannot be wrong about the facts.

**Alternatives.** Trust the model (unsafe); a second LLM as judge (costly, itself fallible); an
NLI model for claim checking (heavier; a possible next step for non-numeric claims).

### D13. Answers name their sources

Each scheme card shows source links and the date they were checked, plus a link to the official
application portal. The page footer says that schemes change and gives the Kisan Call Centre
number (1800-180-1551).

### D14. The fine-tuned 1B model leaves the serving path

**Decision.** The Llama 3.2 1B QLoRA model from the first version is not used. Its notebook is
kept in `experiments/`.

**Why.** Facts should come from retrieval, not model memory. The 1B model produced fluent but
wrong details (wrong bank names in its own sample output), trained for about half an epoch,
and its evaluation was not valid (BLEU/ROUGE on training rows; ROUGE's default tokenizer drops
Devanagari, so the near-zero ROUGE said nothing about quality).

**When fine-tuning comes back.** In this order, and only if the test set shows the need:
1. Fine-tune **the retriever** (BGE-M3) on Marathi question → correct-scheme pairs. This
   usually gives the biggest gain.
2. Fine-tune an answer model on (question + retrieved records → grounded answer) examples, so it
   learns to answer from the text, not from memory.

### D15. A labelled test set and a quality gate in CI

**Decision.** `ml-service/eval/questions.jsonl`: 95 in-domain Marathi and English questions
labelled with the correct schemes, and 20 off-topic questions that must be refused.
`scripts/evaluate.py` reports Recall@1, Recall@3, MRR, off-topic refusal and false refusal. CI
fails if sparse Recall@3 drops below 0.90.

**Why.** Without measurement, no change can be shown to help. The gate stops a data or code
change from quietly making search worse.

**Second set.** `eval/heldout.jsonl` has 30 questions in looser, everyday Marathi. It exposed a gap the
main set hid (section 6).

**Caveat.** Both sets were written during development, so the scores are optimistic. Real questions from the
query log (D17) should replace them over time.

### D16. Two services, joined by one HTTP call

**Decision.** Python (FastAPI) for ML; Node (Express) for the web app, accounts and storage.

**Why.** The ML stack is Python-only; the web side already existed in Node. One HTTP contract
lets each be deployed, restarted and scaled on its own, and the heavy ML service can run on
different hardware. FastAPI validates every request and documents itself at `/docs`.

**Trade-off.** One more network hop and one more service to run. Docker Compose runs both with
one command.

### D17. Backend changes and why

| Change | Why |
|---|---|
| Login by mobile number, not name | Names repeat in a village; mobile numbers don't |
| Typed profile (numbers, booleans, fixed category list) | The rules need exact values, not "2 acre" strings |
| JWT tokens expire (7 days by default) | A leaked token should not work forever |
| Rate limit on login and register | Slows password guessing |
| Input validation with zod on every body; unknown fields rejected | Handlers only see clean, typed input |
| CORS limited to configured origins | The old `origin: "*"` let any website call the API |
| Fallback search uses MongoDB `$text` (language `none`), not `new RegExp(userInput)` | The old regex was built from raw input: regex injection and slow-pattern risk |
| Fallback only when the ML call fails, with a clear note that eligibility was not checked | Graceful degradation without pretending |
| 25-second timeout on the ML call (`AbortSignal.timeout`) | A hung ML service cannot hold requests forever |
| Query log without profile details | Enough to improve search; less personal data stored |
| Feedback on answers ("was this helpful?") | Finds bad answers to turn into test cases |
| Applications as the farmer's own checklist (interested / applied / approved / rejected), unique per farmer and scheme in the database | The real application happens on the official portal |
| App split into `app.js` (no side effects) and `server.js` | Tests drive the app without a network or database |

### D18. A plain HTML page, no framework

**Decision.** `backend/public/`: one HTML page, one CSS file, one script. Marathi labels, large
text, works on a phone, fonts served from the project itself. The profile is saved only in the browser (guarded `localStorage`).

**Why.** A small page loads fast on rural connections and has nothing to build. Keeping the
profile in the browser avoids storing personal data for anonymous users.

### D19. Docker Compose, a model cache, and CI

**Decision.** `docker compose up --build` starts MongoDB, the ML service, a one-off seed job
and the backend. If switched on, BGE-M3 is downloaded once into a named volume. GitHub Actions runs
the Python tests, the quality gate and the Node tests, then starts the whole system with real
MongoDB and checks it, including with the ML service stopped. A separate workflow measures BGE-M3
when search code, data or questions change.

**Why.** One command to run means anyone can try it. Caching the model avoids a 2 GB download
on every restart. The main CI needs no model download or API key, so it is fast and free.

### D20. "Confirm at the office" for borderline cases

**Decision.** A scheme can carry `confirm` rules (a range of land or age plus a Marathi note). Inside
that range the result is `unknown`, with the note shown.

**Why.** Some conditions depend on something the profile doesn't hold, and some sources disagree. A new
well needs 0.40 hectares while well repair needs less, and sources give different minimum ages for
accident relief. "Eligible" and "not eligible" would both be guesses.

### D21. "I don't know" is an answer

**Decision.** The page sends the facts the farmer skipped (`skipFields`), and they are not asked again.

**Why.** Version 2 asked the same question forever. Skipped facts stay unknown, so the scheme is shown
as "needs information", never as eligible.

### D22. Question first, results as a register

**Decision.** The question box and microphone are the first thing on the screen. The profile fills
itself in from the follow-up answers. Results are ruled rows like a 7/12 land extract, and each verdict
has an icon, a word and a color.

**Why.** A nine-field form before the first answer asks for effort before giving value. Rows are quick
to scan, and the layout is familiar to a landowner. The icon and word keep the verdict clear for people
who can't tell the colors apart. The gender field was removed because no rule used it.

### D23. Voice through the browser

**Decision.** Speech input and reading aloud use the browser's built-in features (`mr-IN`). The
microphone is hidden where unsupported, and typing always works.

**Why.** It is free and needs no server or model. **Trade-off:** Chrome sends the audio to Google, which
the page says when listening starts. Quality with rural accents is unknown: it was tested with
simulated speech only. An Indic speech model on our own server is the alternative if it proves weak.

## 6. Evaluation

Every search design was run on the same questions, on GitHub's servers
([workflow](../.github/workflows/benchmark.yml), [raw numbers](benchmarks)).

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
  For real use, switch on hybrid (D6).
- **All designs wrongly refuse about 1 in 4 or 5 everyday questions.** This is the biggest open problem.
- The everyday set is small, so one question moves a score by about 4 points.
- These questions were written during development, not collected from farmers. Expect lower scores in real use.
  The default search's list of loanwords (सबसिडी → अनुदान) was written alongside the everyday set, so its
  refusal score there is flattered.
- Version 1's own data was never in the repository, so all designs search today's data.

**Why hybrid is recommended over BGE-M3 alone.** It is best on the larger set. On the everyday set it is
one question behind, which is too few to decide on.

**Why thresholds were not lowered for the everyday set.** That would tune them on the questions meant to
check them. More real questions are needed first.

## 7. Known limits and next steps

1. **Review the Marathi text** with a native speaker and re-verify every amount against its
   source (`verified_on`).
2. **Refuse fewer real questions** in everyday wording (section 6).
3. **Grow the test set from real questions** in the query log, especially no-match ones.
4. **Fine-tune BGE-M3** on question → scheme pairs if Recall@3 on real questions is low.
5. **Test voice with real speakers**, and add **WhatsApp** delivery.
6. **More schemes** (horticulture, animal husbandry, fisheries, district schemes), with a
   scheduled job that flags schemes whose `verified_on` is older than 6 months.
7. **Claim-level checking** for non-numeric facts (an NLI model), beyond the number check.
