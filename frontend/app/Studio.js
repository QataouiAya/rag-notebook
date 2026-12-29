"use client";
import { useState } from "react";
import { api } from "./api";
import MindMap from "./MindMap";

export default function Studio({ notebookId, hidden, onSource }) {
  const [language, setLanguage] = useState("fr");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState(null);
  const [picked, setPicked] = useState({});
  const [error, setError] = useState("");

  async function run(kind, append = false) {
    setBusy(true); setError("");
    if (!append) { setResult(null); setPicked({}); }
    try {
      const data = await api(`/notebooks/${notebookId}/studio`, { method: "POST", body: { kind, language } });
      if (append && result?.quiz) {
        const seen = new Set(result.quiz.map((q) => q.question.toLowerCase()));
        setResult({ ...result, quiz: [...result.quiz, ...data.quiz.filter((q) => !seen.has(q.question.toLowerCase()))] });
      } else setResult(data);
    } catch (e) { setError(e.message); }
    setBusy(false);
  }

  const dir = result?.language === "ar" ? "rtl" : "ltr";
  const answered = Object.keys(picked).length;
  const score = result?.quiz ? result.quiz.filter((q, i) => picked[i] === q.answer).length : 0;
  return (
    <div className="studio" hidden={hidden}>
      <div className="row">
        <select value={language} onChange={(e) => setLanguage(e.target.value)} aria-label="Langue">
          <option value="fr">Français</option><option value="en">English</option><option value="ar">العربية</option>
        </select>
        <button disabled={busy} onClick={() => run("summary")}>Résumer</button>
        <button disabled={busy} onClick={() => run("mindmap")}>Carte mentale</button>
        <button disabled={busy} onClick={() => run("quiz")}>Quiz</button>
      </div>
      {busy && <p className="empty">Génération en cours. Cela peut prendre plusieurs minutes.</p>}
      {error && <p className="error">{error}</p>}
      {result?.summary && (
        <p className="assistant summary" dir={dir}>
          {result.summary.split(/(\[\d+\])/).map((part, i) => {
            const s = result.sources.find((x) => `[${x.n}]` === part);
            return s ? <button key={i} className="cite" onClick={() => onSource(s)}>{s.n}</button> : part;
          })}
        </p>
      )}
      {result?.mindmap && <MindMap tree={result.mindmap} sources={result.sources} onSource={onSource} dir={dir} />}
      {result?.quiz && <button disabled={busy} onClick={() => run("quiz", true)}>Ajouter des questions</button>}
      {result?.quiz && <p className="small">{answered} / {result.quiz.length} répondues{answered === result.quiz.length ? ` · score ${score} / ${result.quiz.length}` : ""}</p>}
      {result?.quiz?.map((q, i) => (
        <fieldset key={i} dir={dir}>
          <legend>{i + 1}. {q.question}</legend>
          {q.options.map((o, j) => (
            <label key={j} className={picked[i] === undefined ? "" : j === q.answer ? "good" : picked[i] === j ? "bad" : ""}>
              <input type="radio" name={`q${i}`} disabled={picked[i] !== undefined} onChange={() => setPicked({ ...picked, [i]: j })} /> {o}
            </label>
          ))}
          {picked[i] !== undefined && (<>
            {q.explanation && <p className="small">{q.explanation}</p>}
            <button className="link" onClick={() => onSource(q.source)}>Vérifier dans le passage source</button>
          </>)}
        </fieldset>
      ))}
    </div>
  );
}
