"""DataPilot agent: a LangGraph state machine with a plan -> code -> approve -> execute -> reflect loop.

            +---------+   +------+   +---------+   +--------+   +---------+
  START --> | profile |-->| plan |-->| codegen |-->| approve|-->| execute |--+
            +---------+   +------+   +----^----+   +---+----+   +----+----+  |
                                          |  error &   | rejected    | ok    |
                                          +--retries---+-------------+       |
                                             left (reflection)        v      |
                                                                  +---------+|
                                                       END <------| explain |<
                                                                  +---------+
"""
from __future__ import annotations

import json
import re
import uuid
from typing import Any, TypedDict

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from . import prompts
from .executor import run_code
from .llm import LLM
from .profiler import profile_file


class State(TypedDict, total=False):
    question: str
    data_path: str
    history: list[dict]
    profile: str
    plan: dict
    code: str
    exec: dict
    figures: list[bytes]
    attempts: int
    trace: list[dict]
    last_error: str | None
    last_stdout: str | None
    answer: str
    status: str  # ok | failed | rejected


def extract_code(text: str) -> str:
    m = re.findall(r"```(?:python|py)?\s*\n(.*?)```", text, flags=re.S | re.I)
    if m:
        return m[0].strip()
    # unterminated fence or raw code
    t = re.sub(r"^```(?:python|py)?\s*", "", text.strip(), flags=re.I)
    return t.strip()


def parse_plan(text: str) -> dict:
    m = re.search(r"\{.*\}", text, flags=re.S)
    if m:
        try:
            obj = json.loads(m.group(0))
            steps = obj.get("plan", [])
            if isinstance(steps, list):
                return {"plan": [str(s) for s in steps],
                        "answer_type": obj.get("answer_type", "text"),
                        "chart": bool(obj.get("chart", False)),
                        "assumptions": [str(a) for a in obj.get("assumptions", [])]}
        except (json.JSONDecodeError, AttributeError):
            pass
    return {"plan": [text.strip()[:500]], "answer_type": "text", "chart": False, "assumptions": []}


def history_text(history: list[dict] | None, n: int = 3) -> str:
    if not history:
        return ""
    out = ["PREVIOUS TURNS (use them to resolve follow-up questions such as 'group that by month')"]
    for h in history[-n:]:
        out.append(f"Q: {h['question']}\nCode:\n```python\n{h.get('code', '')}\n```\nAnswer: {h.get('answer', '')}")
    return "\n".join(out) + "\n\n"


