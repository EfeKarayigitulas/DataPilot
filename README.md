# DataPilot – an agentic AI assistant for natural-language data analysis

SE423 Introduction to Agent AI – final group project.

DataPilot answers questions about a CSV/Excel file. A LangGraph agent **profiles** the data, **plans**, **writes pandas code**,
asks you to **approve** it, **runs it in a sandbox**, **repairs its own errors** (up to N retries) and **explains** the result
with text and charts.

```
profile -> plan -> generate code -> approve (human) -> execute (sandbox) --error--> back to generate code
                                                                       \--ok--> explain -> answer
```

## Quick start

```bash
pip install -r requirements.txt
python -m eval.make_datasets            # creates data/sales.csv, students.csv, titanic.csv
streamlit run app.py
```

The code reads its settings from environment variables (it does not load a `.env` file; `.env.example` only lists
them). The reported evaluation used Google Gemini through its OpenAI-compatible endpoint:

```powershell
# Windows PowerShell (Linux/macOS: export NAME=value)
$env:OPENAI_API_KEY = "<your Gemini key from aistudio.google.com/apikey>"
$env:OPENAI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
$env:DATAPILOT_PROVIDER = "openai"
$env:DATAPILOT_MODEL = "gemini-3.5-flash-lite"
```

For Claude set `ANTHROPIC_API_KEY`, `DATAPILOT_PROVIDER=anthropic` and a Claude model instead. On Windows,
`run_all.bat` installs everything, runs the evaluation and fills the report in one go.

In the sidebar choose a sample dataset (or upload your own), ask a question and review the code before it runs.

## Project layout

| Path | Purpose |
|---|---|
| `datapilot/agent.py` | LangGraph state machine (profile, plan, codegen, approve, execute, explain) |
| `datapilot/executor.py`, `_runner.py` | Sandboxed code execution (AST allow-list, subprocess, limits, no network) |
| `datapilot/profiler.py` | Dataset profiling tool |
| `datapilot/llm.py`, `prompts.py` | Provider-independent LLM wrapper and prompts |
| `app.py` | Streamlit interface |
| `eval/` | 30-question evaluation (datasets, reference answers, runner) |
| `tests/` | 53 automated tests (`pytest -q`) – they use a scripted fake LLM and need no API key |
| `report/` | Report builder and the `fill_report.py` script |

## Run the evaluation (needs an API key; the Gemini free tier is enough)

```bash
python -m eval.run_eval --limit 3       # quick smoke test first
python -m eval.run_eval                 # baseline vs DataPilot on 30 questions
python report/build_report.py           # (re)builds the report with {{TOKENS}} from the template
python report/fill_report.py            # writes the measured numbers into report/..._filled.docx
```

Results are saved in `results/` (`results_latest.json` plus a Markdown table). `--repeats 3` averages over three runs.
`fill_report.py` refuses partial (`--limit`) runs and runs with API errors, so the report never shows made-up numbers.

## Safety note

Model-written code runs in a separate process with an import allow-list, blocked file/network access and CPU/memory
limits, and the user approves it first. This is defence in depth for a course project, not a hardened security boundary:
for real deployments add container isolation.
