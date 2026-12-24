"""Build the final report from the instructor's template (keeps its styles and cover table).

Result numbers are written as {{TOKENS}}; run `python report/fill_report.py` after the
evaluation to replace them with the measured values.
"""
import copy
import re
from pathlib import Path

import docx
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

HERE = Path(__file__).resolve().parent
TEMPLATE = HERE / "Final_Project_Template.docx"
OUT = HERE / "Final_Project_Report_DataPilot.docx"

d = docx.Document(str(TEMPLATE))
body_paras = d.paragraphs

# ------------------------------------------------------------------ helpers
TOKEN_FMT = re.compile(r"(\*\*.+?\*\*|`.+?`)")


def add_runs(p, text, size=None, italic=False):
    for part in TOKEN_FMT.split(text):
        if not part:
            continue
        if part.startswith("**"):
            r = p.add_run(part[2:-2]); r.bold = True
        elif part.startswith("`"):
            r = p.add_run(part[1:-1]); r.font.name = "Consolas"
            r._element.rPr.rFonts.set(qn("w:eastAsia"), "Consolas")
            r.font.size = Pt((size or 11) - 1)
        else:
            r = p.add_run(part)
        if size and not part.startswith("`"):
            r.font.size = Pt(size)
        if italic:
            r.italic = True


class Cursor:
    def __init__(self, el):
        self.el = el

    def put(self, new_el):
        self.el.addnext(new_el)
        self.el = new_el

    def para(self, text, style="Normal", align=None, size=None, italic=False, space_after=6, keep_next=False):
        p = d.add_paragraph(style=style)
        add_runs(p, text, size=size, italic=italic)
        p.paragraph_format.space_after = Pt(space_after)
        if align == "center":
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif align == "justify":
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.keep_with_next = keep_next
        self.put(p._p)
        return p

    def h2(self, text):
        return self.para(text, style="Heading 2", keep_next=True, space_after=4)

    def figure(self, path, width_cm, caption):
        p = d.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.keep_with_next = True
        p.add_run().add_picture(str(path), width=Cm(width_cm))
        self.put(p._p)
        self.para(caption, align="center", size=9, italic=True, space_after=10)

    def table(self, caption, rows, widths, header=True, align_right_from=1, size=9):
        self.para(caption, align="center", size=9, italic=True, space_after=3, keep_next=True)
        t = d.add_table(rows=len(rows), cols=len(rows[0]))
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        tblPr = t._tbl.tblPr
        borders = OxmlElement("w:tblBorders")
        for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
            e = OxmlElement(f"w:{edge}")
            e.set(qn("w:val"), "single"); e.set(qn("w:sz"), "4"); e.set(qn("w:space"), "0"); e.set(qn("w:color"), "9CA3AF")
            borders.append(e)
        tblPr.append(borders)
        for i, row in enumerate(rows):
            for j, val in enumerate(row):
                c = t.cell(i, j)
                c.width = Cm(widths[j])
                p = c.paragraphs[0]
                p.paragraph_format.space_after = Pt(1)
                p.paragraph_format.space_before = Pt(1)
                add_runs(p, val, size=size)
                if j >= align_right_from and align_right_from >= 0:
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                if header and i == 0:
                    for r in p.runs:
                        r.bold = True
                    shd = OxmlElement("w:shd")
                    shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), "E5E7EB")
                    c._tc.get_or_add_tcPr().append(shd)
        self.put(t._tbl)
        self.para("", space_after=4)
        return t


def remove(p):
    p._element.getparent().remove(p._element)


def section(heading_idx, placeholder_idx):
    cur = Cursor(body_paras[heading_idx]._p)
    remove(body_paras[placeholder_idx])
    return cur


# ------------------------------------------------------------------ title + cover table
tp = body_paras[0]
for r in tp.runs[1:]:
    r._element.getparent().remove(r._element)
tp.runs[0].text = "DataPilot: An Agentic AI Assistant for Natural-Language Data Analysis"

PLACEHOLDER = "[…]"
cover = {
    1: "SE423 – Introduction to Agent AI",
    2: "[Group number]",
    3: "[Full name – Student ID]\n[Full name – Student ID]\n[Full name – Student ID]\n[Full name – Student ID]",
    4: "[Name of the member who uploads to STIX]",
    5: "[YouTube “Unlisted” link]",
    6: "[GitHub repository link]  (source code, README, evaluation scripts)",
    7: "[DD.MM.YYYY]",
}
for ridx, text in cover.items():
    cell = d.tables[0].rows[ridx - 1].cells[1]
    p = cell.paragraphs[0]
    for r in list(p.runs):
        r._element.getparent().remove(r._element)
    lines = text.split("\n")
    for k, line in enumerate(lines):
        if k:
            p.add_run().add_break()
        run = p.add_run(line)
        if line.startswith("["):
            run.font.highlight_color = WD_COLOR_INDEX.YELLOW

