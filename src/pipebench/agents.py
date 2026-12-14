"""Prompts, output validation and the guarded model call with retries and fallback."""
import json
import re

from . import faults

ANSWER_FORMAT = (
    'Reply with JSON only: {"answers": [{"id": "q1", "working": "...", "answer": "..."}]}. '
    "Give one entry for every question you are asked, in order. In working, quote the lines of the documents you use and show any "
    "arithmetic, before giving the answer. Each answer is only the value: a plain number, or the exact name or code from the "
    "documents. No units, no explanation."
)
PLANNER_SYSTEM = (
    "You split a job into subtasks for separate workers. Group the questions so that each subtask can be answered on its own. "
    "Use 2 to 4 subtasks. Each question id appears in exactly one subtask, never twice, and no subtask is empty. "
    'Reply with JSON only: {"subtasks": [{"question_ids": ["q1"]}]}'
)
WORKER_SYSTEM = "You answer questions using only the documents. Apply every notice, rule and correction in them. " + ANSWER_FORMAT
SINGLE_SYSTEM = WORKER_SYSTEM
JUDGE_SYSTEM = (
    "You check proposed answers against the documents. For each question, work it out yourself from the documents, applying every "
    "notice, rule and correction, showing short working. Then compare with the proposed answer. "
    'Reply with JSON only: {"checks": [{"id": "q1", "working": "...", "my_answer": "...", "ok": true}]}. '
    "Give one check for every question listed, not only the first."
)


def render(task, qids):
    docs = "\n\n".join(f"### {name}\n{body}" for name, body in task["docs"].items())
    qs = "\n".join(f"{q}: {task['questions'][q]}" for q in qids)
    return f"Documents:\n\n{docs}\n\nQuestions:\n{qs}\n\nReply with one entry for each of these ids: {', '.join(qids)}."


def parse_json(text):
    match = re.search(r"\{.*\}", text, re.S)
    if not match:
        raise ValueError("no JSON object")
    return json.loads(match.group(0))


def valid_answers(qids):
    def check(data):
        found = {str(e["id"]): str(e.get("answer", "")).strip() for e in data["answers"]}
        missing = [q for q in qids if not found.get(q)]
        if missing:
            raise ValueError(f"no answer for {', '.join(missing)}")
        return {q: found[q] for q in qids}

    return check


def valid_plan(qids):
    def check(data):
        groups = [[str(q) for q in s["question_ids"]] for s in data["subtasks"]]
        flat = [q for g in groups for q in g]
        if sorted(flat) != sorted(qids) or not all(groups):
            raise ValueError("every question id must appear in exactly one subtask")
        return groups

    return check


def valid_checks(qids):
    def check(data):
        found = {str(c["id"]): c for c in data["checks"]}
        if any(q not in found or not isinstance(found[q].get("ok"), bool) for q in qids):
            raise ValueError("every question needs a check with a true or false 'ok'")
        return {q: {"ok": found[q]["ok"], "my_answer": str(found[q].get("my_answer", "")).strip()} for q in qids}

    return check


class Caller:
    """One guarded model call. With handling: retry once with the error, then try the fallback model. Without: one attempt."""

    def __init__(self, task_id, model, fallback=None, handling=True, plan=faults.FaultPlan()):
        self.task_id, self.model, self.fallback = task_id, model, fallback
        self.handling, self.plan = handling, plan

    def __call__(self, role, key, system, user, validate):
        """Return (value or None, list of attempt records)."""
        models = [self.model, self.model, self.fallback or self.model] if self.handling else [self.model]
        log, note = [], ""
        for attempt, model in enumerate(models):
            fault = self.plan.decide(self.task_id, role, key, attempt)
            rec = {"role": role, "key": key, "attempt": attempt, "model": model.name, "fault": fault,
                   "error": None, "output": "", "tokens": 0, "seconds": 0.0}
            log.append(rec)
            try:
                if fault == "timeout":
                    raise faults.InjectedTimeout("injected timeout")
                reply = model.complete(role, system, user + note)
                rec["tokens"] = reply.prompt_tokens + reply.completion_tokens
                rec["seconds"] = round(reply.seconds, 3)
                text = reply.text
                if fault == "malformed":
                    text = faults.truncate(text)
                elif fault == "wrong":
                    text = faults.corrupt_answers(text, (self.plan.seed, self.task_id, role, key, attempt))
                rec["output"] = text[:1500]
                return validate(parse_json(text)), log
            except (TimeoutError, OSError) as exc:
                rec["error"] = f"timeout: {exc}"
            except (ValueError, KeyError, TypeError, AttributeError) as exc:
                rec["error"] = f"bad output: {exc}"[:200]
                note = f"\n\nYour previous reply was rejected ({rec['error'][:120]}). Reply again with valid JSON only."
        return None, log
