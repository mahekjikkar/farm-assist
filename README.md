# Farm Assist 🌾

**A Marathi-first assistant that helps farmers find the government agriculture schemes they qualify for.**

A farmer asks a question in Marathi, such as *"मला ठिबक सिंचनासाठी अनुदान मिळेल का?"* (can I get a subsidy for drip irrigation?). Farm Assist finds the matching scheme by meaning, not keywords, and returns its eligibility, benefits and official link. Farmers can then apply and leave feedback through the app.

![Python](https://img.shields.io/badge/Python-3.12-blue) ![Node](https://img.shields.io/badge/Node.js-20.x-green) ![MongoDB](https://img.shields.io/badge/MongoDB-Mongoose-brightgreen) ![Llama](https://img.shields.io/badge/LLM-Llama%203.2%201B-orange) ![FAISS](https://img.shields.io/badge/Vector%20search-FAISS-purple)

---

## Why

India runs dozens of farmer schemes (PM-KISAN, crop insurance, Kisan Credit Card and more), but the information is spread across portals, written in official language, and mostly in English or Hindi. Keyword search fails when a farmer uses different words, dialect or another language from the scheme text. Farm Assist uses multilingual semantic search so Marathi questions find the right scheme.

## Highlights

- **Semantic search over 75 schemes:** each scheme's description, eligibility, benefits and FAQs are embedded with **BGE-M3** (multilingual, 1024-d, normalised) and stored in a **FAISS** inner-product index, which gives exact cosine-similarity search.
- **Marathi fine-tuned LLM:** **Llama 3.2 1B** fine-tuned on **969 Marathi Q&A pairs** with **QLoRA** (4-bit base + LoRA, r = 16) using **Unsloth** and TRL's `SFTTrainer`, with response-only loss masking. Only **0.9%** of parameters (11.3M of 1.25B) are trained, on a single free **T4** GPU in about a minute.
- **Full backend:** Node.js/Express + MongoDB with JWT auth, scheme, application and feedback APIs. Scheme search calls the NLP service and falls back to database search if the service is unavailable.

## Architecture

```mermaid
flowchart LR
    A[Farmer app<br/>Marathi question] <--> B[Node/Express API<br/>JWT auth]
    B <-->|POST question| C[Python NLP service<br/>BGE-M3 + FAISS]
    B <-->|data, fallback search| D[(MongoDB<br/>users, schemes,<br/>applications, feedback)]
    subgraph Offline [Built offline in Colab: ml/Finetuning_NLP.ipynb]
        E[75 schemes] --> F[BGE-M3 embeddings] --> G[FAISS IndexFlatIP]
        H[969 Marathi Q&A] --> I[Llama 3.2 1B + LoRA]
    end
    G --> C
```

**Request flow for `POST /api/schemes/search`:**

1. The backend sends `{ "question": "..." }` to the NLP service at `NLP_API`.
2. The service embeds the question with BGE-M3, searches the FAISS index and returns the best scheme if it clears the similarity threshold.
3. If no scheme matches, the API returns an empty list with the service's message.
4. If the NLP service cannot be reached, the API falls back to a case-insensitive search over scheme name, description, eligibility and benefits in MongoDB.

## How it works

### 1. Retrieval (BGE-M3 + FAISS)

| Step | Detail |
| --- | --- |
| Data | 75 schemes with name, link, eligibility, benefits, description, FAQs |
| Text per scheme | All fields joined and whitespace-cleaned into one document |
| Embedding model | [`BAAI/bge-m3`](https://huggingface.co/BAAI/bge-m3) via `sentence-transformers` |
| Vectors | 1024 dimensions, `normalize_embeddings=True` |
| Index | `faiss.IndexFlatIP`: inner product on unit vectors equals cosine similarity |
| Outputs | `schemes_index.faiss` and `scheme_metadata.csv` (row id → scheme name) |

Exact (flat) search is used because the corpus is small: 75 comparisons take well under a millisecond.

### 2. Fine-tuning (Llama 3.2 1B, QLoRA, Unsloth)

| Setting | Value |
| --- | --- |
| Base model | `unsloth/Llama-3.2-1B-bnb-4bit` |
| Data | 969 Marathi question → answer pairs, Llama 3.1 chat template |
| LoRA | r = 16, alpha = 16, dropout 0, on `q, k, v, o, gate, up, down` projections |
| Trainable parameters | 11,272,192 / 1,247,086,592 (0.90%) |
| Loss | Cross-entropy on assistant tokens only (`train_on_responses_only`) |
| Optimiser | AdamW 8-bit, lr 2e-4, linear schedule, 5 warmup steps, weight decay 0.01 |
| Batch | 2 per device × 4 gradient accumulation = 8 |
| Run | 60 steps on 1 × Tesla T4, about 68 s, final training loss 1.66 |
| Output | LoRA adapter saved to `finetuned-llama3.2-marathi-farmer/` |

### 3. Backend (Node.js, Express, MongoDB)

| Method | Endpoint | Auth | Description |
| --- | --- | --- | --- |
| POST | `/api/auth/register` | – | Create a farmer account (bcrypt-hashed password) and return a JWT |
| POST | `/api/auth/login` | – | Log in and return a JWT |
| GET | `/api/schemes` | – | List schemes |
| GET | `/api/schemes/:id` | – | Get one scheme |
| POST | `/api/schemes/search` | – | Semantic search via the NLP service, with database fallback |
| POST | `/api/applications/apply` | JWT | Apply to a scheme (duplicate applications blocked) |
| GET | `/api/applications/my` | JWT | List the logged-in farmer's applications |
| POST | `/api/feedback` | JWT | Rate a scheme (1–5) with an optional comment |
| GET | `/api/feedback/scheme/:schemeId` | – | Feedback for a scheme |
| POST | `/api/query` | – | Save an anonymous query with the farmer's profile |

Protected routes expect `Authorization: Bearer <token>`.

## Project structure

```
farm-assist/
├── index.js                 # Express app, middleware, route mounting, MongoDB connection
├── models/                  # Mongoose schemas: User, Scheme, Application, Feedback, UserQuery
├── routes/                  # auth, schemes (incl. search), applications, feedback, query
├── utils/authMiddleware.js  # JWT verification
├── ml/Finetuning_NLP.ipynb  # LoRA fine-tuning, evaluation, BGE-M3 + FAISS index build
├── .env.example
└── package.json
```

## Getting started

### Backend

Requires Node.js 20 and a MongoDB instance (local or Atlas).

```bash
git clone https://github.com/mahekjikkar/farm-assist.git
cd farm-assist
npm install
cp .env.example .env
npm run dev        # or: npm start
```

| Variable | Description |
| --- | --- |
| `MONGO_URI` | MongoDB connection string |
| `JWT_SECRET` | Secret used to sign JWTs |
| `NLP_API` | URL of the NLP search endpoint (optional; without it, search uses the database) |
| `PORT` | Server port (default 5000) |

### ML notebook

Open `ml/Finetuning_NLP.ipynb` in Google Colab with a T4 GPU runtime and upload:

- `QUESTION_ANSWER.csv`: the Marathi Q&A pairs for fine-tuning
- `data.csv.xlsx`: the 75 schemes for the retrieval index

Run the cells in order. The notebook writes the LoRA adapter, `schemes_index.faiss` and `scheme_metadata.csv`.

### NLP service contract

The backend expects `NLP_API` to accept `POST { "question": string }` and return:

```json
{
  "found": true,
  "scheme_name": "...",
  "link": "...",
  "eligibility": "...",
  "benefits": "...",
  "description": "...",
  "formatted_answer": "..."
}
```

## Evaluation and limitations

- The notebook's BLEU/ROUGE check ran on 50 training rows, so it is a sanity check, not a held-out score. The default ROUGE tokenizer also drops Devanagari, so those numbers understate Marathi quality.
- The fine-tuning run is short (60 steps, about half an epoch) and demonstrates the pipeline rather than a fully tuned model.
- A 1B model can produce fluent but incorrect facts, so scheme details should come from retrieval rather than the model's memory.

## Roadmap

- [ ] Held-out evaluation: Recall@k / MRR for retrieval; chrF or BERTScore plus human review for generation
- [ ] Retrieval-augmented answers: pass the retrieved scheme text to the fine-tuned model
- [ ] Chunk schemes by field and FAQ; hybrid dense + sparse search with a re-ranker
- [ ] Filter schemes by farmer profile (land size, crops, gender)
- [ ] Start from Llama 3.2 1B Instruct and train for more epochs with a validation split
- [ ] Use MongoDB `$text` search for the fallback, add JWT expiry, input validation and tests

## Tech stack

**ML:** Python, PyTorch, Hugging Face Transformers, PEFT, TRL, Unsloth, bitsandbytes, sentence-transformers, FAISS
**Backend:** Node.js, Express, MongoDB, Mongoose, JWT, bcrypt
