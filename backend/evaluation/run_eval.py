"""Evaluation comparative des configurations de recherche.

Usage (backend arrete, Ollama et Neo4j demarres) :
    python -m evaluation.run_eval <notebook_id> [--generate]
Une question a un `gold` : des phrases du document qui doivent figurer dans
les passages recuperes. `gold` vide = question hors corpus (refus attendu).
"""
import csv
import json
import sys
import time
from pathlib import Path

from app import chat, llm, vectors
from app.db import SessionLocal
from app.graph import norm
from app.retrieval import MIN_SCORE, retrieve

HERE = Path(__file__).parent
CONFIGS = {"dense": dict(mode="dense", use_graph=False),
           "hybride": dict(mode="hybrid", use_graph=False),
           "hybride+graphe": dict(mode="hybrid", use_graph=True)}


def rank_of(sources: list[dict], gold: list[str]) -> int | None:
    """Rang (1 = premier) du premier passage contenant une phrase de reference."""
    phrases = [norm(g) for g in gold]
    for i, s in enumerate(sources, 1):
        if any(p in norm(s["text"]) for p in phrases):
            return i
    return None


def main(notebook_id: int, generate: bool):
    questions = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
    rows, stats = [], {c: {"hit1": 0, "hit4": 0, "mrr": 0.0, "refus_ok": 0, "refus_faux": 0, "temps": 0.0} for c in CONFIGS}
    n_in = sum(1 for q in questions if q["gold"])
    n_out = len(questions) - n_in
    for q in questions:
        top = vectors.search(notebook_id, q["question"], 1)
        score = round(top[0][1], 3) if top else None
        for name, cfg in CONFIGS.items():
            with SessionLocal() as db:
                t = time.time()
                sources = retrieve(notebook_id, q["question"], db, chat.TOP_K, **cfg)
                elapsed = time.time() - t
            st = stats[name]
            st["temps"] += elapsed
            rank = rank_of(sources, q["gold"]) if q["gold"] else None
            if q["gold"]:
                st["hit1"] += rank == 1
                st["hit4"] += rank is not None
                st["mrr"] += 1 / rank if rank else 0
                st["refus_faux"] += not sources
            else:
                st["refus_ok"] += not sources
            row = {"question": q["question"], "config": name, "score_dense_max": score,
                   "refus": not sources, "rang": rank, "secondes": round(elapsed, 1), "reponse": "", "note_manuelle": ""}
            if generate and sources:
                answer = llm.generate(chat.SYSTEM, chat.build_prompt(sources, q["question"]))
                row["reponse"] = chat.check_citations(answer, sources)
            rows.append(row)
        print(f"{q['question'][:55]:55} score dense : {score}")
    out = HERE / "resultats.csv"
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"\nSeuil de refus : {MIN_SCORE} | {n_in} questions dans le corpus, {n_out} hors corpus")
    print(f"{'configuration':16} {'Hit@1':>6} {'Hit@4':>6} {'MRR':>6} {'refus ok':>9} {'faux refus':>11} {'s/requete':>10}")
    for name, st in stats.items():
        print(f"{name:16} {st['hit1']/n_in:6.2f} {st['hit4']/n_in:6.2f} {st['mrr']/n_in:6.2f} "
              f"{st['refus_ok']}/{n_out:<7} {st['refus_faux']}/{n_in:<9} {st['temps']/len(questions):10.2f}")
    print(f"\nDétails : {out}")


if __name__ == "__main__":
    main(int(sys.argv[1]), "--generate" in sys.argv)
