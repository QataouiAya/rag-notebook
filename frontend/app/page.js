"use client";
import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import GraphView from "./GraphView";
import Studio from "./Studio";

export default function Home() {
  const [ready, setReady] = useState(false);
  const [logged, setLogged] = useState(false);
  useEffect(() => { setLogged(!!sessionStorage.getItem("token")); setReady(true); }, []);
  if (!ready) return null;
  return logged ? <Workspace /> : <Login onDone={() => setLogged(true)} />;
}

function Login({ onDone }) {
  const [create, setCreate] = useState(false);
  const [error, setError] = useState("");
  async function submit(e) {
    e.preventDefault();
    const { email, password } = Object.fromEntries(new FormData(e.target));
    try {
      if (create) await api("/auth/register", { method: "POST", body: { email, password } });
      const form = new URLSearchParams({ username: email, password });
      const data = await api("/auth/login", { method: "POST", form });
      sessionStorage.setItem("token", data.access_token);
      onDone();
    } catch (err) { setError(err.message); }
  }
  return (
    <form className="login" onSubmit={submit}>
      <h1>Interrogez vos documents, vérifiez chaque source.</h1>
      <label>Adresse e-mail<input name="email" type="email" required /></label>
      <label>Mot de passe (8 caractères minimum)<input name="password" type="password" minLength={8} required /></label>
      {error && <p className="error">{error}</p>}
      <button>{create ? "Créer le compte" : "Se connecter"}</button>
      <button type="button" className="link" onClick={() => setCreate(!create)}>
        {create ? "J’ai déjà un compte" : "Créer un compte"}
      </button>
    </form>
  );
}

const STATUS = { en_attente: "En attente", traitement: "Indexation…", pret: "Prêt", erreur: "Échec" };

