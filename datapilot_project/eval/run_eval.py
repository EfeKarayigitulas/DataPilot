"""Evaluate DataPilot against a no-plan / no-retry baseline on the 30 questions.

Usage:
    python -m eval.run_eval                       # uses DATAPILOT_PROVIDER / API keys from the environment
    python -m eval.run_eval --provider anthropic --model claude-sonnet-5-5 --repeats 1
    python -m eval.run_eval --limit 5             # quick smoke run

Two configurations are compared with the SAME model and prompts:
  baseline : single code generation, executed once (no planning step, no error feedback, no retries)
  datapilot: planning step + execution + self-correction loop (up to --max-retries retries)

Outputs (in ./results): eval_<timestamp>.json, eval_<timestamp>.md and results_latest.json
"""
from __future__ import annotations

import argparse
import json
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from datapilot.agent import DataPilotAgent
from datapilot.compare import answers_match
from datapilot.llm import make_llm

from .questions import ROOT, build_truth, dataset_path

CONFIGS = {
    "baseline": dict(use_plan=False, max_retries=0),
    "datapilot": dict(use_plan=True, max_retries=3),
}


def run_one(agent: DataPilotAgent, q: dict) -> dict:
    t0 = time.time()
    try:
        res = agent.run(q["question"], str(dataset_path(q["dataset"])))
        err = None
    except Exception as e:  # API failure etc.: count as a failed question but keep going
        res, err = {"status": "error", "trace": [], "attempts": 0, "retries": 0, "result": None}, repr(e)
    trace = res.get("trace", [])
    correct = res.get("status") == "ok" and answers_match(q["truth"], res.get("result"), q.get("ordered", False))
    first_ok = bool(trace and trace[0]["ok"])
    first_correct = bool(correct and res.get("attempts") == 1)  # right answer without any retry
    return {
        "id": q["id"], "dataset": q["dataset"], "difficulty": q["difficulty"],
        "status": res.get("status"), "correct": correct, "first_attempt_exec_ok": first_ok,
        "first_attempt_correct": first_correct,
        "attempts": res.get("attempts", 0), "retries": res.get("retries", 0),
        "recovered": bool(trace and not trace[0]["ok"] and correct),
        "silent_error": bool(res.get("status") == "ok" and not correct),  # ran fine but wrong answer
        "result": res.get("result"), "truth": q["truth"], "error": err,
        "last_error": next((t["error"] for t in reversed(trace) if t.get("error")), None),
        "seconds": round(time.time() - t0, 2),
    }


def summarize(rows: list[dict]) -> dict:
    n = len(rows)
    if n == 0:
        return {}
    first_fail = [r for r in rows if not r["first_attempt_exec_ok"]]
    s = {
        "n": n,
        "accuracy": sum(r["correct"] for r in rows) / n,
        "first_attempt_exec_success": sum(r["first_attempt_exec_ok"] for r in rows) / n,
        "first_attempt_correct": sum(r["first_attempt_correct"] for r in rows) / n,
        "first_attempt_failures": len(first_fail),
        "recovered": sum(r["recovered"] for r in rows),
        "recovery_rate": (sum(r["recovered"] for r in rows) / len(first_fail)) if first_fail else None,
        "silent_errors": sum(r["silent_error"] for r in rows),
        "avg_retries": sum(r["retries"] for r in rows) / n,
        "avg_seconds": sum(r["seconds"] for r in rows) / n,
    }
    for key in ("dataset", "difficulty"):
        groups = defaultdict(list)
        for r in rows:
            groups[r[key]].append(r["correct"])
        s[f"by_{key}"] = {k: sum(v) / len(v) for k, v in groups.items()}
    return s


