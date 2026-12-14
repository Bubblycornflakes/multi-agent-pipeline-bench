"""Scoring and confidence intervals."""
import random
import re


def normalise(value):
    text = str(value).strip().strip(".").lower()
    text = re.sub(r"\b(credits?|kg|degrees?|km)\b", "", text).replace(",", "").strip()
    text = re.sub(r"^(bay|team|order|the)\s+", "", text)
    try:
        return f"{float(text):g}"
    except ValueError:
        return re.sub(r"\s+", " ", text)


def same(a, b):
    return normalise(a) == normalise(b)


def score(task, result):
    correct = {q: q in result["answers"] and same(result["answers"][q], a) for q, a in task["answers"].items()}
    return {"correct": correct, "parts": sum(correct.values()), "success": all(correct.values())}


def bootstrap(per_task, reps=10000, seed=1):
    """Mean and 95% percentile interval over tasks. `per_task` maps task id to a list of values (repeats are averaged first)."""
    means = [sum(v) / len(v) for _, v in sorted(per_task.items())]
    if not means:
        return 0.0, 0.0, 0.0
    rng = random.Random(seed)
    n = len(means)
    draws = sorted(sum(rng.choices(means, k=n)) / n for _ in range(reps))
    return sum(means) / n, draws[int(0.025 * reps)], draws[int(0.975 * reps) - 1]


def paired_difference(a, b):
    """Bootstrap of a minus b over the tasks both have."""
    return bootstrap({t: [sum(a[t]) / len(a[t]) - sum(b[t]) / len(b[t])] for t in a.keys() & b.keys()})
