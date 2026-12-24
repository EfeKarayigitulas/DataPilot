"""Fill the {{TOKENS}} in the report with the measured evaluation results.

Usage (from the project root, after `python -m eval.run_eval`):
    python report/fill_report.py [results/results_latest.json] [report/Final_Project_Report_DataPilot.docx]
Writes <report>_filled.docx next to the input and lists any token that is still unresolved.
Every sentence that interprets the numbers is chosen from the numbers themselves.
"""
import json
import re
import sys
from pathlib import Path

import docx

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
res_path = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "results" / "results_latest.json"
doc_path = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / "Final_Project_Report_DataPilot.docx"
FULL_SET = 30

data = json.loads(res_path.read_text(encoding="utf-8"))
meta, S = data["meta"], data["summary"]
bad = sum(1 for v in data["records"].values() for r in v if r.get("error"))
if bad or meta.get("token_usage", {}).get("calls", 0) == 0:
    sys.exit(f"Refusing to fill the report: {bad} run(s) had API errors / no LLM calls were made. "
             "Fix the API settings and re-run the evaluation.")
if meta.get("n_questions", 0) < FULL_SET:
    sys.exit(f"Refusing to fill the report: {res_path.name} holds a partial run ({meta.get('n_questions')} questions, "
             f"e.g. from --limit). Run the full evaluation first:  python -m eval.run_eval")
b, a = S["baseline"], S["datapilot"]
model = meta["model"].split(":", 1)[-1]  # "openai-compatible:gemini-x" -> "gemini-x"


def pct(x):
    return "n/a" if x is None else f"{100 * x:.1f}%"


def frac(s):
    return f"{s['recovered']} of {s['first_attempt_failures']}"


n = b["n"]
gain = 100 * (a["accuracy"] - b["accuracy"])
one_q = 100 / n  # one question in percentage points
ff, rec = a["first_attempt_failures"], a["recovered"]
wrong_a = round(n * (1 - a["accuracy"]))
silent_a = a["silent_errors"]

T = {
    "MODEL": model, "N": str(n),
    "ACC_BASE": pct(b["accuracy"]), "ACC_AGENT": pct(a["accuracy"]),
    "EXEC1_BASE": pct(b["first_attempt_exec_success"]), "EXEC1_AGENT": pct(a["first_attempt_exec_success"]),
    "FIRSTOK_BASE": pct(b["first_attempt_correct"]), "FIRSTOK_AGENT": pct(a["first_attempt_correct"]),
    "RECOV_BASE": frac(b), "RECOV_AGENT": frac(a),
    "FF_AGENT": str(ff),
    "SILENT_BASE": str(b["silent_errors"]), "SILENT_AGENT": str(silent_a),
    "RETRIES_BASE": f"{b['avg_retries']:.2f}", "RETRIES_AGENT": f"{a['avg_retries']:.2f}",
    "TIME_BASE": f"{b['avg_seconds']:.1f} s", "TIME_AGENT": f"{a['avg_seconds']:.1f} s",
    "GAIN": f"{gain:+.1f} percentage points",
}
for k in ("easy", "medium", "hard"):
    T[f"D_{k}_BASE"], T[f"D_{k}_AGENT"] = pct(b["by_difficulty"].get(k)), pct(a["by_difficulty"].get(k))
for k in ("sales", "titanic", "students"):
    T[f"S_{k}_BASE"], T[f"S_{k}_AGENT"] = pct(b["by_dataset"].get(k)), pct(a["by_dataset"].get(k))

# ---- interpretive sentences, each derived from the measured numbers
if ff == 0:
    T["RECOV_ABS_SENTENCE"] = "Every first attempt of DataPilot executed without error, so self-correction was never triggered."
    T["FF_SENTENCE"] = ("In the DataPilot configuration every first attempt executed without error, so the "
                        "self-correction loop was not needed on this test set.")
else:
    T["RECOV_ABS_SENTENCE"] = (f"Self-correction turned {rec} of {ff} failing first attempts into correct answers.")
    T["FF_SENTENCE"] = (f"In the DataPilot configuration, {ff} question(s) had a failing first attempt, of which "
                        f"{rec} were answered correctly after self-correction.")

T["TARGET_SENTENCE"] = ("The 80% accuracy target set in the project proposal was met." if a["accuracy"] >= 0.8
                        else "The 80% accuracy target set in the project proposal was not met.")
