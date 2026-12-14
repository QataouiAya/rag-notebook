"use client";
import { useEffect, useMemo, useState } from "react";
import { api } from "./api";

const W = 800, H = 640;
const COLORS = { Technologie: "#2346a0", Composant: "#0d7c72", Concept: "#8a5a00", Organisation: "#8b2f6b",
  Personne: "#a32020", Lieu: "#3d6b1f", Evenement: "#5a4fb0" };

// Disposition par forces : les noeuds se repoussent, les relations les rapprochent
function layout(nodes, edges) {
  const p = Object.fromEntries(nodes.map((n, i) => [n.id, {
    x: W / 2 + 250 * Math.cos((2 * Math.PI * i) / nodes.length),
    y: H / 2 + 250 * Math.sin((2 * Math.PI * i) / nodes.length) }]));
  const k = Math.sqrt((W * H) / (nodes.length || 1)) * 0.7;
  for (let step = 0; step < 250; step++) {
    const max = 20 * (1 - step / 250) + 1;
    const d = Object.fromEntries(nodes.map((n) => [n.id, { x: (W / 2 - p[n.id].x) * 0.05, y: (H / 2 - p[n.id].y) * 0.05 }]));
    const push = (a, b, f) => {
      const dx = p[a].x - p[b].x, dy = p[a].y - p[b].y, dist = Math.hypot(dx, dy) || 1, v = f(dist) / dist;
      d[a].x += dx * v; d[a].y += dy * v; d[b].x -= dx * v; d[b].y -= dy * v;
    };
    nodes.forEach((a, i) => nodes.slice(i + 1).forEach((b) => push(a.id, b.id, (x) => (k * k) / x)));
    edges.forEach((e) => push(e.source, e.target, (x) => -(x * x) / k));
    nodes.forEach((n) => {
      const q = p[n.id], len = Math.hypot(d[n.id].x, d[n.id].y) || 1, move = Math.min(len, max) / len;
      q.x = Math.min(W - 60, Math.max(40, q.x + d[n.id].x * move));
      q.y = Math.min(H - 20, Math.max(20, q.y + d[n.id].y * move));
    });
  }
  return p;
}

export default function GraphView({ notebookId, onSource }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState(null);
  useEffect(() => { api(`/notebooks/${notebookId}/graph`).then(setData).catch((e) => setError(e.message)); }, [notebookId]);

  const view = useMemo(() => {
    if (!data) return null;
    const degree = {};
    data.edges.forEach((e) => [e.source, e.target].forEach((id) => (degree[id] = (degree[id] || 0) + 1)));
    const nodes = data.nodes.filter((n) => degree[n.id]).sort((a, b) => degree[b.id] - degree[a.id]).slice(0, 60);
    const ids = new Set(nodes.map((n) => n.id));
    const edges = data.edges.filter((e) => ids.has(e.source) && ids.has(e.target) && e.source !== e.target);
    return { nodes, edges, degree, pos: layout(nodes, edges) };
  }, [data]);

  if (error) return <p className="error">{error}</p>;
  if (!view) return <p className="empty">Chargement du graphe…</p>;
  if (!view.nodes.length) return <p className="empty">Aucun graphe pour ce notebook.</p>;

  const names = Object.fromEntries(view.nodes.map((n) => [n.id, n.name]));
  const linked = view.edges.filter((e) => e.source === selected || e.target === selected);
  const near = new Set([selected, ...linked.flatMap((e) => [e.source, e.target])]);
  const open = async (e) => {
    try {
      const c = await api(`/chunks/${e.chunk_id}`);
      onSource({ ...c, facts: [`${names[e.source]} → ${e.type} → ${names[e.target]}`] });
    } catch (err) { setError(err.message); }
  };

  return (
    <div className="graph">
      <p className="small">{view.nodes.length} entités affichées. Cliquez sur une entité, puis sur une relation.</p>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Graphe de connaissances">
        {view.edges.map((e, i) => (
          <line key={i} x1={view.pos[e.source].x} y1={view.pos[e.source].y} x2={view.pos[e.target].x} y2={view.pos[e.target].y}
            stroke={linked.includes(e) ? "#17233b" : "#c3cad6"} strokeWidth={linked.includes(e) ? 2 : 1} />
        ))}
        {view.nodes.map((n) => (
          <g key={n.id} transform={`translate(${view.pos[n.id].x},${view.pos[n.id].y})`} tabIndex={0} role="button"
            opacity={selected && !near.has(n.id) ? 0.25 : 1} onClick={() => setSelected(n.id)}
            onKeyDown={(e) => e.key === "Enter" && setSelected(n.id)}>
            <circle r={5 + Math.min(view.degree[n.id], 8)} fill={COLORS[n.type] || "#5a6478"}><title>{`${n.name} (${n.type})`}</title></circle>
            {(view.degree[n.id] > 2 || near.has(n.id)) && <text x="12" y="4" fontSize="13">{n.name}</text>}
          </g>
        ))}
      </svg>
      <ul>
        {linked.map((e, i) => (
          <li key={i}><button className="link" onClick={() => open(e)}>{names[e.source]} → {e.type} → {names[e.target]}</button></li>
        ))}
      </ul>
    </div>
  );
}
