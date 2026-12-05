# ApplyPilot

AI-assisted job search and application workspace. Candidate data stays under candidate control, and application submissions require review and approval.

## Stack

- Frontend: React + JavaScript with Vite
- API: Python + FastAPI, validated with Pydantic
- Agent orchestration and RAG: LangGraph + LangChain with custom retrieval
- LLM and embeddings: OpenAI
- Data: PostgreSQL + pgvector
- Cache and background work: Redis + Celery
- Browser automation: Playwright
- Observability: LangSmith
- Containers and deployment: Docker + Google Cloud Run

## Project layout

- frontend/ — React application
- backend/ — FastAPI service, agent modules, workflows, retrieval, and Celery tasks
- infra/docker/ — container build files
- infra/gcp/ — Cloud Run deployment notes and configuration
- docs/ — architecture and API documentation
- .github/workflows/ — CI/CD workflow location

## Local development

1. Copy .env.example to .env. Set `AUTH_SECRET_KEY` to a long random value before exposing the API beyond local development. Add an OpenAI API key when using LLM features.
2. Start PostgreSQL with pgvector and Redis:

   docker compose up -d

3. From the project root (`ApplyPilot`), install the API into a Python 3.11+ environment and apply the database migrations:

   python -m pip install -e ./backend
   python -m alembic -c backend/alembic.ini upgrade head

4. From the project root, run the API:

   uvicorn app.main:app --app-dir backend --reload

5. In another terminal, install and run the frontend:

   cd frontend
   npm install
   npm run dev

The web app runs at http://localhost:5173. API docs run at http://localhost:8000/docs, with health at http://localhost:8000/api/v1/health.

## Current scope

Candidates can register and sign in, and each account can create and edit its own profile. Resume upload accepts PDF, DOCX, and TXT files, extracts text and basic profile suggestions locally, and requires the candidate to review the suggestions before saving. Scanned PDF pages use local OCR, with a limit of 20 pages requiring OCR per resume. Job discovery searches live Arbeitnow listings and global remote roles from Remotive with source, keyword, location, workplace, job type, company, experience level, date posted, and salary filters. Salary comparisons use the listed currency and pay period without conversion; missing metadata is left unclassified. Results link to their source and receive an explainable score based on saved profile signals. Remotive listings may be delayed by 24 hours. Candidates can save listings to an account-scoped shortlist, track applications with status, dates, notes, and in-app follow-up reminders, and review per-account analytics for status distribution, response rate, and average time to interview. Resume and cover-letter text drafts can be generated from a saved profile and job details, edited, marked reviewed, and exported as PDF or DOCX after review. Candidates can generate role-specific interview practice questions from their saved profile and an application's job description. Employer submission integrations remain planned.
