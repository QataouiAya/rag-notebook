import os

os.environ["DATABASE_URL"] = "sqlite:///./test.db"
os.environ["SECRET_KEY"] = "cle-de-test-uniquement-32-caracteres-minimum"
if os.path.exists("test.db"):
    os.remove("test.db")

os.environ["QDRANT_PATH"] = ":memory:"
os.environ["NEO4J_PASSWORD"] = ""  # les tests ne touchent jamais le vrai graphe

from fastapi.testclient import TestClient
from app import llm, vectors
from app.main import app


def faux_embed(texts):
    """Remplace Ollama pendant les tests : un vecteur par sac de mots."""
    out = []
    for t in texts:
        v = [0.001] * 1024
        for mot in t.lower().split():
            v[sum(map(ord, mot)) % 1024] += 1
        out.append(v)
    return out


vectors.embed = faux_embed
llm.generate = lambda system, prompt: "La VM secondaire prend le relais [1] [9]."

client = TestClient(app)


def auth(email):
    client.post("/api/auth/register", json={"email": email, "password": "motdepasse123"})
    r = client.post("/api/auth/login", data={"username": email, "password": "motdepasse123"})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_isolation_entre_utilisateurs():
    a, b = auth("a@exemple.com"), auth("b@exemple.com")
    nid = client.post("/api/notebooks", json={"title": "Cours"}, headers=a).json()["id"]
    assert client.get("/api/notebooks", headers=b).json() == []
    assert client.delete(f"/api/notebooks/{nid}", headers=b).status_code == 404
    assert client.delete(f"/api/notebooks/{nid}", headers=a).status_code == 204


def test_upload_et_isolation():
    a, b = auth("c@exemple.com"), auth("d@exemple.com")
    nid = client.post("/api/notebooks", json={"title": "Docs"}, headers=a).json()["id"]
    url = f"/api/notebooks/{nid}/documents"

    def send(name, data, who=a):
        return client.post(url, files={"file": (name, data)}, headers=who)

    r = send("cours.txt", b"Bonjour")
    assert r.status_code == 201
    doc = r.json()["id"]
    assert send("virus.exe", b"x").status_code == 415
    assert send("faux.pdf", b"pas un pdf").status_code == 400
    assert send("x.txt", b"abc", b).status_code == 404
    assert client.get(f"/api/documents/{doc}/status", headers=b).status_code == 404
    assert client.delete(f"/api/notebooks/{nid}", headers=a).status_code == 204
    assert client.get(f"/api/documents/{doc}/status", headers=a).status_code == 404


def test_extraction_et_chunks():
    a, b = auth("e@exemple.com"), auth("f@exemple.com")
    nid = client.post("/api/notebooks", json={"title": "Chunks"}, headers=a).json()["id"]
    texte = ("La tolérance aux pannes protège une machine virtuelle. " * 80).encode()
    doc = client.post(f"/api/notebooks/{nid}/documents", files={"file": ("ft.txt", texte)}, headers=a).json()["id"]
    assert client.get(f"/api/documents/{doc}/status", headers=a).json()["status"] == "pret"
    chunks = client.get(f"/api/documents/{doc}/chunks", headers=a).json()
    assert len(chunks) > 1 and all(len(c["text"]) <= 1000 for c in chunks)
    assert client.get(f"/api/documents/{doc}/chunks", headers=b).status_code == 404
    assert client.delete(f"/api/documents/{doc}", headers=a).status_code == 204


def test_recherche_semantique():
    a, b = auth("g@exemple.com"), auth("h@exemple.com")
    nid = client.post("/api/notebooks", json={"title": "Recherche"}, headers=a).json()["id"]
    docs = [client.post(f"/api/notebooks/{nid}/documents", files={"file": (n, t)}, headers=a).json()["id"]
            for n, t in [("chat.txt", b"le chat dort sur le canape"), ("vm.txt", b"la machine virtuelle redemarre")]]
    url = f"/api/notebooks/{nid}/search"
    r = client.post(url, json={"query": "machine virtuelle"}, headers=a).json()
    assert r[0]["filename"] == "vm.txt"
    assert client.post(url, json={"query": "machine"}, headers=b).status_code == 404
    client.delete(f"/api/documents/{docs[1]}", headers=a)
    r = client.post(url, json={"query": "machine virtuelle"}, headers=a).json()
    assert [x["filename"] for x in r] == ["chat.txt"]