# ------------------------------------------------------------------ Abstract
cur = section(2, 3)
cur.para(
    "Analyzing tabular data requires programming skills that many students and small-business users lack, and "
    "general-purpose chatbots that write code rarely run it, verify it or recover from errors. This project presents "
    "DataPilot, an agentic assistant that answers natural-language questions about CSV and Excel files. Built as a "
    "LangGraph state machine, DataPilot profiles the dataset, plans the analysis, generates pandas code, asks the user "
    "to approve it, executes it in a restricted sandbox, feeds execution errors back to the model for up to three "
    "self-correction retries, and explains the result with text and charts. We evaluated the system on 30 questions "
    "over three datasets (one real, two synthetic) with the model {{MODEL}}, and compared it with a baseline that uses "
    "the same model but no planning and no retries. DataPilot answered {{ACC_AGENT}} of the questions correctly, "
    "against {{ACC_BASE}} for the baseline. {{RECOV_ABS_SENTENCE}} "
    "The sandbox and agent logic are covered by 53 automated tests. The results show {{FINDING}}. "
    "DataPilot lowers the barrier to data analysis while keeping the user in control of what code runs.",
    align="justify")

# ------------------------------------------------------------------ 1. Introduction
cur = section(4, 5)
cur.h2("1.1 Problem and motivation")
cur.para(
    "Questions such as “Which product had the highest sales per month?” or “What share of passengers survived in each "
    "class?” are routine, yet answering them in a spreadsheet or a notebook needs formulas, pandas code or statistics "
    "knowledge. Large language models (LLMs) can write such code [1], but a plain chatbot only returns text: it does "
    "not run the code, cannot tell whether it works, and often gives confident answers that were never computed. "
    "Correct answers matter in education, small businesses and research, where decisions follow directly from the "
    "numbers. A useful assistant should therefore compute the answer, check that the computation ran, repair it when "
    "it fails, and leave the user in control of the code that runs on their machine.", align="justify")
cur.h2("1.2 Related work")
cur.para(
    "Code-generating LLMs were popularised by Codex [1]. The ReAct paradigm interleaves reasoning and tool use [2], and "
    "feedback-driven methods such as Self-Refine [3] and Reflexion [4] show that models improve when they see the "
    "consequences of earlier attempts. For data science specifically, DS-1000 [5] and InfiAgent-DABench [6] are "
    "benchmarks of data-analysis code generation and agents. Practical tools such as the code-interpreter features of "
    "commercial assistants and the open-source PandasAI library [7] already combine LLMs with code execution. "
    "DataPilot is a small, transparent and reproducible implementation of this idea for a course setting. It differs "
    "from a simple code generator in three ways: it is an explicit state machine (LangGraph [8]) with a visible "
    "plan–execute–reflect loop, it asks for human approval before code runs, and it is evaluated against an ablated "
    "baseline with the same model so that the contribution of planning and self-correction can be measured.",
    align="justify")
cur.h2("1.3 Objectives")
for t in [
    "**O1.** Accept a CSV or Excel file and natural-language questions about it, including follow-up questions.",
    "**O2.** Implement a plan–execute–reflect loop that decomposes the question, generates pandas code, runs it and revises the code when errors occur.",
    "**O3.** Provide tools for data inspection, sandboxed code execution and chart generation, with structured (JSON) planner output.",
    "**O4.** Add a human-in-the-loop approval step and run all code in a restricted environment.",
    "**O5.** Evaluate answer accuracy, first-attempt execution success, recovery by self-correction and retry counts on 30 questions, against a baseline without planning and retries.",
]:
    cur.para(t, space_after=2, align="justify")
cur.h2("1.4 Report overview")
cur.para("Section 2 describes the architecture, the tools, the safety measures, the evaluation protocol and the results. "
         "Section 3 summarises the findings, limitations and future work.", align="justify")

