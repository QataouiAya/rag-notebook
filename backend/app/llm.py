"""Generation de texte avec un modele local (Ollama)."""
import os

import httpx

from .vectors import OLLAMA_URL

LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5:3b")


def generate(system: str, prompt: str, num_predict: int = 400, num_ctx: int = 4096, fmt: str | None = None, repeat_penalty: float | None = None) -> str:
    extra = {"format": fmt} if fmt else {}
    r = httpx.post(f"{OLLAMA_URL}/api/chat", timeout=900, json={
        "model": LLM_MODEL,
        "stream": False,
        "keep_alive": "15m",
        **extra,
        "options": {"temperature": 0.1, "num_ctx": num_ctx, "num_predict": num_predict,
                    **({"repeat_penalty": repeat_penalty} if repeat_penalty else {})},
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": prompt}],
    })
    r.raise_for_status()
    return r.json()["message"]["content"].strip()
