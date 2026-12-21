"""DataPilot Streamlit app.  Run with:  streamlit run app.py"""
import os
import tempfile
from pathlib import Path

import streamlit as st

from datapilot import llm as llm_mod
from datapilot.agent import DataPilotAgent
from datapilot.profiler import load_table

ROOT = Path(__file__).resolve().parent
SAMPLES = {p.stem: p for p in sorted((ROOT / "data").glob("*.csv"))}

st.set_page_config(page_title="DataPilot", page_icon="📊", layout="wide")
ss = st.session_state
ss.setdefault("messages", [])     # what is displayed
ss.setdefault("history", [])      # short-term memory passed to the agent
ss.setdefault("pending", None)    # code waiting for approval
ss.setdefault("agent", None)
ss.setdefault("agent_cfg", None)
ss.setdefault("data_path", None)
ss.setdefault("data_name", None)

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.title("📊 DataPilot")
    st.caption("Agentic data analysis: plan → code → approve → run → self-correct → explain")

    st.subheader("1. Data")
    up = st.file_uploader("Upload CSV / Excel", type=["csv", "tsv", "xlsx", "xls"])
    sample = st.selectbox("…or use a sample dataset", ["(none)"] + list(SAMPLES))
    new_path, new_name = None, None
    if up is not None:
        new_name = up.name
        if new_name != ss.data_name:  # write the upload once, not on every rerun
            tmp = Path(tempfile.mkdtemp(prefix="dp_upload_")) / up.name
            tmp.write_bytes(up.getvalue())
            new_path = str(tmp)
    elif sample != "(none)":
        new_path, new_name = str(SAMPLES[sample]), sample
    if new_name != ss.data_name:
        ss.data_path, ss.data_name = new_path, new_name
        ss.messages, ss.history, ss.pending = [], [], None  # new dataset = new conversation

    st.subheader("2. Model")
    providers = ["anthropic", "openai-compatible"]
    env_provider = os.getenv("DATAPILOT_PROVIDER", "").lower()
    default_idx = 1 if env_provider in ("openai", "openai-compatible") or (
        not env_provider and os.getenv("OPENAI_API_KEY") and not os.getenv("ANTHROPIC_API_KEY")) else 0
    provider = st.selectbox("Provider", providers, index=default_idx)
    default_model = "claude-sonnet-5-5" if provider == "anthropic" else "gemini-3.5-flash-lite"
    if (provider == "anthropic") == (default_idx == 0):
        default_model = os.getenv("DATAPILOT_MODEL") or default_model
    model = st.text_input("Model", value=default_model)
    base_url = (st.text_input("Base URL (OpenAI-compatible only)",
                              value=os.getenv("OPENAI_BASE_URL",
                                              "https://generativelanguage.googleapis.com/v1beta/openai/"))
                if provider != "anthropic" else None)
    api_key = st.text_input("API key (optional if set in environment)", type="password")

    st.subheader("3. Agent settings")
    require_approval = st.checkbox("Ask me to approve code before it runs", value=True)
    max_retries = st.slider("Self-correction retries", 0, 5, 3)
    use_plan = st.checkbox("Plan before coding", value=True)
    if st.button("Clear conversation"):
        ss.messages, ss.history, ss.pending = [], [], None
        st.rerun()


def get_agent() -> DataPilotAgent:
    cfg = (provider, model, base_url, api_key, require_approval, max_retries, use_plan)
    if ss.agent is None or ss.agent_cfg != cfg:
        llm = llm_mod.make_llm(provider, model, api_key or None, base_url or None)
        ss.agent = DataPilotAgent(llm, use_plan=use_plan, max_retries=max_retries,
                                  require_approval=require_approval)
        ss.agent_cfg = cfg
    return ss.agent


def finish(res: dict, question: str) -> None:
    ss.pending = None
    ss.messages.append({"role": "assistant", "res": res})
    if res["status"] == "ok":
        ss.history.append({"question": question, "code": res["code"], "answer": res["answer"]})


def handle(res: dict, question: str) -> None:
    if res["status"] == "awaiting_approval":
        ss.pending = {"res": res, "question": question}
    else:
        finish(res, question)


def render_result(res: dict) -> None:
    if res.get("plan") and res["plan"].get("plan"):
        with st.expander("Plan"):
            for i, step in enumerate(res["plan"]["plan"], 1):
                st.markdown(f"{i}. {step}")
    st.markdown(res.get("answer", ""))
    for fig in res.get("figures", []):
        st.image(fig)
    result = res.get("result")
    if isinstance(result, dict) and result.get("__dataframe__"):
        st.dataframe([dict(zip(result["columns"], r)) for r in result["rows"]])
    elif isinstance(result, dict) and result.get("__series__"):
        st.dataframe({"index": result["index"], result.get("name") or "value": result["values"]})
    elif result is not None and not isinstance(result, str):
        st.code(str(result), language="json")
    trace = res.get("trace", [])
    if trace:
        label = f"Code and execution log ({len(trace)} attempt{'s' if len(trace) != 1 else ''})"
        with st.expander(label):
            for t in trace:
                st.markdown(f"**Attempt {t['attempt']}** — {'✅ success' if t['ok'] else '❌ ' + str(t['error'])}")
                st.code(t["code"], language="python")


# ------------------------------------------------------------------ main area
st.header("Ask questions about your data")
if not ss.data_path:
    st.info("Upload a CSV/Excel file or pick a sample dataset in the sidebar to start.")
    st.stop()

st.caption(f"Dataset: **{ss.data_name}**")
with st.expander("Preview data"):
    st.dataframe(load_table(ss.data_path).head(20))

for m in ss.messages:
    with st.chat_message(m["role"]):
        if m["role"] == "user":
            st.markdown(m["content"])
        else:
            render_result(m["res"])

if ss.pending:
    p = ss.pending["res"]
    with st.chat_message("assistant"):
        st.warning(f"Review the generated code (attempt {p['attempt']}). It runs only after you approve.")
        if p.get("last_error"):
            st.caption(f"Previous attempt failed: {p['last_error']}")
        if p.get("plan") and p["plan"].get("plan"):
            with st.expander("Plan", expanded=True):
                for i, step in enumerate(p["plan"]["plan"], 1):
                    st.markdown(f"{i}. {step}")
        edited = st.text_area("Code (you can edit it)", value=p["code"], height=260, key=f"code_{p['thread_id']}_{p['attempt']}")
        c1, c2, _ = st.columns([1, 1, 4])
        agent = get_agent()
        if c1.button("✅ Approve & run", type="primary"):
            with st.spinner("Running in sandbox…"):
                res = agent.resume(p["thread_id"], True, edited)
            handle(res, ss.pending["question"])
            st.rerun()
        if c2.button("⛔ Reject"):
            res = agent.resume(p["thread_id"], False)
            finish(res, ss.pending["question"])
            st.rerun()
    st.stop()

question = st.chat_input("e.g. Which region had the highest total revenue? Plot revenue by month.")
if question:
    ss.messages.append({"role": "user", "content": question})
    try:
        agent = get_agent()
        with st.spinner("Planning and generating code…"):
            res = agent.start(question, ss.data_path, ss.history)
        handle(res, question)
    except Exception as e:
        ss.messages.append({"role": "assistant", "res": {"status": "failed", "answer": f"⚠️ {e}", "trace": []}})
    st.rerun()