# ------------------------------------------------------------------ 2. Method
cur = section(6, 7)
cur.h2("2.1 System overview")
cur.para(
    "DataPilot is written in Python with pandas [9] and matplotlib [10]. A Streamlit [11] web interface lets the user upload a file (or choose a sample "
    "dataset), type questions, review and edit the generated code, and see the answer, charts and a log of every "
    "attempt. The reasoning logic is a LangGraph state machine (Figure 1) whose state carries the question, the "
    "dataset profile, the plan, the current code, the execution trace and the conversation history. The LLM is accessed "
    "through a thin provider-independent wrapper that supports the Anthropic API [12] and any OpenAI-compatible endpoint. "
    "The evaluation used Google Gemini through its OpenAI-compatible endpoint [13]; the exact model is reported in "
    "Table 2.", align="justify")
cur.figure(HERE / "architecture.png", 15.5, "Figure 1. DataPilot architecture: LangGraph workflow with the self-correction loop and the supporting components.")
cur.h2("2.2 Agent workflow")
cur.para("The graph has six nodes:", space_after=2, keep_next=True)
for t in [
    "**Profile.** The dataset profiler produces a compact description: shape, column names, data types, non-null and unique counts, value ranges, category values, columns that look like dates stored as text, and the first rows (capped at 4,500 characters).",
    "**Plan.** The LLM returns a JSON object with the analysis steps, the expected answer type (number, text, list, table or chart) and assumptions. The output is parsed and validated; malformed JSON falls back to a one-step plan.",
    "**Generate code.** The LLM writes pandas/matplotlib code that stores its final answer in a variable named `result`. The prompt states the sandbox rules, the column names and conventions such as percentages on a 0–100 scale.",
    "**Approve.** When approval is enabled, the graph is suspended with LangGraph’s `interrupt` mechanism and a checkpointer until the user approves, edits or rejects the code. Approval is requested again for every retry because retries are new code.",
    "**Execute.** The code runs in the sandbox (Section 2.4). Runtime errors, sandbox violations, timeouts and a missing `result` variable all count as failures.",
    "**Explain.** The LLM turns the verified result into a short answer in the user’s language. After the final failure, the agent reports the last error instead of inventing an answer.",
]:
    cur.para(t, space_after=2, align="justify")
cur.para(
    "**Self-correction.** After a failed execution the graph returns to the code-generation node. The new prompt "
    "contains the previous code, the error message with the offending line and any printed output, so the model can "
    "repair it. At most N = 3 retries are allowed (four executions in total). **Memory.** The last three turns "
    "(question, code and answer) are added to the prompts so that follow-ups such as “now group that by month” can be "
    "resolved.", align="justify", space_after=6)
cur.h2("2.3 Tools")
cur.para(
    "The agent uses three tools, implemented as typed Python functions that the graph nodes call: (i) the dataset "
    "profiler, (ii) the code executor, which returns a structured result (success flag, JSON-serialised answer, standard "
    "output, error text, figures and run time) and (iii) chart capture, which saves every matplotlib figure created by "
    "the code and shows it in the interface. Series and data frames are serialised to JSON so that they can be "
    "displayed and compared automatically.", align="justify")
cur.h2("2.4 Safety")
cur.para(
    "Running model-written code is risky, so execution is restricted in four layers: (1) a static check of the code’s "
    "syntax tree allows only 17 data-science libraries and rejects dangerous builtins (`open`, `exec`, `eval`, "
    "`getattr`, …), private or dunder attributes and file or system access through pandas and matplotlib (for example "
    "`read_csv`, `to_csv`, `savefig`); (2) the code runs in a separate Python process in isolated mode with an empty "
    "environment, a temporary working directory and restricted builtins and imports; (3) the network is disabled in "
    "that process; and (4) CPU time (20 s) and memory (3 GB) are limited (with resource limits on Linux and macOS, "
    "where file size is also capped at 50 MB, and with a job object on Windows, which also forbids starting child "
    "processes), with a wall-clock timeout on top. The user also sees and can edit the code before it runs. This design is defence in depth for a "
    "course prototype and is not a hardened security boundary; a production deployment should add container or "
    "virtual-machine isolation.", align="justify")
cur.h2("2.5 Evaluation protocol")
cur.para(
    "**Data.** Three datasets (Table 1) with ten questions each: a synthetic retail sales file, the real Titanic "
    "passenger dataset [14] and a synthetic student-performance file with 5% missing values. The synthetic files are "
    "generated by a seeded script, so the experiment is reproducible. **Questions.** The 30 questions are balanced "
    "across three difficulty levels (easy: single aggregation; medium: group-by, ranking or missing values; hard: "
    "dates, derived columns, filters or multi-step logic). The unit and rounding of each answer are stated in the "
    "question. **Ground truth.** It is computed by independent reference pandas code that runs in the same sandbox, "
    "so no answer is typed by hand. **Scoring.** An answer is correct if it matches the ground truth after "
    "normalisation (relative tolerance 0.1% or absolute tolerance 0.011; text compared case-insensitively; "
    "dictionaries by key; lists ordered only where the question asks for a ranking).", align="justify")
