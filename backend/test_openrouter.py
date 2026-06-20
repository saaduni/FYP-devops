import httpx
import asyncio
import os
from dotenv import load_dotenv

load_dotenv(dotenv_path="api/.env")

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY")
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "xiaomi/mimo-v2-flash")

async def test_openrouter():
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            "https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                "Content-Type": "application/json",
                "HTTP-Referer": "http://localhost:3000",
                "X-Title": "DevOps AI Agent"
            },
            json={
                "model": OPENROUTER_MODEL,
                "messages": [{"role": "user", "content": "Hello, say hi back!"}],
                "stream": False
            }
        )
        
        print(f"Status: {response.status_code}")
        print(f"Response: {response.text}")

if __name__ == "__main__":
    asyncio.run(test_openrouter())
