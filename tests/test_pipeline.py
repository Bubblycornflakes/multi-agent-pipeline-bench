import json

import pytest

from pipebench.agents import Caller
from pipebench.data import build_tasks
from pipebench.faults import FaultPlan, corrupt_answers
from pipebench.graph import run_pipeline, run_single
from pipebench.models import ScriptedModel
from pipebench.score import bootstrap, same, score

TASKS = build_tasks()
TASK = TASKS[0]
QIDS = list(TASK["questions"])


def reply(answers):
    return json.dumps({"answers": [{"id": q, "working": "", "answer": a} for q, a in answers.items()]})


def asked(user):
    return user.split("Questions:\n")[1].split("\n\nReply with")[0]


def perfect(role, system, user):
    """A scripted model that always knows the right answer for TASK."""
    if role == "planner":
        return json.dumps({"subtasks": [{"question_ids": QIDS[:2]}, {"question_ids": QIDS[2:]}]})
    if role == "judge":
        return json.dumps({"checks": [{"id": q, "my_answer": TASK["answers"][q], "ok": True} for q in QIDS if f"\n{q}: " in user]})
    return reply({q: a for q, a in TASK["answers"].items() if f"{q}: " in asked(user)})


def caller(script, handling=True, plan=FaultPlan(), fallback=None):
    return Caller(TASK["id"], ScriptedModel(script), ScriptedModel(fallback or script, "backup"), handling, plan)


def test_task_set():
    assert len(TASKS) == 30
    assert sum(t["split"] == "dev" for t in TASKS) == 10
    assert len({t["id"] for t in TASKS}) == 30
    assert all(len(t["questions"]) == len(t["answers"]) == 4 for t in TASKS)
    assert build_tasks() == TASKS


def test_clean_pipeline_succeeds_without_revision():
    result = run_pipeline(TASK, caller(perfect))
    assert score(TASK, result)["success"] and result["status"] == "ok"
    assert [c["role"] for c in result["calls"]] == ["planner", "worker", "worker", "judge"]


def test_only_the_judge_sees_proposed_answers():
    c = caller(perfect)
    run_pipeline(TASK, c)
    assert all(("Proposed answers" in user) == (role == "judge") for role, _, user in c.model.calls)


def test_judge_sends_back_a_wrong_answer_once():
    def script(role, system, user):
        if role == "worker" and "q1: " in asked(user):
            return reply({"q1": "999999", "q2": TASK["answers"]["q2"]})
        return perfect(role, system, user)

    result = run_pipeline(TASK, caller(script))
    assert score(TASK, result)["success"]
    assert [c["key"] for c in result["calls"] if c["role"] == "revise"] == ["q1"]
    assert not score(TASK, run_pipeline(TASK, caller(script), use_judge=False))["success"]


@pytest.mark.parametrize("bad", ["not json", '{"answers": []}'])
def test_retry_then_fallback_model(bad):
    def script(role, system, user):
        return bad

    result = run_single(TASK, caller(script, fallback=perfect))
    assert score(TASK, result)["success"]
    assert [c["model"] for c in result["calls"]] == ["scripted", "scripted", "backup"]
    assert result["calls"][0]["error"].startswith("bad output")


def test_timeout_without_handling_gives_clear_degraded_result():
    def script(role, system, user):
        if role == "worker":
            raise TimeoutError("slow")
        return perfect(role, system, user)

    result = run_pipeline(TASK, caller(script, handling=False), use_judge=False)
    assert result["status"] == "degraded" and result["answers"] == {}
    assert any("no answer for q1, q2, q3, q4" in f for f in result["flags"])


def test_planner_failure_falls_back_to_one_subtask_per_question():
    def script(role, system, user):
        return "nope" if role == "planner" else perfect(role, system, user)

    result = run_pipeline(TASK, caller(script))
    assert score(TASK, result)["success"]
    assert sum(c["role"] == "worker" for c in result["calls"]) == 4
    assert not score(TASK, run_pipeline(TASK, caller(script, handling=False)))["success"]


def test_judge_failure_marks_answers_unchecked():
    def script(role, system, user):
        return "nope" if role == "judge" else perfect(role, system, user)

    result = run_pipeline(TASK, caller(script))
    assert score(TASK, result)["success"] and result["status"] == "degraded"


def test_revision_that_disagrees_with_both_is_flagged():
    def script(role, system, user):
        if role == "judge":
            return json.dumps({"checks": [{"id": q, "my_answer": "-1" if q == "q1" else "", "ok": True} for q in QIDS]})
        if role == "revise":
            return reply({"q1": "-2"})
        return perfect(role, system, user)

    result = run_pipeline(TASK, caller(script))
    assert result["status"] == "degraded" and "q1 disputed" in result["flags"]


def test_faults_are_seeded_and_paired():
    plan = FaultPlan("mixed", 0.5, 3)
    keys = [plan.decide("t", "worker", str(i), 0) for i in range(200)]
    assert keys == [plan.decide("t", "worker", str(i), 0) for i in range(200)]
    assert {"timeout", "malformed", "wrong", None} == set(keys)
    assert all(FaultPlan("wrong", 1.0).decide("t", r, "k", 0) is None for r in ("planner", "judge"))
    assert all(FaultPlan("none", 1.0).decide("t", "worker", str(i), 0) is None for i in range(20))


@pytest.mark.parametrize("old", ["12", "ORD-301", "Orbit"])
def test_corrupted_answer_is_well_formed_and_wrong(old):
    new = json.loads(corrupt_answers(reply({"q1": old}), (0,)))["answers"][0]["answer"]
    assert new != old and not same(new, old)


def test_injected_timeout_on_every_call():
    result = run_pipeline(TASK, caller(perfect, plan=FaultPlan("timeout", 1.0)))
    assert result["status"] == "degraded" and result["answers"] == {}
    assert all(c["tokens"] == 0 for c in result["calls"])


def test_scoring_helpers():
    assert same("1,200 kg", "1200") and same("Bay B3.", "b3") and not same("12", "13")
    mean, low, high = bootstrap({"a": [1, 1], "b": [0, 0], "c": [1, 0]})
    assert mean == 0.5 and low <= mean <= high
