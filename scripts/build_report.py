"""Build README tables, the chart and the trace viewer from results/test.

    uv run python scripts/build_report.py          # write
    uv run python scripts/build_report.py --check  # exit 1 if README tables are out of date
"""
import json
import re
import statistics
import sys
from pathlib import Path

from pipebench.agents import parse_json
from pipebench.runner import FAULTS, SYSTEMS
from pipebench.score import bootstrap, paired_difference, same

ROOT = Path(__file__).resolve().parent.parent
LABELS = {
    "single": "Single agent",
    "single-handled": "Single agent + retries and fallback",
    "pipeline": "Pipeline (handling and judge)",
    "pipeline-nojudge": "Pipeline + handling, no judge",
    "pipeline-unhandled": "Pipeline, no handling",
}
FAULT_LABELS = {"none": "No faults", "timeout": "Timeouts", "malformed": "Malformed output", "wrong": "Wrong answers", "mixed": "Mixed"}


def load(split="test"):
    data = {}
    for path in sorted((ROOT / "results" / split).glob("*.json")):
        doc = json.loads(path.read_text())
        data[(doc["meta"]["system"], doc["meta"]["fault"])] = doc["records"]
    return data


def per_task(records, key):
    out = {}
    for r in records:
        out.setdefault(r["task"], []).append(float(key(r)))
    return out


def parts(r):
    return r["parts"] / len(r["correct"])


def success(r):
    return r["success"]


def pct(records, key):
    mean, low, high = bootstrap(per_task(records, key))
    return f"{mean:.0%} ({low:.0%} to {high:.0%})"


def diff(a, b, key):
    mean, low, high = paired_difference(per_task(a, key), per_task(b, key))
    return f"{100 * mean:+.0f} points ({100 * low:+.0f} to {100 * high:+.0f})"


def table(header, rows):
    out = ["| " + " | ".join(header) + " |", "| " + " | ".join("---" for _ in header) + " |"]
    return "\n".join(out + ["| " + " | ".join(str(c) for c in r) + " |" for r in rows])


def tokens(r):
    return sum(c["tokens"] for c in r["calls"])


def seconds(r):
    return sum(c["seconds"] for c in r["calls"])


def headline(data):
    rows = []
    for s in ("single", "pipeline-nojudge", "pipeline"):
        rs = data[(s, "none")]
        rows.append([LABELS[s], pct(rs, success), pct(rs, parts), f"{statistics.median(map(tokens, rs)):,.0f}",
                     f"{statistics.median(map(seconds, rs)):.1f}"])
    base, pipe, nojudge = data[("single", "none")], data[("pipeline", "none")], data[("pipeline-nojudge", "none")]
    n = len(base)
    return (
        table(["System, no injected faults", "Tasks fully correct", "Questions correct", "Median tokens per task",
               "Median model seconds per task"], rows)
        + f"\n\n{n} test tasks, 4 questions each. 95% bootstrap intervals over tasks."
        + "\n\n"
        + table(["Paired difference over the same tasks", "Tasks fully correct", "Questions correct"], [
            ["Pipeline minus single agent", diff(pipe, base, success), diff(pipe, base, parts)],
            ["Pipeline without judge minus single agent", diff(nojudge, base, success), diff(nojudge, base, parts)],
            ["What the judge adds (pipeline minus no judge)", diff(pipe, nojudge, success), diff(pipe, nojudge, parts)],
        ])
    )


def fault_table(data, key):
    rows = [[LABELS[s]] + [pct(data[(s, f)], key) for f in FAULTS] for s in SYSTEMS]
    return table(["System"] + [FAULT_LABELS[f] for f in FAULTS], rows)


def faults_parts(data):
    return fault_table(data, parts)


def faults_tasks(data):
    return fault_table(data, success)


def handling(data):
    rows = []
    for f in FAULTS[1:]:
        rows.append([
            FAULT_LABELS[f],
            diff(data[("single-handled", f)], data[("single", f)], parts),
            diff(data[("pipeline", f)], data[("pipeline-unhandled", f)], parts),
            diff(data[("pipeline", f)], data[("single-handled", f)], parts),
        ])
    return table(["Fault", "Handling, single agent", "Handling and judge, pipeline", "Pipeline minus single (both handled)"], rows)


def flagged(data):
    rows = []
    for s in SYSTEMS:
        rs = [r for f in FAULTS[1:] for r in data[(s, f)]]
        wrong = [r for r in rs if not r["success"]]
        silent = [r for r in wrong if r["status"] == "ok"]
        right = [r for r in rs if r["success"]]
        rows.append([LABELS[s], f"{len(wrong)}/{len(rs)}", f"{len(silent)}/{len(wrong)}" if wrong else "n/a",
                     f"{sum(r['status'] != 'ok' for r in right)}/{len(right)}"])
    return table(["System, all faulted runs", "Runs with a wrong or missing answer", "Of those, reported as `ok` (silent failure)",
                  "Fully correct runs reported as `degraded`"], rows)


def cost(data):
    rows = []
    for s in SYSTEMS:
        row = [LABELS[s]]
        for f in ("none", "mixed"):
            rs = data[(s, f)]
            calls = sum(len(r["calls"]) for r in rs) / len(rs)
            row += [f"{calls:.1f}", f"{sum(map(tokens, rs)) / len(rs):,.0f}", f"{sum(map(seconds, rs)) / len(rs):.1f}"]
        rows.append(row)
    return table(["System (means per task)", "Calls", "Tokens", "Model seconds", "Calls, mixed faults", "Tokens, mixed faults",
                  "Model seconds, mixed faults"], rows)