def test_chat_avec_citations():
    a, b = auth("i@exemple.com"), auth("j@exemple.com")
    nid = client.post("/api/notebooks", json={"title": "Chat"}, headers=a).json()["id"]
    url = f"/api/notebooks/{nid}/chat"
    vide = client.post(url, json={"question": "Bonjour ?"}, headers=a).json()
    assert vide["sources"] == [] and "ne trouve pas" in vide["answer"]
    client.post(f"/api/notebooks/{nid}/documents", files={"file": ("ft.txt", b"la VM secondaire prend le relais")}, headers=a)
    r = client.post(url, json={"question": "Qui prend le relais ?"}, headers=a).json()
    assert "[1]" in r["answer"] and "[9]" not in r["answer"]
    assert r["sources"][0]["cited"] and r["sources"][0]["filename"] == "ft.txt"
    assert len(client.get(f"/api/notebooks/{nid}/messages", headers=a).json()) == 4
    assert client.post(url, json={"question": "Qui ?"}, headers=b).status_code == 404
    assert client.delete(f"/api/notebooks/{nid}", headers=a).status_code == 204


def test_entetes_hybride_et_hors_sujet():
    from app.processing import strip_repeated
    from app.retrieval import bm25, rrf
    mots = ["alpha", "beta", "gamma", "delta"]
    pages = [f"Fiches de revision Page {i}\n{m}\nsuite {m}\nfin {m}" for i, m in enumerate(mots, 1)]
    propres = strip_repeated(pages)
    assert all("Fiches" not in p for p in propres) and "alpha" in propres[0]
    assert bm25("réseau logging", {1: "le reseau FT Logging", 2: "le stockage partage"}) == [1]
    assert rrf([1, 2, 3], [3, 1])[0] == 1

    h = auth("k@exemple.com")
    nid = client.post("/api/notebooks", json={"title": "Seuil"}, headers=h).json()["id"]
    client.post(f"/api/notebooks/{nid}/documents", files={"file": ("a.txt", b"la VM secondaire prend le relais")}, headers=h)
    r = client.post(f"/api/notebooks/{nid}/chat", json={"question": "capitale Japon Tokyo"}, headers=h).json()
    assert r["sources"] == [] and "ne trouve pas" in r["answer"]


def test_validation_du_graphe():
    from app.graph import parse
    raw = ('{"entities": [{"name": "vSphere FT", "type": "Technologie"}, {"name": "VM secondaire", "type": "X"},'
           ' {"name": "Kubernetes", "type": "Technologie"}],'
           ' "relations": [{"source": "vSphere FT", "target": "VM secondaire", "type": "maintient"},'
           ' {"source": "vSphere FT", "target": "Kubernetes", "type": "utilise"}]}')
    entities, relations = parse(raw, "vSphere FT maintient une VM secondaire.")
    assert [e["name"] for e in entities] == ["vSphere FT", "VM secondaire"]
    assert entities[1]["type"] == "Concept" and len(relations) == 1
    assert parse("pas du json", "x") == ([], [])


def test_chat_avec_graphe(monkeypatch):
    from app import graph
    h = auth("l@exemple.com")
    nid = client.post("/api/notebooks", json={"title": "G"}, headers=h).json()["id"]
    doc = client.post(f"/api/notebooks/{nid}/documents", files={"file": ("a.txt", b"la VM secondaire prend le relais")}, headers=h).json()["id"]
    chunk = client.get(f"/api/documents/{doc}/chunks", headers=h).json()[0]["id"]
    assert client.get(f"/api/chunks/{chunk}", headers=h).status_code == 200
    assert client.get(f"/api/chunks/{chunk}", headers=auth("m@exemple.com")).status_code == 404
    monkeypatch.setattr(graph, "enabled", lambda: True)
    monkeypatch.setattr(graph, "search", lambda nb, q: ([chunk], {chunk: ["VM → prend → relais"]}))
    url = f"/api/notebooks/{nid}/chat"
    r = client.post(url, json={"question": "Qui prend le relais ?", "use_graph": True}, headers=h).json()
    assert r["sources"][0]["facts"] == ["VM → prend → relais"]
    r = client.post(url, json={"question": "Qui prend le relais ?", "use_graph": False}, headers=h).json()
    assert r["sources"][0]["facts"] == []


def test_studio(monkeypatch):
    from app import llm
    from app.chat import check_citations, refusal
    h = auth("n@exemple.com")
    nid = client.post("/api/notebooks", json={"title": "Studio"}, headers=h).json()["id"]
    url = f"/api/notebooks/{nid}/studio"
    assert client.post(url, json={"kind": "summary"}, headers=h).status_code == 409
    client.post(f"/api/notebooks/{nid}/documents", files={"file": ("a.txt", b"la VM secondaire prend le relais")}, headers=h)
    monkeypatch.setattr(llm, "generate", lambda s, p, **kw: "Point [1] [7]")
    assert client.post(url, json={"kind": "summary"}, headers=h).json()["summary"] == "Point [1] "
    one = '{"question": "Qui prend le relais ici ?", "correct": "VM", "wrong": ["aa", "bb", "cc"], "explanation": "Parce que."}'
    monkeypatch.setattr(llm, "generate", lambda s, p, **kw: one)
    q = client.post(url, json={"kind": "quiz"}, headers=h).json()["quiz"]
    assert len(q) == 1 and q[0]["options"][q[0]["answer"]] == "VM" and q[0]["explanation"] == "Parce que."
    assert client.post(url, json={"kind": "quiz"}, headers=auth("o@exemple.com")).status_code == 404
    assert check_citations("[Bonjour [1].]", [{"n": 1}]) == "Bonjour [1]."
    assert refusal("What is it?").startswith("I cannot")


