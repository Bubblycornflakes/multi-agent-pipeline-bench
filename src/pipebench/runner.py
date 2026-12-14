"""Run every condition over one split and write one JSON file per condition.

    uv run python -m pipebench.runner --split dev
    uv run python -m pipebench.runner --split test
"""
import argparse
import json
from pathlib import Path

from .agents import Caller
from .faults import FaultPlan
from .graph import run_pipeline, run_single
from .models import OllamaModel
from .score import score

ROOT = Path(__file__).resolve().parents[2]
SYSTEMS = ("single", "single-handled", "pipeline", "pipeline-nojudge", "pipeline-unhandled")
FAULTS = ("none", "timeout", "malformed", "wrong", "mixed")
RATE, SEEDS = 0.3, (0, 1, 2)


def load_tasks(split):
    lines = (ROOT / "data" / "tasks.jsonl").read_text().splitlines()
    return [t for t in map(json.loads, lines) if t["split"] == split]


def run_one(task, system, plan, model, fallback):
    handling = system not in ("single", "pipeline-unhandled")
    caller = Caller(task["id"], model, fallback, handling, plan)
    if system.startswith("single"):
        result = run_single(task, caller)
    else:
        result = run_pipeline(task, caller, use_judge=system == "pipeline")
    return {"task": task["id"], "seed": plan.seed, **score(task, result), **result}


def run_condition(tasks, system, fault, model, fallback, seeds=SEEDS, rate=RATE):
    records = []
    for seed in seeds if fault != "none" else (0,):
        plan = FaultPlan(fault, 0.0 if fault == "none" else rate, seed)
        records += [run_one(t, system, plan, model, fallback) for t in tasks]
    return records


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=("dev", "test"), default="dev")
    ap.add_argument("--model", default="qwen3:8b")
    ap.add_argument("--fallback", default="qwen3:4b")
    ap.add_argument("--systems", nargs="*", default=list(SYSTEMS), choices=SYSTEMS)
    ap.add_argument("--faults", nargs="*", default=list(FAULTS), choices=FAULTS)
    ap.add_argument("--out")
    args = ap.parse_args(argv)
    out = Path(args.out) if args.out else ROOT / "results" / args.split
    out.mkdir(parents=True, exist_ok=True)
    model, fallback = OllamaModel(args.model), OllamaModel(args.fallback)
    tasks = load_tasks(args.split)
    for fault in args.faults:
        for system in args.systems:
            records = run_condition(tasks, system, fault, model, fallback)
            meta = {"system": system, "fault": fault, "model": model.name, "fallback": fallback.name, "rate": 0 if fault == "none" else RATE}
            body = ",\n".join(json.dumps(r, sort_keys=True) for r in records)
            (out / f"{system}__{fault}.json").write_text(f'{{"meta": {json.dumps(meta)},\n"records": [\n{body}\n]}}\n')
            ok = sum(r["success"] for r in records)
            parts = sum(r["parts"] for r in records)
            print(f"{fault:10} {system:20} tasks {ok}/{len(records)}  parts {parts}/{4 * len(records)}", flush=True)


if __name__ == "__main__":
    main()