cur.table("Table 1. Evaluation datasets.", [
    ["Dataset", "Rows × columns", "Origin", "Notes"],
    ["sales", "1,200 × 10", "Synthetic (seed 42)", "Dates stored as text; categories, regions, discounts"],
    ["titanic", "891 × 15", "Real (seaborn-data) [14]", "Missing ages and decks; survival data"],
    ["students", "500 × 11", "Synthetic (seed 7)", "5% missing study hours; scores, attendance, GPA"],
], [2.6, 3.0, 4.0, 6.4], align_right_from=-1)
cur.para(
    "**Configurations.** Both use the same model and prompts. The baseline generates code once and executes it once "
    "(no planning step, no error feedback, no retries). DataPilot adds the planning step and up to three "
    "self-correction retries. **Metrics.** “Answer accuracy”: share of correct final answers. “First-attempt "
    "execution success”: share of questions whose first code ran without error. “Recovered”: questions whose first "
    "attempt failed but whose final answer is correct. “Silent errors”: code that ran without error but gave a wrong "
    "answer. “Average retries” per question.", align="justify")
cur.h2("2.6 Results")
cur.para(
    "**Software verification.** The implementation is covered by 53 automated tests, all passing: 27 sandbox tests "
    "(16 dangerous code patterns rejected, timeouts, memory limit, serialisation, figure capture), 13 agent tests with "
    "a scripted stand-in for the LLM (happy path, self-correction after an error, retry limit, approval, rejection, "
    "edited code, memory, charts), 7 answer-comparison tests, 4 tests of the evaluation set and 2 interface tests. "
    "These tests verify the control logic, not the quality of a real model.", align="justify")
cur.para(
    "**Model evaluation.** Table 2 reports the end-to-end results with the model {{MODEL}} on {{N}} questions. "
    "DataPilot reached {{ACC_AGENT}} accuracy against {{ACC_BASE}} for the baseline ({{GAIN}}). {{TARGET_SENTENCE}} "
    "{{FF_SENTENCE}} {{SILENT_SENTENCE}} Average times include waiting for the provider’s rate limits, so they "
    "measure the whole pipeline rather than model speed alone.", align="justify")
cur.table("Table 2. Main results on the 30-question test set.", [
    ["Metric", "Baseline (no plan, no retry)", "DataPilot (plan + self-correction)"],
    ["Answer accuracy", "{{ACC_BASE}}", "{{ACC_AGENT}}"],
    ["First-attempt execution success", "{{EXEC1_BASE}}", "{{EXEC1_AGENT}}"],
    ["Correct without any retry", "{{FIRSTOK_BASE}}", "{{FIRSTOK_AGENT}}"],
    ["Recovered by self-correction", "{{RECOV_BASE}}", "{{RECOV_AGENT}}"],
    ["Silent errors (ran, wrong answer)", "{{SILENT_BASE}}", "{{SILENT_AGENT}}"],
    ["Average retries per question", "{{RETRIES_BASE}}", "{{RETRIES_AGENT}}"],
    ["Average time per question", "{{TIME_BASE}}", "{{TIME_AGENT}}"],
], [6.0, 4.7, 5.3])
cur.table("Table 3. Accuracy by difficulty and by dataset.", [
    ["Subset", "Baseline", "DataPilot"],
    ["Easy questions", "{{D_easy_BASE}}", "{{D_easy_AGENT}}"],
    ["Medium questions", "{{D_medium_BASE}}", "{{D_medium_AGENT}}"],
    ["Hard questions", "{{D_hard_BASE}}", "{{D_hard_AGENT}}"],
    ["sales (synthetic)", "{{S_sales_BASE}}", "{{S_sales_AGENT}}"],
    ["titanic (real)", "{{S_titanic_BASE}}", "{{S_titanic_AGENT}}"],
    ["students (synthetic)", "{{S_students_BASE}}", "{{S_students_AGENT}}"],
], [6.0, 4.7, 5.3])
cur.para(
    "With 30 questions and one run per configuration, a difference of one or two questions is within normal "
    "variation, so the numbers should be read as indicative. Self-correction can only react to failures that the "
    "sandbox can observe (exceptions, blocked code, timeouts, a missing result). It cannot detect code that runs but "
    "answers the wrong question, which is why silent errors are reported separately.", align="justify")

