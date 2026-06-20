# Full-Stack Chatbot

A beautiful full-stack chatbot application with a FastAPI backend and Next.js frontend.
Uses OpenRouter for AI models and SQLite for persistence.

## Features

- **Multiple AI models** via OpenRouter (GPT-4o, Claude 3.5 Sonnet, Gemini 1.5 Pro, etc.)
- **Real-time streaming** chat responses
- **Conversation CRUD** — create, read, update (rename), delete conversations
- **Persistent messages** stored in SQLite
- **Warm editorial UI** inspired by Anthropic's Claude design system (cream canvas, coral accents, serif display type)

## Tech Stack

- **Backend**: FastAPI, SQLAlchemy, SQLite, httpx
- **Frontend**: Next.js 14 (App Router), React, Tailwind CSS, Lucide icons

## Quick Start

### 1. Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate  # or venv\Scripts\activate on Windows
pip install -r requirements.txt
export OPENROUTER_API_KEY=your_key_here
uvicorn main:app --reload --port 8000
```

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

The frontend will be available at `http://localhost:3000` and expects the backend at `http://localhost:8000`.

## Environment Variables

| Variable | Description |
|----------|-------------|
| `OPENROUTER_API_KEY` | Your OpenRouter API key (required) |
| `DATABASE_URL` | SQLite DB path (optional, defaults to `./chat.db`) |
| `NEXT_PUBLIC_API_URL` | Backend URL (optional, defaults to `http://localhost:8000`) |
