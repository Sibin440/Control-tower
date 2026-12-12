# ClaimGuard — Track 3: Control Tower

Governed multi-agent system for banking and insurance operations (synthetic claims, KYC validation, fraud/duplicate detection, human-in-the-loop approvals, and tamper-evident audit logging).

## Project Structure

```text
ClaimGuard/
  backend/
    app/
      api/
      agents/
      graphs/
      checkpoint/
      security/
      memory/
      runner/
      audit/
      database/
      models/
      schemas/
      tools/
      config/
    tests/
    requirements.txt
    .env.example
  frontend/
    src/
      api/
      assets/
      components/
      context/
      hooks/
      layouts/
      pages/
      routes/
      types/
      utils/
    public/
    package.json
    .env.example
  data/
    synthetic/
    sample_pdfs/
  scripts/
  docs/
  README.md
  .gitignore
```

## Phase 0 Setup Instructions

### 1. Backend (Python 3.11 + FastAPI + LangGraph)

```powershell
cd ClaimGuard\backend
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

Start the FastAPI development server:

```powershell
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Run backend tests:

```powershell
pytest -v
```

### 2. Frontend (React + Vite + TypeScript + Tailwind CSS)

```powershell
cd ClaimGuard\frontend
npm install
copy .env.example .env
npm run dev
```

Run frontend unit tests and production build check:

```powershell
npm test
npm run build
```

### 3. Verify Phase 0 Health

- Open `http://localhost:5173` in a browser.
- The Control Tower dashboard calls `GET http://localhost:8000/health` and displays FastAPI, SQLite/SQLAlchemy, and LangGraph SQLite Checkpointer status.
- Click **Verify LangGraph** to run `POST http://localhost:8000/health/graph` and confirm graph execution and checkpoint persistence.