if silent_a == 0 and b["silent_errors"] == 0:
    T["SILENT_SENTENCE"] = "Neither configuration produced code that ran without error but gave a wrong answer."
else:
    T["SILENT_SENTENCE"] = (f"{silent_a} answer(s) came from code that ran without error but was wrong "
                            f"(baseline: {b['silent_errors']}).")

if wrong_a == 0:
    remaining = "DataPilot answered every question correctly, so no error pattern remains on this test set."
elif silent_a >= wrong_a - silent_a:
    remaining = (f"Of DataPilot's {wrong_a} wrong answer(s), {silent_a} came from code that ran without error but "
                 "misread the question, which the retry loop cannot detect.")
else:
    remaining = (f"Of DataPilot's {wrong_a} wrong answer(s), {wrong_a - silent_a} still failed after all retries and "
                 f"{silent_a} came from code that ran but gave a wrong answer.")

small = abs(gain) <= 2 * one_q + 1e-9  # a difference of at most two questions
if gain > 0 and not small:
    T["FINDING"] = "that planning and execution feedback improved accuracy over the baseline with the same model"
    lead = f"DataPilot improved accuracy over the baseline by {gain:+.1f} percentage points."
elif gain > 0:
    T["FINDING"] = ("a small accuracy gain for the agent configuration, within the variation expected on 30 questions, "
                    "while its main benefits are robustness, transparency and user control")
    lead = (f"DataPilot was {gain:+.1f} percentage points more accurate than the baseline; with 30 questions and one run "
            "this difference is within run-to-run variation.")
elif gain == 0 and b["accuracy"] >= 0.97:
    T["FINDING"] = ("that this model already solves the test set without planning or retries, so the questions are "
                    "too easy to measure the benefit of the agent loop (a ceiling effect)")
    level = "perfect" if b["accuracy"] == 1 else "near-perfect"
    lead = (f"Both configurations reached the same, {level} accuracy, so this test set is too easy for this model "
            "to separate them (a ceiling effect); the value of planning and self-correction has to be shown on harder "
            "questions or with weaker models.")
elif gain == 0:
    T["FINDING"] = ("that, on this test set, planning and retries did not change accuracy, so the benefit of the "
                    "agent loop is mainly robustness, transparency and user control")
    lead = "DataPilot and the baseline reached the same accuracy."
else:
    T["FINDING"] = ("that, on this test set, the agent configuration did not outperform the baseline, which we "
                    "analyse in the discussion")
    lead = (f"DataPilot was {gain:+.1f} percentage points less accurate than the baseline"
            + ("; with 30 questions and one run this difference is within run-to-run variation." if small else "."))

T["CONCL_FINDING"] = (f"With {model}, DataPilot answered {pct(a['accuracy'])} of the questions correctly against "
                      f"{pct(b['accuracy'])} for the baseline with the same model. {lead} "
                      + (f"Self-correction recovered {rec} of {ff} first-attempt failures. " if ff else
                         "No first attempt failed to execute, so self-correction was not exercised with the real "
                         "model; its behaviour is verified only by the automated tests. ")
                      + remaining)

d = docx.Document(str(doc_path))
pat = re.compile(r"\{\{(\w+)\}\}")


def paragraphs(doc):
    yield from doc.paragraphs
    for t in doc.tables:
        for row in t.rows:
            for c in row.cells:
                yield from c.paragraphs


for p in paragraphs(d):
    for r in p.runs:
        if "{{" in r.text:
            r.text = pat.sub(lambda m: T.get(m.group(1), m.group(0)), r.text)

left = sorted({m for p in paragraphs(d) for m in pat.findall(p.text)})
out = doc_path.with_name(doc_path.stem + "_filled.docx")
d.save(str(out))

# Abstract length check (template: 150-250 words)
paras = d.paragraphs
i = next((k for k, p in enumerate(paras) if p.style.name.startswith("Heading") and p.text.strip() == "Abstract"), None)
if i is not None:
    words = len(paras[i + 1].text.split())
    print(f"abstract: {words} words" + ("" if 150 <= words <= 250 else "  <-- OUTSIDE 150-250, shorten/extend it"))
print("saved", out)
print("unresolved tokens:", left or "none")
