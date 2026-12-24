"""Streamlit smoke test using Streamlit's AppTest and a scripted LLM (no network)."""
from pathlib import Path

from streamlit.testing.v1 import AppTest

from datapilot import llm as llm_mod
from datapilot.llm import ScriptedLLM

APP = str(Path(__file__).resolve().parent.parent / "app.py")
PLAN = '{"plan": ["sum revenue"], "answer_type": "number", "chart": false, "assumptions": []}'


def test_app_starts_without_data():
    at = AppTest.from_file(APP, default_timeout=60).run()
    assert not at.exception
    assert any("sample dataset" in i.value for i in at.info)


def test_full_turn_with_approval(monkeypatch):
    fake = ScriptedLLM([PLAN, "```python\nresult = round(df['revenue'].sum(), 2)\n```", "Total revenue is 1293188.52."])
    monkeypatch.setattr(llm_mod, "make_llm", lambda *a, **k: fake)
    at = AppTest.from_file(APP, default_timeout=90).run()
    sample = next(sb for sb in at.sidebar.selectbox if "sample" in sb.label)
    sample.select("sales").run()
    assert not at.exception
    at.chat_input[0].set_value("What is the total revenue?").run()
    assert not at.exception
    assert any("Approve" in b.label for b in at.button)
    next(b for b in at.button if "Approve" in b.label).click().run()
    assert not at.exception
    assert any("1293188.52" in m.value for m in at.markdown)