def to_markdown(meta: dict, summ: dict) -> str:
    b, d = summ["baseline"], summ["datapilot"]
    pct = lambda x: "n/a" if x is None else f"{100 * x:.1f}%"
    L = [f"# DataPilot evaluation ({meta['timestamp']})", "",
         f"Model: `{meta['model']}`; questions: {meta['n_questions']}; repeats: {meta['repeats']}", "",
         "| Metric | Baseline (no plan, no retry) | DataPilot (plan + self-correction) |", "|---|---|---|",
         f"| Answer accuracy | {pct(b['accuracy'])} | {pct(d['accuracy'])} |",
         f"| First-attempt execution success | {pct(b['first_attempt_exec_success'])} | {pct(d['first_attempt_exec_success'])} |",
         f"| First-attempt correct answers | {pct(b['first_attempt_correct'])} | {pct(d['first_attempt_correct'])} |",
         f"| Runs recovered by self-correction | {b['recovered']} of {b['first_attempt_failures']} | {d['recovered']} of {d['first_attempt_failures']} |",
         f"| Silent errors (ran OK, wrong answer) | {b['silent_errors']} | {d['silent_errors']} |",
         f"| Average retries per question | {b['avg_retries']:.2f} | {d['avg_retries']:.2f} |",
         f"| Average time per question (s) | {b['avg_seconds']:.1f} | {d['avg_seconds']:.1f} |", "",
         "## Accuracy by difficulty", "", "| Difficulty | Baseline | DataPilot |", "|---|---|---|"]
    for k in ("easy", "medium", "hard"):
        L.append(f"| {k} | {pct(b['by_difficulty'].get(k))} | {pct(d['by_difficulty'].get(k))} |")
    L += ["", "## Accuracy by dataset", "", "| Dataset | Baseline | DataPilot |", "|---|---|---|"]
    for k in ("sales", "titanic", "students"):
        L.append(f"| {k} | {pct(b['by_dataset'].get(k))} | {pct(d['by_dataset'].get(k))} |")
    return "\n".join(L) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider"); ap.add_argument("--model"); ap.add_argument("--base-url")
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--max-retries", type=int, default=3)
    a = ap.parse_args()

    questions = build_truth()[: a.limit]
    llm = make_llm(a.provider, a.model, base_url=a.base_url)
    CONFIGS["datapilot"]["max_retries"] = a.max_retries
    agents = {name: DataPilotAgent(llm, **cfg) for name, cfg in CONFIGS.items()}

    records: dict[str, list[dict]] = {k: [] for k in CONFIGS}
    for rep in range(a.repeats):
        for q in questions:
            for name, agent in agents.items():
                row = run_one(agent, q)
                row["repeat"] = rep
                records[name].append(row)
                if row["error"] and rep == 0 and q is questions[0]:
                    raise SystemExit(f"\nSTOP: the LLM call failed on the very first question:\n  {row['error']}\n"
                                     "Check the API key, the model name and the base URL, then run again.")
                print(f"[{rep}] {q['id']:>3} {name:<9} correct={row['correct']!s:<5} attempts={row['attempts']} {row['seconds']}s", flush=True)

    n_err = sum(1 for v in records.values() for r in v if r["error"])
    total = sum(len(v) for v in records.values())
    if n_err > 0.1 * total:
        sample = next(r["error"] for v in records.values() for r in v if r["error"])
        raise SystemExit(f"\nSTOP: {n_err} of {total} runs failed with API errors (example: {sample}).\n"
                         "Results were NOT saved because they would be meaningless.")
    summ = {k: summarize(v) for k, v in records.items()}
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    meta = {"timestamp": ts, "model": llm.name, "n_questions": len(questions), "repeats": a.repeats,
            "max_retries": a.max_retries, "token_usage": llm.usage}
    out = {"meta": meta, "summary": summ, "records": records}
    resdir = ROOT / "results"; resdir.mkdir(exist_ok=True)
    (resdir / f"eval_{ts}.json").write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")
    (resdir / "results_latest.json").write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")
    md = to_markdown(meta, summ)
    (resdir / f"eval_{ts}.md").write_text(md, encoding="utf-8")
    print("\n" + md)


if __name__ == "__main__":
    main()
