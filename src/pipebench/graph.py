"""The pipeline: plan, parallel workers, judge, one round of revision, finalise. Plus the single-agent baseline."""
import operator
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from . import agents
from .score import same


class State(TypedDict, total=False):
    task: dict
    groups: list
    answers: Annotated[dict, operator.or_]
    calls: Annotated[list, operator.add]
    flags: Annotated[list, operator.add]
    rejected: dict
    unverified: list
    group: list


def build(caller, use_judge=True):
    def plan(state):
        task = state["task"]
        qids = list(task["questions"])
        user = agents.render(task, qids)
        groups, log = caller("planner", "plan", agents.PLANNER_SYSTEM, user, agents.valid_plan(qids))
        flags = []
        if groups is None:
            if not caller.handling:
                return {"groups": [], "calls": log, "flags": ["planner failed"]}
            groups, flags = [[q] for q in qids], ["planner failed: one subtask per question"]
        return {"groups": groups, "calls": log, "flags": flags}

    def fan_out(state):
        sends = [Send("worker", {"task": state["task"], "group": g}) for g in state["groups"]]
        return sends or "finalise"

    def worker(state):
        group = state["group"]
        key = "+".join(group)
        value, log = caller("worker", key, agents.WORKER_SYSTEM, agents.render(state["task"], group), agents.valid_answers(group))
        if value is None:
            return {"calls": log, "flags": [f"worker {key} failed"]}
        return {"answers": value, "calls": log}

    def judge(state):
        task, answers = state["task"], state.get("answers", {})
        qids = list(task["questions"])
        missing = {q: None for q in qids if q not in answers}
        present = [q for q in qids if q in answers]
        if not present:
            return {"rejected": missing, "unverified": []}
        proposed = "\n".join(f"{q}: {answers[q]}" for q in present)
        user = agents.render(task, present) + f"\n\nProposed answers:\n{proposed}"
        checks, log = caller("judge", "judge", agents.JUDGE_SYSTEM, user, agents.valid_checks(present))
        if checks is None:
            return {"rejected": missing, "unverified": present, "calls": log, "flags": ["judge failed: answers not checked"]}
        # The judge's own value decides: a "false" verdict next to a matching value is not a disagreement.
        bad = {
            q: c["my_answer"]
            for q, c in checks.items()
            if (not same(c["my_answer"], answers[q]) if c["my_answer"] else not c["ok"])
        }
        return {"rejected": bad | missing, "unverified": [], "calls": log}

    def send_back(state):
        rejected = state.get("rejected") or {}
        if not rejected:
            return "finalise"
        return [Send("revise", {"task": state["task"], "group": [q], "rejected": rejected, "answers": state.get("answers", {})})
                for q in sorted(rejected)]

    def revise(state):
        q = state["group"][0]
        user = agents.render(state["task"], [q])
        old = state["answers"].get(q)
        if old is not None:
            other = state["rejected"].get(q)
            user += f"\n\nA first answer was {old!r}" + (f" and a checker got {other!r}" if other else " and a checker disagreed")
            user += ". Either may be wrong. Work it out again carefully."
        value, log = caller("revise", q, agents.WORKER_SYSTEM, user, agents.valid_answers([q]))
        if value is None:
            return {"calls": log, "flags": [f"revision of {q} failed"]}
        update = {"answers": value, "calls": log}
        first_check = state["rejected"].get(q)
        # Still disputed: neither the first answer nor the checker agrees with the revision.
        if old is not None and not same(value[q], old) and not (first_check and same(value[q], first_check)):
            update["flags"] = [f"{q} disputed"]
        return update

    def finalise(state):
        return {}

    g = StateGraph(State)
    g.add_node("plan", plan)
    g.add_node("worker", worker)
    g.add_node("finalise", finalise)
    g.add_edge(START, "plan")
    g.add_conditional_edges("plan", fan_out, ["worker", "finalise"])
    if use_judge:
        g.add_node("judge", judge)
        g.add_node("revise", revise)
        g.add_edge("worker", "judge")
        g.add_conditional_edges("judge", send_back, ["revise", "finalise"])
        g.add_edge("revise", "finalise")
    else:
        g.add_edge("worker", "finalise")
    g.add_edge("finalise", END)
    return g.compile()


def _result(task, answers, calls, flags, unverified=()):
    missing = [q for q in task["questions"] if q not in answers]
    flags = sorted(flags)
    if missing:
        flags.append("no answer for " + ", ".join(missing))
    # A failure that was repaired later does not degrade the result; a gap, an unchecked or a disputed answer does.
    degraded = bool(missing) or bool(unverified) or any(f.endswith("disputed") for f in flags)
    order = {"planner": 0, "single": 0, "worker": 1, "judge": 2, "revise": 3}
    calls = sorted(calls, key=lambda c: (order[c["role"]], c["key"], c["attempt"]))
    return {"answers": answers, "status": "degraded" if degraded else "ok", "flags": flags, "calls": calls}


def run_pipeline(task, caller, use_judge=True):
    public = {k: task[k] for k in ("id", "docs", "questions")}  # the agents never see the ground truth
    out = build(caller, use_judge).invoke({"task": public})
    return _result(task, out.get("answers", {}), out.get("calls", []), out.get("flags", []), out.get("unverified", []))


def run_single(task, caller):
    qids = list(task["questions"])
    value, log = caller("single", "all", agents.SINGLE_SYSTEM, agents.render(task, qids), agents.valid_answers(qids))
    return _result(task, value or {}, log, [] if value else ["agent failed"])
