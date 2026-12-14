"""Seeded fault injection. The same (seed, task, role, key, attempt) always gets the same decision, so conditions are paired."""
import hashlib
import json
from dataclasses import dataclass

KINDS = ("timeout", "malformed", "wrong")


class InjectedTimeout(TimeoutError):
    pass


def _unit(*parts):
    digest = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2**64


@dataclass(frozen=True)
class FaultPlan:
    kind: str = "none"  # none, timeout, malformed, wrong or mixed
    rate: float = 0.0
    seed: int = 0

    def decide(self, task, role, key, attempt):
        if self.kind == "none" or _unit(self.seed, task, role, key, attempt) >= self.rate:
            return None
        kind = self.kind
        if kind == "mixed":
            kind = KINDS[int(_unit("kind", self.seed, task, role, key, attempt) * len(KINDS))]
        # A silently wrong answer only makes sense for an agent that answers questions.
        if kind == "wrong" and role not in ("worker", "single", "revise"):
            return None
        return kind


def truncate(text):
    return text[: max(1, len(text) // 2)]


def corrupt_answers(text, seed_parts):
    """Change one answer to a plausible wrong value while keeping the output well formed."""
    try:
        data = json.loads(text)
        answers = data["answers"]
        entry = answers[int(_unit("q", *seed_parts) * len(answers))]
        old = str(entry["answer"]).strip()
    except (ValueError, KeyError, TypeError, IndexError):
        return text
    step = 1 + int(_unit("step", *seed_parts) * 4)
    try:
        entry["answer"] = str(int(float(old.replace(",", ""))) + step)
    except ValueError:
        digits = "".join(c for c in old if c.isdigit())
        entry["answer"] = old.replace(digits, str(int(digits) + step)) if digits else f"{old} B"
    return json.dumps(data)
