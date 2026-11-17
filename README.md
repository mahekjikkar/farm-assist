# Farm Assist: Marathi Farmer Scheme Assistant

Backend and ML pipeline for helping Marathi-speaking farmers discover government schemes.

## Components
- **Backend** (Node.js, Express, MongoDB): JWT auth, scheme/application/feedback APIs, scheme search that calls an NLP service, with a MongoDB text-search fallback.
- **Retrieval** (`ml/`): BGE-M3 embeddings of 75 schemes indexed in FAISS (cosine similarity).
- **Fine-tuning** (`ml/`): Llama 3.2 1B fine-tuned with LoRA/PEFT and Unsloth on 969 Marathi Q&A pairs, with response-only loss masking.

## Run the backend
```bash
npm install
cp .env.example .env   # set MONGO_URI, JWT_SECRET, NLP_API
npm start
```
