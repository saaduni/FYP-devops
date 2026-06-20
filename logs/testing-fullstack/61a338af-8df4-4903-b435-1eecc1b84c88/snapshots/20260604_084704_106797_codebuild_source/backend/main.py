import os
import json
from contextlib import asynccontextmanager

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, Depends, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

import models
import schemas
import crud
from database import engine, get_db

load_dotenv()

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:3000")
BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")

CORS_ORIGINS = [origin.strip() for origin in os.getenv("CORS_ORIGINS", FRONTEND_URL).split(",") if origin.strip()]


@asynccontextmanager
async def lifespan(app: FastAPI):
    models.Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Chatbot API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/conversations", response_model=schemas.ConversationRead)
def create_conversation(payload: schemas.ConversationCreate, db: Session = Depends(get_db)):
    return crud.create_conversation(db, payload)


@app.get("/conversations", response_model=list[schemas.ConversationRead])
def list_conversations(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    return crud.list_conversations(db, skip, limit)


@app.get("/conversations/{conversation_id}", response_model=schemas.ConversationRead)
def get_conversation(conversation_id: int, db: Session = Depends(get_db)):
    obj = crud.get_conversation(db, conversation_id)
    if not obj:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return obj


@app.patch("/conversations/{conversation_id}", response_model=schemas.ConversationRead)
def update_conversation(conversation_id: int, payload: schemas.ConversationUpdate, db: Session = Depends(get_db)):
    obj = crud.update_conversation(db, conversation_id, payload)
    if not obj:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return obj


@app.delete("/conversations/{conversation_id}")
def delete_conversation(conversation_id: int, db: Session = Depends(get_db)):
    ok = crud.delete_conversation(db, conversation_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return {"ok": True}


@app.post("/conversations/{conversation_id}/messages", response_model=schemas.MessageRead)
def add_message(conversation_id: int, payload: schemas.MessageCreate, db: Session = Depends(get_db)):
    conv = crud.get_conversation(db, conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return crud.create_message(db, conversation_id, payload)


@app.post("/chat")
async def chat(payload: schemas.ChatRequest, db: Session = Depends(get_db)):
    if not OPENROUTER_API_KEY:
        raise HTTPException(status_code=500, detail="OPENROUTER_API_KEY not configured")

    conversation_id = payload.conversation_id
    if conversation_id:
        conv = crud.get_conversation(db, conversation_id)
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found")
        history = [{"role": m.role, "content": m.content} for m in conv.messages]
    else:
        conv = crud.create_conversation(
            db, schemas.ConversationCreate(title=payload.message[:50], model=payload.model)
        )
        conversation_id = conv.id
        history = []

    crud.create_message(db, conversation_id, schemas.MessageCreate(role="user", content=payload.message))

    messages = history + [{"role": "user", "content": payload.message}]
    body = {"model": payload.model or "openai/gpt-4o-mini", "messages": messages}

    async with httpx.AsyncClient() as client:
        r = await client.post(
            OPENROUTER_URL,
            headers={"Authorization": f"Bearer {OPENROUTER_API_KEY}", "Content-Type": "application/json"},
            json=body,
            timeout=60.0,
        )
        r.raise_for_status()
        data = r.json()

    assistant_text = data["choices"][0]["message"]["content"]
    crud.create_message(db, conversation_id, schemas.MessageCreate(role="assistant", content=assistant_text))
    return {"conversation_id": conversation_id, "response": assistant_text}


@app.post("/chat/stream")
async def chat_stream(payload: schemas.ChatRequest, db: Session = Depends(get_db)):
    if not OPENROUTER_API_KEY:
        raise HTTPException(status_code=500, detail="OPENROUTER_API_KEY not configured")

    conversation_id = payload.conversation_id
    if conversation_id:
        conv = crud.get_conversation(db, conversation_id)
        if not conv:
            raise HTTPException(status_code=404, detail="Conversation not found")
        history = [{"role": m.role, "content": m.content} for m in conv.messages]
    else:
        conv = crud.create_conversation(
            db, schemas.ConversationCreate(title=payload.message[:50], model=payload.model)
        )
        conversation_id = conv.id
        history = []

    crud.create_message(db, conversation_id, schemas.MessageCreate(role="user", content=payload.message))

    messages = history + [{"role": "user", "content": payload.message}]
    body = {
        "model": payload.model or "openai/gpt-4o-mini",
        "messages": messages,
        "stream": True,
    }

    async def event_generator():
        buffer = ""
        async with httpx.AsyncClient() as client:
            async with client.stream(
                "POST",
                OPENROUTER_URL,
                headers={"Authorization": f"Bearer {OPENROUTER_API_KEY}", "Content-Type": "application/json"},
                json=body,
                timeout=120.0,
            ) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    data_str = line[5:].strip()
                    if data_str == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data_str)
                        delta = chunk.get("choices", [{}])[0].get("delta", {}).get("content", "")
                        if delta:
                            buffer += delta
                            yield json.dumps({"content": delta, "done": False}) + "\n"
                    except Exception:
                        continue
        crud.create_message(db, conversation_id, schemas.MessageCreate(role="assistant", content=buffer))
        yield json.dumps({"content": "", "done": True, "conversation_id": conversation_id}) + "\n"

    return StreamingResponse(event_generator(), media_type="application/x-ndjson")