function Workspace() {
  const [notebooks, setNotebooks] = useState([]);
  const [current, setCurrent] = useState(null);
  const [docs, setDocs] = useState([]);
  const [messages, setMessages] = useState([]);
  const [pending, setPending] = useState({});
  const [source, setSource] = useState(null);
  const [tab, setTab] = useState("chat");
  const [useGraph, setUseGraph] = useState(true);
  const [error, setError] = useState("");

  const run = useCallback(async (task) => {
    try { setError(""); await task(); } catch (err) { setError(err.message); }
  }, []);
  const loadNotebooks = useCallback(async () => {
    const list = await api("/notebooks");
    setNotebooks(list);
    setCurrent((c) => (list.some((n) => n.id === c) ? c : list[0]?.id ?? null));
  }, []);
  useEffect(() => { run(loadNotebooks); }, [run, loadNotebooks]);

  useEffect(() => {
    setDocs([]); setMessages([]); setSource(null);
    if (!current) return;
    let active = true;
    const loadDocs = () => api(`/notebooks/${current}/documents`)
      .then((d) => active && setDocs(d)).catch((e) => active && setError(e.message));
    loadDocs();
    api(`/notebooks/${current}/messages`).then((m) => active && setMessages(m)).catch(() => {});
    const timer = setInterval(loadDocs, 4000);
    return () => { active = false; clearInterval(timer); };
  }, [current]);

  const question = pending[current];

  const addNotebook = (e) => {
    e.preventDefault();
    const form = e.target;
    run(async () => {
      const n = await api("/notebooks", { method: "POST", body: { title: form.title.value } });
      form.reset(); await loadNotebooks(); setCurrent(n.id);
    });
  };
  const upload = (e) => {
    const input = e.target, file = input.files[0];
    if (!file) return;
    run(async () => {
      const form = new FormData();
      form.append("file", file);
      const d = await api(`/notebooks/${current}/documents`, { method: "POST", form });
      input.value = "";
      setDocs((list) => [...list, d]);
    });
  };
  const ask = async (e) => {
    e.preventDefault();
    const form = e.target, text = form.question.value.trim(), id = current;
    if (text.length < 2 || pending[id]) return;
    form.reset();
    setPending((p) => ({ ...p, [id]: text }));
    await run(async () => {
      await api(`/notebooks/${id}/chat`, { method: "POST", body: { question: text, use_graph: useGraph } });
      const m = await api(`/notebooks/${id}/messages`);
      setCurrent((c) => { if (c === id) setMessages(m); return c; });
    });
    setPending((p) => ({ ...p, [id]: null }));
  };

  // Les numéros [n] deviennent des boutons qui ouvrent l'extrait
  const cited = (m) => m.content.split(/(\[\d+\])/).map((part, i) => {
    const s = m.sources.find((x) => `[${x.n}]` === part);
    return s ? <button key={i} className="cite" onClick={() => setSource(s)}>{s.n}</button> : part;
  });

  return (
    <main className="desk">
      <aside>
        <h2>Notebooks</h2>
        <ul>
          {notebooks.map((n) => (
            <li key={n.id} className={n.id === current ? "active" : ""}>
              <button className="link name" onClick={() => setCurrent(n.id)} dir="auto">{n.title}</button>
              <button className="link small" onClick={() => confirm(`Supprimer « ${n.title} » et ses documents ?`) &&
                run(async () => { await api(`/notebooks/${n.id}`, { method: "DELETE" }); await loadNotebooks(); })}>Supprimer</button>
            </li>
          ))}
        </ul>
        <form className="row" onSubmit={addNotebook}>
          <input name="title" placeholder="Nouveau notebook" required /><button>Créer</button>
        </form>
        {current && (<>
          <h2>Documents</h2>
          <ul>
            {docs.map((d) => (
              <li key={d.id}>
                <span className="name" dir="auto">{d.filename}</span>
                <span className={`status ${d.status}`}>{STATUS[d.status]}</span>
                <button className="link small" onClick={() => confirm(`Supprimer ${d.filename} ?`) && run(async () => {
                  await api(`/documents/${d.id}`, { method: "DELETE" });
                  setDocs((list) => list.filter((x) => x.id !== d.id));
                })}>Supprimer</button>
              </li>
            ))}
          </ul>
          <label className="upload">Ajouter un PDF, DOCX, TXT ou MD
            <input type="file" accept=".pdf,.docx,.txt,.md" onChange={upload} />
          </label>
        </>)}
        <button className="link" onClick={() => { sessionStorage.removeItem("token"); location.reload(); }}>Se déconnecter</button>
      </aside>

      <section className="chat">
        <nav className="tabs">
          <button aria-pressed={tab === "chat"} onClick={() => setTab("chat")}>Chat</button>
          <button aria-pressed={tab === "graph"} onClick={() => setTab("graph")}>Graphe</button>
          <button aria-pressed={tab === "studio"} onClick={() => setTab("studio")}>Studio</button>
        </nav>
        {current && <Studio key={current} notebookId={current} hidden={tab !== "studio"} onSource={setSource} />}
        {tab === "graph" && current ? <GraphView key={current} notebookId={current} onSource={setSource} /> : tab === "chat" && (<>
        <div className="thread" aria-live="polite">
          {!current && <p className="empty">Créez un notebook pour commencer.</p>}
          {current && !messages.length && !question && <p className="empty">Ajoutez un document, puis posez votre question.</p>}
          {messages.map((m, i) => (
            <p key={i} className={m.role} dir="auto">{m.role === "assistant" ? cited(m) : m.content}</p>
          ))}
          {question && (<><p className="user" dir="auto">{question}</p>
            <p className="empty">Recherche et rédaction en cours. Cela peut prendre 1 à 2 minutes.</p></>)}
        </div>
        {error && <p className="error">{error}</p>}
        {current && (<>
          <label className="small"><input type="checkbox" checked={useGraph} onChange={(e) => setUseGraph(e.target.checked)} /> Utiliser le graphe de connaissances</label>
          <form className="row" onSubmit={ask}>
            <input name="question" placeholder="Votre question" dir="auto" autoComplete="off" />
            <button disabled={!!question}>Envoyer</button>
          </form>
        </>)}
        </>)}
      </section>

      <aside className="margin">
        <h2>Source</h2>
        {source ? (<>
          <p><strong dir="auto">{source.filename}</strong>{source.page ? `, page ${source.page}` : ""}</p>
          <blockquote dir="auto">{source.text}</blockquote>
          {source.facts?.length > 0 && (<><h2>Relations du graphe</h2><ul>{source.facts.map((f, i) => <li key={i} dir="auto">{f}</li>)}</ul></>)}
        </>) : <p className="empty">Cliquez sur un numéro dans une réponse pour lire le passage cité.</p>}
      </aside>
    </main>
  );
}
