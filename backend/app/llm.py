"""Generation de texte : LangChain (ChatOllama) au-dessus d'un modele local Ollama."""
import os

import httpx
import ollama
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_ollama import ChatOllama

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5:3b")
ERRORS = (httpx.HTTPError, ConnectionError, ollama.ResponseError)  # Ollama arrete, trop lent...


def generate(system: str, prompt: str, num_predict: int = 400, num_ctx: int = 4096, fmt: str | None = None,
             repeat_penalty: float | None = None, temperature: float = 0.1) -> str:
    model = ChatOllama(model=LLM_MODEL, base_url=OLLAMA_URL, temperature=temperature, num_ctx=num_ctx,
                       num_predict=num_predict, repeat_penalty=repeat_penalty, format=fmt, keep_alive="15m",
                       client_kwargs={"timeout": 900})
    return str(model.invoke([SystemMessage(content=system), HumanMessage(content=prompt)]).content).strip()