def test_texte_repetitif():
    from app.studio import degenerate
    assert degenerate("تحميل حماية متقدمة، " * 30)
    assert not degenerate("La VM secondaire prend le relais quand l'hôte principal tombe en panne.")


def test_evaluation_rang():
    from evaluation.run_eval import rank_of
    sources = [{"text": "Rien ici"}, {"text": "Le FT Logging Network est le\nréseau utilisé pour"}]
    assert rank_of(sources, ["ft logging network EST LE réseau utilisé"]) == 2
    assert rank_of(sources, ["absent"]) is None


def test_carte_mentale_et_quiz_tolerant(monkeypatch):
    from app import llm
    from app.studio import parse_mindmap
    sources = [{"n": 1}, {"n": 2}]
    raw = ('{"title": "FT", "branches": [{"label": "Principe", "passage": 1, "children": [{"label": "VM secondaire", "passage": 2},'
           ' {"label": ""}]}, {"label": "Réseau", "passage": 9, "children": []}, {"label": 5}]}')
    tree = parse_mindmap(raw, sources)
    assert tree["label"] == "FT" and len(tree["children"]) == 2
    assert [c["label"] for c in tree["children"][0]["children"]] == ["VM secondaire"]
    assert tree["children"][1]["passage"] is None
    assert parse_mindmap('{"branches": [{"label": "a"}]}', sources) is None
    h = auth("p@exemple.com")
    nid = client.post("/api/notebooks", json={"title": "M"}, headers=h).json()["id"]
    client.post(f"/api/notebooks/{nid}/documents", files={"file": ("a.txt", b"la VM secondaire prend le relais")}, headers=h)
    monkeypatch.setattr(llm, "generate", lambda s, p, **kw: raw)
    r = client.post(f"/api/notebooks/{nid}/studio", json={"kind": "mindmap"}, headers=h)
    assert r.status_code == 200 and r.json()["mindmap"]["label"] == "FT"


def test_quiz_rejette_les_renvois():
    from app.studio import parse_quiz
    q = ('{"questions": [{"question": "Selon la question 3, combien ?", "correct": "1", "wrong": ["2", "3", "4"], "passage": 1},'
         ' {"question": "Que fait un hyperviseur ?", "correct": "Il virtualise", "wrong": ["aa", "bb", "cc"], "passage": 1}]}')
    assert [x["question"] for x in parse_quiz(q, [{"n": 1}])] == ["Que fait un hyperviseur ?"]


def test_carte_tolerante_et_quiz_sans_doublon(monkeypatch):
    from app import llm
    from app.studio import make_quiz, parse_mindmap
    tree = parse_mindmap('{"title": "T", "children": [{"name": "A", "children": [{"text": "a1"}]}, {"title": "B"}]}', [{"n": 1}])
    assert tree and [b["label"] for b in tree["children"]] == ["A", "B"]
    one = '{"question": "Quelle est la RAM minimale pour VirtualBox ?", "correct": "64", "wrong": ["10", "20", "30"], "explanation": "x"}'
    monkeypatch.setattr(llm, "generate", lambda s, p, **kw: one)
    sources = [{"n": i, "text": f"passage {i}", "chunk_id": i, "page": 1, "filename": "a"} for i in range(1, 5)]
    assert len(make_quiz(sources, "")) == 1  # les 3 autres sont des doublons


def test_quiz_rejette_les_questions_inexploitables():
    from app.studio import parse_quiz
    def raw(question, correct="Il virtualise", wrong=("a1", "b2", "c3")):
        return '{"questions": [{"question": "%s", "correct": "%s", "wrong": %s, "passage": 1}]}' % (
            question, correct, str(list(wrong)).replace("'", '"'))
    src = [{"n": 1}]
    assert parse_quiz(raw("[1]"), src) == []
    assert parse_quiz(raw("5 Laquelle de ces affirmations est fausse ?", "A", ("B", "C", "D")), src) == []
    assert parse_quiz(raw("Dans la question, quelle est la durée de vie ?"), src) == []
    assert len(parse_quiz(raw("Que fait un hyperviseur de type 1 ?"), src)) == 1
