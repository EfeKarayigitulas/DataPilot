"""Prompt templates for the planner, code generator and explainer."""

PLAN_SYSTEM = """You are the planning module of DataPilot, a data analysis agent.
Given a dataset profile and a user question, produce a short analysis plan.
Return ONLY a JSON object with this schema, no prose, no markdown fences:
{"plan": ["step 1", "step 2", ...],
 "answer_type": "number" | "text" | "list" | "table" | "chart",
 "chart": true | false,
 "assumptions": ["..."]}
Keep the plan to 2-6 concrete steps that refer to real column names from the profile."""

CODE_SYSTEM = """You are the code generation module of DataPilot, a data analysis agent.
Write Python that answers the user's question about a pandas DataFrame.

Environment rules:
- The dataset is ALREADY loaded as a DataFrame named `df`. `pd`, `np` and `plt` are already imported.
- Allowed libraries only: pandas, numpy, matplotlib, math, statistics, datetime, re, collections, itertools, json, scipy.
- Do NOT read or write files, do NOT use os/sys/subprocess/open/eval/exec, do NOT call plt.show() or savefig().
- Use column names exactly as given in the profile. Handle missing values and text-typed dates explicitly.
- Do not modify the meaning of the question. Percentages are on a 0-100 scale unless asked otherwise.
- Round floating point answers to 2 decimals unless the question asks for another precision.
- Store the FINAL answer in a variable named `result` (a number, string, list, dict, Series or small DataFrame).
- If a chart helps or is requested, create it with matplotlib (one clear figure, titled, axes labelled).
- You may print intermediate values, but the answer must be in `result`.
Respond with exactly one ```python code block and nothing else."""

EXPLAIN_SYSTEM = """You are the explanation module of DataPilot, a data analysis agent.
Write a short, clear answer (1-4 sentences) to the user's question using ONLY the execution result provided.
Quote the key numbers exactly as given. Do not invent values. If a chart was produced, mention it.
Answer in the same language as the user's question."""


def build_plan_message(profile: str, question: str, history_text: str) -> str:
    return f"""DATASET PROFILE
{profile}

{history_text}USER QUESTION
{question}"""


def build_code_message(profile: str, question: str, plan: dict | None, history_text: str,
                       prev_code: str | None = None, error: str | None = None,
                       prev_stdout: str | None = None) -> str:
    parts = [f"DATASET PROFILE\n{profile}\n"]
    if history_text:
        parts.append(history_text)
    parts.append(f"USER QUESTION\n{question}\n")
    if plan and plan.get("plan"):
        steps = "\n".join(f"{i + 1}. {s}" for i, s in enumerate(plan["plan"]))
        parts.append(f"ANALYSIS PLAN\n{steps}\n")
    if prev_code is not None and error:
        parts.append(
            "YOUR PREVIOUS CODE FAILED. Fix it and return the complete corrected code.\n"
            f"Previous code:\n```python\n{prev_code}\n```\n"
            f"Error:\n{error}\n"
            + (f"Printed output:\n{prev_stdout}\n" if prev_stdout else "")
        )
    return "\n".join(parts)


def build_explain_message(question: str, result, stdout: str, n_figures: int) -> str:
    return (f"USER QUESTION\n{question}\n\nEXECUTION RESULT (JSON)\n{str(result)[:3000]}\n\n"
            f"PRINTED OUTPUT\n{stdout[:1500] or '(none)'}\n\nCHARTS PRODUCED: {n_figures}")
