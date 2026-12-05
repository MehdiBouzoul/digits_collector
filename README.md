# Handwritten Digit Collection Platform

Minimal black-and-white web platform for collecting raw, unprocessed handwritten digit samples (0–9) into local/S3 PNG storage with metadata stored in Neon PostgreSQL.

## Structure

- `frontend/` — React + TypeScript + Vite + Tailwind CSS drawing interface
- `backend/` — FastAPI + Pydantic + SQLAlchemy + Alembic API server
- `storage/samples/` — Local raw PNG storage directory

## Environment Setup

Copy `.env.example` to `.env` and set `DATABASE_URL` (pooled Neon URL) and `DATABASE_URL_UNPOOLED` (direct Neon URL for migrations):

```bash
cp .env.example .env
```

## Backend Setup & Migrations

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
```

Run backend server:

```bash
cd backend
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Run backend tests:

```bash
cd backend
.venv/bin/pytest
```

## Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

Build frontend:

```bash
npm run build
```

Run frontend tests:

```bash
npm run test:frontend
```
