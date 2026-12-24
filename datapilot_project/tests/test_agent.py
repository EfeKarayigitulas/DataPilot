"""Pipeline tests with a scripted stand-in for the LLM.

These tests verify the agent logic (plan -> code -> approve -> execute -> reflect -> explain).
They say nothing about the quality of a real model: that is measured by eval/run_eval.py.
"""
from datapilot.agent import DataPilotAgent, extract_code, parse_plan
from datapilot.llm import ScriptedLLM

PLAN = '{"plan": ["sum column a"], "answer_type": "number", "chart": false, "assumptions": []}'


def code(s):
    return f"```python\n{s}\n```"


def test_extract_code_and_parse_plan():
    assert extract_code("text\n```python\nx=1\n```\nmore") == "x=1"
    assert extract_code("x = 2") == "x = 2"
    assert parse_plan("noise " + PLAN)["plan"] == ["sum column a"]
    assert parse_plan("not json")["plan"] == ["not json"]


def test_happy_path_first_attempt(csv_path):
    llm = ScriptedLLM([PLAN, code("result = int(df['a'].sum())"), "The sum is 10."])
    out = DataPilotAgent(llm).run("sum of a?", csv_path)
    assert out["status"] == "ok" and out["result"] == 10 and out["attempts"] == 1
    assert out["first_attempt_ok"] and out["retries"] == 0 and "10" in out["answer"]


def test_self_correction_after_error(csv_path):
    llm = ScriptedLLM([PLAN,
                       code("result = df['wrong_col'].sum()"),      # fails with KeyError
                       code("result = int(df['a'].sum())"),         # fixed after seeing the error
                       "The sum is 10."])
    out = DataPilotAgent(llm, max_retries=3).run("sum of a?", csv_path)
    assert out["status"] == "ok" and out["attempts"] == 2 and out["retries"] == 1
    assert not out["first_attempt_ok"] and out["trace"][0]["ok"] is False
    # the retry prompt must contain the previous code and the error message
    retry_prompt = llm.calls[2][1][0]["content"]
    assert "wrong_col" in retry_prompt and "KeyError" in retry_prompt


def test_retry_limit_respected(csv_path):
    llm = ScriptedLLM(lambda system, msgs: PLAN if "planning" in system else code("result = df['nope']"))
    out = DataPilotAgent(llm, max_retries=2).run("q", csv_path)
    assert out["status"] == "failed" and out["attempts"] == 3  # 1 try + 2 retries
    assert "could not complete" in out["answer"].lower()


def test_no_retry_baseline_configuration(csv_path):
    llm = ScriptedLLM([code("result = df['nope']")])
    out = DataPilotAgent(llm, use_plan=False, max_retries=0).run("q", csv_path)
    assert out["status"] == "failed" and out["attempts"] == 1
    assert len(llm.calls) == 1  # no planning call, no retry call


def test_missing_result_variable_triggers_retry(csv_path):
    llm = ScriptedLLM([PLAN, code("x = df['a'].sum()"), code("result = int(df['a'].sum())"), "Sum is 10."])
    out = DataPilotAgent(llm).run("q", csv_path)
    assert out["status"] == "ok" and out["attempts"] == 2
    assert "result" in out["trace"][0]["error"]


def test_sandbox_violation_is_fed_back(csv_path):
    llm = ScriptedLLM([PLAN, code("import os\nresult = os.getcwd()"), code("result = 1"), "One."])
    out = DataPilotAgent(llm).run("q", csv_path)
    assert out["trace"][0]["blocked"] and out["status"] == "ok" and out["attempts"] == 2


def test_human_approval_approve(csv_path):
    llm = ScriptedLLM([PLAN, code("result = int(df['a'].sum())"), "Sum is 10."])
    agent = DataPilotAgent(llm, require_approval=True)
    r = agent.start("q", csv_path)
    assert r["status"] == "awaiting_approval" and "df['a'].sum()" in r["code"]
    assert len(llm.calls) == 2  # nothing executed yet, explain not called
    r = agent.resume(r["thread_id"], True)
    assert r["status"] == "ok" and r["result"] == 10


def test_human_approval_reject(csv_path):
    llm = ScriptedLLM([PLAN, code("result = 1")])
    agent = DataPilotAgent(llm, require_approval=True)
    r = agent.start("q", csv_path)
    r = agent.resume(r["thread_id"], False)
    assert r["status"] == "rejected" and r["attempts"] == 0 and r["trace"] == []


def test_human_edit_of_code(csv_path):
    llm = ScriptedLLM([PLAN, code("result = 1"), "Edited result is 99."])
    agent = DataPilotAgent(llm, require_approval=True)
    r = agent.start("q", csv_path)
    r = agent.resume(r["thread_id"], True, "result = 99")
    assert r["status"] == "ok" and r["result"] == 99 and r["trace"][0]["code"] == "result = 99"


def test_approval_asked_again_on_retry(csv_path):
    llm = ScriptedLLM([PLAN, code("result = df['bad']"), code("result = 5"), "Five."])
    agent = DataPilotAgent(llm, require_approval=True)
    r = agent.start("q", csv_path)
    r = agent.resume(r["thread_id"], True)
    assert r["status"] == "awaiting_approval" and r["attempt"] == 2 and r["last_error"]
    r = agent.resume(r["thread_id"], True)
    assert r["status"] == "ok" and r["result"] == 5


def test_memory_followup_includes_previous_turn(csv_path):
    llm = ScriptedLLM([PLAN, code("result = 1"), "ok"])
    history = [{"question": "first question", "code": "result = df['a'].sum()", "answer": "10"}]
    DataPilotAgent(llm).run("now group that by b", csv_path, history)
    assert "first question" in llm.calls[1][1][0]["content"] and "df['a'].sum()" in llm.calls[1][1][0]["content"]


def test_chart_returned(csv_path):
    llm = ScriptedLLM([PLAN, code("plt.bar(df['b'], df['a'])\nplt.title('x')\nresult = 'chart'"), "Chart drawn."])
    out = DataPilotAgent(llm).run("plot", csv_path)
    assert out["status"] == "ok" and len(out["figures"]) == 1
