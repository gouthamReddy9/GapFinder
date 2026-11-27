# GapFinder AI
Full-stack diagnostic study assistant built with React, FastAPI, SQLite, ChromaDB, PyMuPDF and Gemini.

## Run
1. Backend: `cd backend && python -m venv .venv && source .venv/bin/activate`
2. Install: `pip install -r requirements.txt`
3. Copy `.env.example` to `.env`, add `GEMINI_API_KEY` for live Gemini generation.
4. Start API: `uvicorn main:app --reload` (http://localhost:8000)
5. Frontend: `cd frontend && npm install && npm run dev` (http://localhost:5173)

Demo: `student@demo.com` / `demo123`

The app includes login, PDF/TXT upload, chunking with page metadata, ChromaDB retrieval, syllabus topic extraction, quiz generation, answer evaluation, Weak/Medium/Strong gap analysis, adaptive revision planning, grounded tutor and progress tracking.

RAG is explicitly split: `retrieve_context()` performs vector retrieval only; `generate_grounded()` receives retrieved excerpts only. The no-key fallback supports a local workflow demonstration but Gemini should be configured for the full AI assignment. Demo auth should be replaced with JWT/session security before production.