def bytemplate(data):
    templates = sorted({r["task"].rsplit("-", 1)[0] for r in data[("single", "none")]})
    rows = []
    for t in templates:
        row = [t]
        for s in ("single", "pipeline-nojudge", "pipeline"):
            rs = [r for r in data[(s, "none")] if r["task"].startswith(t)]
            row.append(f"{sum(r['parts'] for r in rs)}/{4 * len(rs)}")
        rows.append(row)
    return table(["Template (questions correct, no faults)", "Single", "Pipeline, no judge", "Pipeline"], rows)


def worker_answers(record):
    """Answers as the workers gave them, before any judging."""
    out = {}
    for c in record["calls"]:
        if c["role"] != "worker" or c["error"]:
            continue
        try:
            entries = parse_json(c["output"])["answers"]
            out.update({str(e["id"]): str(e["answer"]) for e in entries if str(e["id"]) in c["key"].split("+")})
        except (ValueError, KeyError, TypeError):
            continue
    return out


def judge_effect(data):
    truth = {t["id"]: t["answers"] for t in map(json.loads, (ROOT / "data" / "tasks.jsonl").read_text().splitlines())}
    rows = []
    for f in FAULTS:
        fixed = broke = kept_wrong = kept_right = 0
        for r in data[("pipeline", f)]:
            before = worker_answers(r)
            for q, gold in truth[r["task"]].items():
                was, now = q in before and same(before[q], gold), r["correct"][q]
                fixed += now and not was
                broke += was and not now
                kept_right += was and now
                kept_wrong += not was and not now
        rows.append([FAULT_LABELS[f], kept_right, fixed, broke, kept_wrong])
    return table(["Fault", "Right before and after", "Wrong or missing, then right", "Right, then wrong", "Wrong before and after"], rows)


BLOCKS = dict(headline=headline, faults_parts=faults_parts, faults_tasks=faults_tasks, handling=handling, flagged=flagged,
              cost=cost, bytemplate=bytemplate, judge=judge_effect)


def chart(data):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    series = [("single", "#e87ba4"), ("single-handled", "#eda100"), ("pipeline-unhandled", "#008300"), ("pipeline", "#2a78d6")]
    ink, muted = "#1a1a19", "#6b6a65"
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
                         "text.color": ink, "axes.edgecolor": "#d8d7d2", "xtick.color": muted, "ytick.color": ink})
    fig, ax = plt.subplots(figsize=(9, 5.6))
    for i, (s, colour) in enumerate(series):
        for j, f in enumerate(FAULTS):
            mean, low, high = bootstrap(per_task(data[(s, f)], parts))
            y = j + (i - 1.5) * 0.19
            ax.plot([low, high], [y, y], color=colour, lw=2, alpha=0.45, solid_capstyle="round")
            ax.plot(mean, y, "o", ms=8, color=colour, mec="white", mew=1.5, label=LABELS[s] if j == 0 else None)
            ax.text(1.035, y, f"{mean:.0%}", va="center", fontsize=8, color=muted)
    ax.set_yticks(range(len(FAULTS)), [FAULT_LABELS[f] for f in FAULTS])
    ax.invert_yaxis()
    ax.set_xlim(0, 1.09)
    ax.set_xticks([0, 0.25, 0.5, 0.75, 1], ["0%", "25%", "50%", "75%", "100%"])
    ax.grid(axis="x", color="#ecebe7")
    ax.set_axisbelow(True)
    for j in range(1, len(FAULTS)):
        ax.axhline(j - 0.5, color="#ecebe7", lw=1)
    ax.tick_params(length=0)
    ax.set_xlabel("Questions answered correctly, with 95% interval over tasks", color=muted)
    fig.suptitle("Test tasks under injected faults (30% of agent calls)", x=0.02, ha="left", fontsize=13)
    fig.legend(*ax.get_legend_handles_labels(), frameon=False, ncols=2, loc="upper left", bbox_to_anchor=(0.01, 0.94), fontsize=9)
    fig.tight_layout(rect=(0, 0, 1, 0.86))
    fig.savefig(ROOT / "docs" / "img" / "faults.png", dpi=170, facecolor="white", metadata={"Software": None})
    plt.close(fig)


def viewer(data):
    tasks = [t for t in map(json.loads, (ROOT / "data" / "tasks.jsonl").read_text().splitlines()) if t["split"] == "test"]
    runs = [{"system": s, "fault": f, **r} for (s, f), rs in data.items() for r in rs if r["seed"] == 0]
    blob = json.dumps({"tasks": {t["id"]: t for t in tasks}, "labels": LABELS, "faults": FAULT_LABELS, "runs": runs},
                      separators=(",", ":")).replace("</", "<\\/")
    page = (ROOT / "scripts" / "viewer_template.html").read_text().replace("__DATA__", blob)
    (ROOT / "docs" / "viewer.html").write_text(page)


def main(check=False):
    data = load()
    readme = ROOT / "README.md"
    text = new = readme.read_text()
    for name, fn in BLOCKS.items():
        new = re.sub(rf"(<!-- results:{name}:start -->\n).*?(<!-- results:{name}:end -->)",
                     lambda m: m.group(1) + fn(data) + "\n" + m.group(2), new, flags=re.S)
    if check:
        if new != text:
            print("README result tables are out of date. Run: uv run python scripts/build_report.py")
            sys.exit(1)
        print("README tables match results/")
        return
    readme.write_text(new)
    chart(data)
    viewer(data)
    print("report written")


if __name__ == "__main__":
    main("--check" in sys.argv)
