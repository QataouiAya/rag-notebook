# RAG Notebook

A multilingual document-based question-answering and study application inspired by NotebookLM, built with Retrieval-Augmented Generation (RAG).

Users upload documents, ask questions in French, English or Arabic, and get answers that cite the source file, page and passage. Summaries, mind maps and quizzes can be generated from the same documents. Everything runs **locally** with Ollama: no GPU and no external API are required.


## Demo

![Architecture](Demo/architecture.png)


## Features

* Document upload and processing (PDF, DOCX, TXT, MD).
* Hybrid search: semantic (BGE-M3 + Qdrant) and keyword (BM25), merged with Reciprocal Rank Fusion.
* Question answering with clickable citations (file, page, passage).
* Automatic refusal of questions that are not covered by the documents.
* Cited summaries, interactive mind maps and quizzes in French, English and Arabic.
* User accounts with isolated notebooks (Argon2 password hashing, JWT).
* Automated tests and a retrieval evaluation script.

## Technologies

* Frontend: React, Next.js
* Backend: Python, FastAPI, SQLAlchemy (SQLite)
* RAG: LangChain (`ChatOllama`, `OllamaEmbeddings`), LangGraph (chat pipeline), Qdrant (local mode), BM25 and RRF implemented in the project
* Embeddings: BGE-M3 (via Ollama)
* Local LLM: Ollama (Qwen 2.5 3B)

## Architecture

```
rag-notebook/
├── backend/
│   ├── app/                # API: auth, documents, processing, vectors,
│   │                       # retrieval, llm, chat (LangGraph), studio
│   ├── evaluation/         # questions.json and run_eval.py
│   ├── test_api.py         # automated tests
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   └── app/                # page.js (chat), Studio.js, MindMap.js, api.js
├── Demo/
│   ├── architecture.png
│   └── Demo.mp4
├── docker-compose.yml      # PostgreSQL and Qdrant, provided but not used in this version
└── README.md
```

## Installation

Prerequisites: Windows, Python 3.12, Node.js (LTS), Git and [Ollama](https://ollama.com).

Clone the repository:

```
git clone https://github.com/QataouiAya/rag-notebook.git
cd rag-notebook
```

Create a Python environment and install dependencies:

```
cd backend
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env
```

Edit `backend\.env` and replace `SECRET_KEY` with a random value (the backend refuses to start without it):

```
.venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
```

Install frontend dependencies:

```
cd ..\frontend
npm install
```

## Run the Application

Make sure Ollama is running. Then:

Backend (first terminal):

```
cd backend
.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

Frontend (second terminal):

```
cd frontend
npm run dev
```

Open: `http://localhost:3000` (API documentation: `http://localhost:8000/docs`).

First use: create an account (any e-mail address, no confirmation is sent), create a notebook, upload a document and wait for the **Ready** status. Indexing a long PDF takes several minutes on CPU, and each generation (summary, mind map, quiz) takes 1 to 4 minutes.

## Model Configuration

Install the two local models:

```
ollama pull bge-m3
ollama pull qwen2.5:3b
```

Optional environment variables in `backend/.env`: `LLM_MODEL`, `EMBED_MODEL`, `OLLAMA_URL`, `MIN_SCORE` (refusal threshold, 0.35 by default).

## Tests and Evaluation

```
cd backend
.venv\Scripts\python.exe -m pytest -q
```

Retrieval evaluation (stop the backend first, keep Ollama running):

```
.venv\Scripts\python.exe -m evaluation.run_eval 1
```


```
pip download SQLAlchemy==2.1.10 --no-deps --only-binary=:all: --platform any -d %TEMP%\sqla
pip install --force-reinstall --no-deps %TEMP%\sqla\sqlalchemy-2.1.10-py3-none-any.whl
```