# ------------------------------------------------------------------ 3. Conclusion
cur = section(8, 9)
cur.para(
    "**Achievements.** We built DataPilot, a working agentic data-analysis assistant that profiles a dataset, plans, "
    "writes and runs pandas code, asks for human approval, repairs its own errors, remembers recent turns and explains "
    "results with text and charts. It is delivered with a Streamlit interface, a sandboxed executor, a reproducible "
    "30-question evaluation suite with automatically computed ground truth, and 53 automated tests.",
    align="justify")
cur.para("**Findings.** {{CONCL_FINDING}}", align="justify")
cur.para(
    "**Limitations.** (1) The retry loop reacts to errors, not to wrong answers, so it cannot catch silent errors. "
    "(2) The evaluation is small: 30 questions, three single-table datasets (two synthetic), one model and one run; "
    "a test set that the model already solves cannot show the effect of planning and retries. "
    "(3) The sandbox is best-effort protection, not a security boundary. (4) Tools are Python functions called by "
    "graph nodes and the planner uses JSON output; we did not use the provider’s native function-calling interface. "
    "(5) Only single-table files are supported, and very large files are not handled.", align="justify")
cur.para(
    "**Future work.** Add a verification step that cross-checks answers (for example by running an independent second "
    "solution and comparing); support multi-table analysis and joins; isolate execution in containers; use native "
    "tool calling; evaluate on harder questions and larger public benchmarks such as DS-1000 [5] and "
    "InfiAgent-DABench [6] with several models and repeated runs.", align="justify")

# ------------------------------------------------------------------ References
cur = section(10, 11)
# Numbered in order of first citation (IEEE style).
refs = [
    "M. Chen et al., “Evaluating large language models trained on code,” arXiv:2107.03374, 2021.",
    "S. Yao et al., “ReAct: Synergizing reasoning and acting in language models,” in Proc. Int. Conf. Learning Representations (ICLR), 2023.",
    "A. Madaan et al., “Self-Refine: Iterative refinement with self-feedback,” in Proc. Advances in Neural Information Processing Systems (NeurIPS), 2023.",
    "N. Shinn et al., “Reflexion: Language agents with verbal reinforcement learning,” in Proc. NeurIPS, 2023.",
    "Y. Lai et al., “DS-1000: A natural and reliable benchmark for data science code generation,” in Proc. 40th Int. Conf. Machine Learning (ICML), PMLR, vol. 202, 2023, pp. 18319–18345.",
    "X. Hu et al., “InfiAgent-DABench: Evaluating agents on data analysis tasks,” in Proc. 41st Int. Conf. Machine Learning (ICML), PMLR, vol. 235, 2024, pp. 19544–19572.",
    "G. Venturi, “PandasAI,” GitHub repository. [Online]. Available: https://github.com/sinaptik-ai/pandas-ai (accessed Dec. 21, 2026).",
    "LangChain, “LangGraph documentation.” [Online]. Available: https://langchain-ai.github.io/langgraph/ (accessed Dec. 21, 2026).",
    "W. McKinney, “Data structures for statistical computing in Python,” in Proc. 9th Python in Science Conf. (SciPy), 2010, pp. 56–61.",
    "J. D. Hunter, “Matplotlib: A 2D graphics environment,” Computing in Science & Engineering, vol. 9, no. 3, pp. 90–95, 2007.",
    "Streamlit Inc., “Streamlit documentation.” [Online]. Available: https://docs.streamlit.io (accessed Dec. 21, 2026).",
    "Anthropic, “Claude API documentation.” [Online]. Available: https://docs.claude.com (accessed Dec. 21, 2026).",
    "Google, “OpenAI compatibility – Gemini API documentation.” [Online]. Available: https://ai.google.dev/gemini-api/docs/openai (accessed Dec. 21, 2026).",
    "M. Waskom, “seaborn: statistical data visualization,” J. Open Source Softw., vol. 6, no. 60, p. 3021, 2021. Titanic data: https://github.com/mwaskom/seaborn-data",
]
for i, r in enumerate(refs, 1):
    p = cur.para(f"[{i}] {r}", size=10, space_after=3)
    p.paragraph_format.left_indent = Cm(0.9)
    p.paragraph_format.first_line_indent = Cm(-0.9)

d.save(str(OUT))
print("saved", OUT)
