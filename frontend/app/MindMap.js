"use client";
import { useMemo, useState } from "react";

const DX = 290, DY = 40;

function layout(node, depth, id, collapsed, counter) {
  const kids = collapsed.has(id) ? [] : node.children || [];
  const out = { id, depth, label: node.label, passage: node.passage, hasKids: (node.children || []).length > 0, children: [] };
  if (!kids.length) out.y = counter.i++ * DY;
  else {
    out.children = kids.map((k, i) => layout(k, depth + 1, `${id}.${i}`, collapsed, counter));
    out.y = (out.children[0].y + out.children[out.children.length - 1].y) / 2;
  }
  return out;
}
const flat = (n) => [n, ...n.children.flatMap(flat)];

export default function MindMap({ tree, sources, onSource, dir }) {
  const [collapsed, setCollapsed] = useState(new Set());
  const { nodes, rows, depth } = useMemo(() => {
    const counter = { i: 0 };
    const root = layout(tree, 0, "r", collapsed, counter);
    const all = flat(root);
    return { nodes: all, rows: counter.i, depth: Math.max(...all.map((n) => n.depth)) };
  }, [tree, collapsed]);
  const byId = Object.fromEntries(nodes.map((n) => [n.id, n]));
  const toggle = (id) => setCollapsed((s) => { const t = new Set(s); t.has(id) ? t.delete(id) : t.add(id); return t; });
  const width = (n) => Math.min(250, 26 + Math.min(n.label.length, 32) * 7);

  return (
    <div className="mindmap" dir="ltr">
      <svg width={(depth + 1) * DX + 140} height={rows * DY + 30} role="img" aria-label="Carte mentale">
        <g transform="translate(10,20)">
          {nodes.flatMap((n) => n.children.map((c) => (
            <path key={c.id} fill="none" stroke="#9aa6bd" strokeWidth="1.5"
              d={`M${n.depth * DX + width(n)},${n.y} C${n.depth * DX + width(n) + 40},${n.y} ${c.depth * DX - 40},${c.y} ${c.depth * DX},${c.y}`} />
          )))}
          {nodes.map((n) => {
            const source = n.passage && sources.find((s) => s.n === n.passage);
            const w = width(n);
            return (
              <g key={n.id} transform={`translate(${n.depth * DX},${n.y})`} tabIndex={0} role="button"
                 onClick={() => (source ? onSource(source) : n.hasKids && toggle(n.id))}
                 onKeyDown={(e) => e.key === "Enter" && (source ? onSource(source) : n.hasKids && toggle(n.id))}>
                <rect y="-15" width={w} height="30" rx="15" className={`node d${Math.min(n.depth, 2)}`} />
                <text x="13" y="5" fontSize="13" className={`nodetext d${Math.min(n.depth, 2)}`} dir="auto">
                  {n.label.length > 32 ? n.label.slice(0, 31) + "…" : n.label}<title>{n.label}</title>
                </text>
                {n.hasKids && (
                  <g transform={`translate(${w + 12},0)`} onClick={(e) => { e.stopPropagation(); toggle(n.id); }}>
                    <circle r="9" fill="#fff" stroke="#9aa6bd" />
                    <text textAnchor="middle" y="4" fontSize="12">{collapsed.has(n.id) ? "+" : "−"}</text>
                  </g>
                )}
              </g>
            );
          })}
        </g>
      </svg>
      <p className="small">Cliquez sur un nœud pour lire le passage source, sur ± pour replier une branche.</p>
    </div>
  );
}