def build_graph(llm: LLM, *, use_plan: bool = True, max_retries: int = 3, require_approval: bool = False):
    def profile_node(s: State) -> dict:
        return {"profile": profile_file(s["data_path"]), "attempts": 0, "trace": [],
                "last_error": None, "last_stdout": None}

    def plan_node(s: State) -> dict:
        if not use_plan:
            return {"plan": {}}
        raw = llm.complete(prompts.PLAN_SYSTEM,
                           [{"role": "user", "content": prompts.build_plan_message(
                               s["profile"], s["question"], history_text(s.get("history")))}], max_tokens=800)
        return {"plan": parse_plan(raw)}

    def codegen_node(s: State) -> dict:
        retrying = s.get("last_error") is not None
        msg = prompts.build_code_message(
            s["profile"], s["question"], s.get("plan"), history_text(s.get("history")),
            prev_code=s.get("code") if retrying else None,
            error=s.get("last_error"), prev_stdout=s.get("last_stdout"))
        raw = llm.complete(prompts.CODE_SYSTEM, [{"role": "user", "content": msg}], max_tokens=2500)
        return {"code": extract_code(raw)}

    def approve_node(s: State) -> dict:
        if not require_approval:
            return {}
        decision = interrupt({"code": s["code"], "attempt": s["attempts"] + 1, "plan": s.get("plan")})
        if not decision.get("approved", False):
            return {"status": "rejected", "answer": "Execution was cancelled: the generated code was not approved."}
        edited = decision.get("code")
        return {"code": edited} if edited else {}

    def execute_node(s: State) -> dict:
        res = run_code(s["code"], s["data_path"])
        ok, error = res.ok, res.error
        result = res.result
        if ok and result is None:
            if res.stdout.strip():
                result = res.stdout.strip()
            else:
                ok, error = False, "The code ran but did not assign the final answer to a variable named `result`."
        step = {"attempt": s["attempts"] + 1, "code": s["code"], "ok": ok, "error": error,
                "stdout": res.stdout, "duration": round(res.duration, 3), "blocked": res.blocked}
        return {"exec": {"ok": ok, "result": result, "error": error, "stdout": res.stdout},
                "figures": res.figures if ok else [],
                "attempts": s["attempts"] + 1, "trace": s["trace"] + [step],
                "last_error": None if ok else error, "last_stdout": res.stdout}

    def explain_node(s: State) -> dict:
        ex = s["exec"]
        if not ex["ok"]:
            return {"status": "failed",
                    "answer": f"I could not complete the analysis after {s['attempts']} attempt(s). "
                              f"Last error: {ex['error']}"}
        raw = llm.complete(prompts.EXPLAIN_SYSTEM,
                           [{"role": "user", "content": prompts.build_explain_message(
                               s["question"], ex["result"], ex["stdout"], len(s.get("figures", [])))}],
                           max_tokens=500)
        return {"status": "ok", "answer": raw.strip()}

    def after_approve(s: State) -> str:
        return END if s.get("status") == "rejected" else "execute"

    def after_execute(s: State) -> str:
        if s["exec"]["ok"]:
            return "explain"
        return "codegen" if (s["attempts"] - 1) < max_retries else "explain"

    g = StateGraph(State)
    g.add_node("profile", profile_node)
    g.add_node("plan", plan_node)
    g.add_node("codegen", codegen_node)
    g.add_node("approve", approve_node)
    g.add_node("execute", execute_node)
    g.add_node("explain", explain_node)
    g.add_edge(START, "profile")
    g.add_edge("profile", "plan")
    g.add_edge("plan", "codegen")
    g.add_edge("codegen", "approve")
    g.add_conditional_edges("approve", after_approve, {END: END, "execute": "execute"})
    g.add_conditional_edges("execute", after_execute, {"codegen": "codegen", "explain": "explain"})
    g.add_edge("explain", END)
    return g.compile(checkpointer=MemorySaver())


class DataPilotAgent:
    """Convenience wrapper around the graph (one-shot runs and interactive approval)."""

    def __init__(self, llm: LLM, *, use_plan: bool = True, max_retries: int = 3,
                 require_approval: bool = False) -> None:
        self.llm = llm
        self.require_approval = require_approval
        self.graph = build_graph(llm, use_plan=use_plan, max_retries=max_retries,
                                 require_approval=require_approval)

    @staticmethod
    def _cfg(thread_id: str) -> dict:
        return {"configurable": {"thread_id": thread_id}}

    def _package(self, thread_id: str, out: dict) -> dict:
        if out.get("__interrupt__"):
            payload = out["__interrupt__"][0].value
            return {"status": "awaiting_approval", "thread_id": thread_id, "code": payload["code"],
                    "attempt": payload["attempt"], "plan": payload.get("plan"),
                    "trace": out.get("trace", []), "last_error": out.get("last_error")}
        trace = out.get("trace", [])
        return {"status": out.get("status", "failed"), "thread_id": thread_id, "answer": out.get("answer", ""),
                "code": out.get("code", ""), "result": (out.get("exec") or {}).get("result"),
                "figures": out.get("figures", []), "plan": out.get("plan"), "trace": trace,
                "attempts": out.get("attempts", 0), "retries": max(0, out.get("attempts", 0) - 1),
                "first_attempt_ok": bool(trace and trace[0]["ok"])}

    def start(self, question: str, data_path: str, history: list[dict] | None = None) -> dict:
        tid = uuid.uuid4().hex
        out = self.graph.invoke({"question": question, "data_path": str(data_path), "history": history or []},
                                self._cfg(tid))
        return self._package(tid, out)

    def resume(self, thread_id: str, approved: bool, code: str | None = None) -> dict:
        out = self.graph.invoke(Command(resume={"approved": approved, "code": code}), self._cfg(thread_id))
        return self._package(thread_id, out)

    def run(self, question: str, data_path: str, history: list[dict] | None = None) -> dict:
        """Non-interactive run (approval is auto-granted when it is enabled)."""
        res = self.start(question, data_path, history)
        while res["status"] == "awaiting_approval":
            res = self.resume(res["thread_id"], True)
        return res
