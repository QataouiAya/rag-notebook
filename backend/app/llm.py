"""Generation de texte avec un modele local (Ollama)."""
import os

import httpx

from .vectors import OLLAMA_URL

LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5:3b")


def generate(system: str, prompt: str) -> str:
    r = httpx.post(f"{OLLAMA_URL}/api/chat", timeout=900, json={
        "model": LLM_MODEL,
        "stream": False,
        "keep_alive": "15m",
        "options": {"temperature": 0.1, "num_ctx": 4096, "num_predict": 400},
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": prompt}],
    })
    r.raise_for_status()
    return r.json()["message"]["content"].strip()
