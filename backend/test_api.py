import os

os.environ["DATABASE_URL"] = "sqlite:///./test.db"
os.environ["SECRET_KEY"] = "cle-de-test-uniquement-32-caracteres-minimum"
if os.path.exists("test.db"):
    os.remove("test.db")

from fastapi.testclient import TestClient
from app.main import app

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
