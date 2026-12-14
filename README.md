# multi-agent-pipeline-bench

[![ci](https://github.com/Bubblycornflakes/multi-agent-pipeline-bench/actions/workflows/ci.yml/badge.svg)](https://github.com/Bubblycornflakes/multi-agent-pipeline-bench/actions/workflows/ci.yml)
![Python 3.13](https://img.shields.io/badge/python-3.13-blue)
![Licence MIT](https://img.shields.io/badge/licence-MIT-green)
![Runs locally](https://img.shields.io/badge/models-local%20via%20Ollama-orange)

A LangGraph pipeline (planner, parallel workers, judge with one round of revision) compared with a single agent on the same multi-part tasks, with and without injected timeouts, malformed output and wrong answers. It reports success with confidence intervals, what failure handling buys, and what it costs in tokens and model time. Everything runs on local models through Ollama; no API key is needed.

```mermaid
flowchart LR
  T[Task and documents] --> P[Planner]
  P --> W1[Worker]
  P --> W2[Worker]
  P --> W3[Worker]
  W1 --> J{Judge}
  W2 --> J
  W3 --> J
  J -- "rejected or missing, once" --> R[Revise]
  J -- agreed --> F[Result: ok or degraded]
  R --> F
```

## Results

<!-- results:headline:start -->
| System, no injected faults | Tasks fully correct | Questions correct | Median tokens per task | Median model seconds per task |
| --- | --- | --- | --- | --- |
| Single agent | 15% (0% to 30%) | 59% (46% to 70%) | 948 | 15.7 |
| Pipeline + handling, no judge | 15% (0% to 30%) | 57% (45% to 70%) | 2,290 | 20.9 |
| Pipeline (handling and judge) | 10% (0% to 25%) | 61% (52% to 70%) | 4,206 | 46.1 |

20 test tasks, 4 questions each. 95% bootstrap intervals over tasks.

| Paired difference over the same tasks | Tasks fully correct | Questions correct |
| --- | --- | --- |
| Pipeline minus single agent | -5 points (-25 to +15) | +2 points (-12 to +16) |
| Pipeline without judge minus single agent | +0 points (-25 to +25) | -1 points (-19 to +14) |
| What the judge adds (pipeline minus no judge) | -5 points (-20 to +10) | +4 points (-6 to +12) |
<!-- results:headline:end -->

**What this run shows:**

- **On clean tasks the pipeline is not better than a single agent.** It got 2 of 20 tasks fully right against 3 of 20, and 49 of 80 questions against 47. Both differences are inside the noise, and it used 4.5 times the tokens and about 3 times the model time.
- **Failure handling matters far more than the architecture.** Under timeouts and cut-off replies, retries with a fallback model recover most of the loss for either system. With both handled, pipeline and single agent are not clearly different.
- **The judge is the only defence against wrong answers, and a weak one.** Against injected wrong answers it adds 11 points to the pipeline (interval 0 to 20), but the pipeline makes more calls, meets more faults and still does not beat the single agent.
- **The one clear gain is honesty.** Under faults the full pipeline reported 72 of its 210 wrong or incomplete results as `ok`; the handled single agent reported 195 of 201 that way. The price is some correct results marked `degraded` (4 of 30).

The task-level scores are low because a task needs all four answers right.

## Under injected faults

Faults hit 30% of agent calls, three fault seeds per task. "Handling" means two retries (the second on a smaller fallback model) and, in the pipeline, the judge.

![Questions answered correctly under each fault](docs/img/faults.png)

Questions answered correctly:

<!-- results:faults_parts:start -->
| System | No faults | Timeouts | Malformed output | Wrong answers | Mixed |
| --- | --- | --- | --- | --- | --- |
| Single agent | 59% (46% to 70%) | 45% (33% to 56%) | 45% (33% to 56%) | 57% (45% to 68%) | 45% (34% to 57%) |
| Single agent + retries and fallback | 59% (46% to 70%) | 58% (47% to 69%) | 58% (46% to 69%) | 57% (45% to 68%) | 60% (48% to 70%) |
| Pipeline (handling and judge) | 61% (52% to 70%) | 65% (56% to 74%) | 63% (54% to 71%) | 53% (44% to 62%) | 56% (48% to 64%) |
| Pipeline + handling, no judge | 57% (45% to 70%) | 56% (43% to 68%) | 54% (45% to 62%) | 42% (31% to 53%) | 47% (38% to 55%) |
| Pipeline, no handling | 57% (45% to 70%) | 22% (15% to 30%) | 22% (15% to 30%) | 42% (31% to 53%) | 30% (21% to 39%) |
<!-- results:faults_parts:end -->

Tasks with all four answers correct:

<!-- results:faults_tasks:start -->
| System | No faults | Timeouts | Malformed output | Wrong answers | Mixed |
| --- | --- | --- | --- | --- | --- |
| Single agent | 15% (0% to 30%) | 12% (0% to 25%) | 12% (0% to 25%) | 12% (0% to 25%) | 12% (0% to 25%) |
| Single agent + retries and fallback | 15% (0% to 30%) | 15% (2% to 30%) | 20% (7% to 35%) | 12% (0% to 25%) | 18% (5% to 33%) |
| Pipeline (handling and judge) | 10% (0% to 25%) | 17% (5% to 30%) | 15% (7% to 25%) | 8% (2% to 15%) | 10% (2% to 20%) |
| Pipeline + handling, no judge | 15% (0% to 30%) | 15% (3% to 28%) | 8% (2% to 15%) | 3% (0% to 8%) | 5% (0% to 13%) |
| Pipeline, no handling | 15% (0% to 30%) | 2% (0% to 5%) | 2% (0% to 5%) | 3% (0% to 8%) | 2% (0% to 5%) |
<!-- results:faults_tasks:end -->

What handling changes (questions correct, paired over tasks):

<!-- results:handling:start -->
| Fault | Handling, single agent | Handling and judge, pipeline | Pipeline minus single (both handled) |
| --- | --- | --- | --- |
| Timeouts | +14 points (+8 to +20) | +43 points (+36 to +51) | +7 points (-6 to +20) |
| Malformed output | +13 points (+7 to +20) | +41 points (+32 to +49) | +5 points (-8 to +17) |
| Wrong answers | +0 points (+0 to +0) | +11 points (+0 to +20) | -4 points (-19 to +10) |
| Mixed | +15 points (+8 to +22) | +27 points (+18 to +35) | -4 points (-17 to +9) |
<!-- results:handling:end -->

### Does a bad result say so?

<!-- results:flagged:start -->
| System, all faulted runs | Runs with a wrong or missing answer | Of those, reported as `ok` (silent failure) | Fully correct runs reported as `degraded` |
| --- | --- | --- | --- |
| Single agent | 212/240 | 167/212 | 0/28 |
| Single agent + retries and fallback | 201/240 | 195/201 | 0/39 |
| Pipeline (handling and judge) | 210/240 | 72/210 | 4/30 |
| Pipeline + handling, no judge | 221/240 | 202/221 | 0/19 |
| Pipeline, no handling | 235/240 | 109/235 | 0/5 |
<!-- results:flagged:end -->

### What the judge does to individual answers

Counted over every question of every run of the full pipeline.

<!-- results:judge:start -->
| Fault | Right before and after | Wrong or missing, then right | Right, then wrong | Wrong before and after |
| --- | --- | --- | --- | --- |
| No faults | 39 | 10 | 3 | 28 |
| Timeouts | 117 | 40 | 7 | 76 |
| Malformed output | 117 | 34 | 8 | 81 |
| Wrong answers | 85 | 42 | 7 | 106 |
| Mixed | 94 | 41 | 11 | 94 |
<!-- results:judge:end -->

## Cost

<!-- results:cost:start -->
| System (means per task) | Calls | Tokens | Model seconds | Calls, mixed faults | Tokens, mixed faults | Model seconds, mixed faults |
| --- | --- | --- | --- | --- | --- | --- |
| Single agent | 1.0 | 946 | 17.3 | 1.0 | 838 | 15.6 |
| Single agent + retries and fallback | 1.0 | 946 | 17.3 | 1.3 | 1,083 | 19.2 |
| Pipeline (handling and judge) | 6.0 | 4,256 | 58.4 | 8.2 | 5,166 | 65.8 |
| Pipeline + handling, no judge | 3.6 | 2,250 | 25.2 | 4.7 | 2,649 | 29.2 |
| Pipeline, no handling | 3.6 | 2,250 | 25.2 | 3.0 | 1,686 | 18.6 |
<!-- results:cost:end -->

## By task type

<!-- results:bytemplate:start -->
| Template (questions correct, no faults) | Single | Pipeline, no judge | Pipeline |
| --- | --- | --- | --- |
| expenses | 9/16 | 10/16 | 12/16 |
| fleet | 4/16 | 8/16 | 8/16 |
| greenhouse | 8/16 | 11/16 | 10/16 |
| orders | 12/16 | 12/16 | 13/16 |
| rooms | 14/16 | 5/16 | 6/16 |
<!-- results:bytemplate:end -->

## Trace viewer

Open `docs/viewer.html` in a browser to step through every test run: what each agent was asked to do, what it returned, which faults were injected and how they were handled.

![Trace viewer](docs/img/viewer.png)

## Run it

Requires [uv](https://docs.astral.sh/uv/) and, for the models, [Ollama](https://ollama.com).

```bash
uv sync
uv run pytest -q                                   # scripted fake model, no download needed
ollama pull qwen3:8b && ollama pull qwen3:4b
uv run python -m pipebench.runner --split test     # several hours on a laptop
uv run python scripts/build_report.py              # tables, chart and viewer
```

`--systems` and `--faults` run a subset. Model replies are cached in `.cache/`; delete it to call the models again.

## Layout

| Path | Contents |
| --- | --- |
| `src/pipebench/graph.py` | the LangGraph pipeline and the single-agent baseline |
| `src/pipebench/agents.py`, `models.py` | prompts, output checks, retries and fallback, model clients |
| `src/pipebench/faults.py` | seeded fault injection |
| `src/pipebench/data.py`, `data/tasks.jsonl` | task generator and the 30 tasks |
| `results/test/` | one JSON file per system and fault |

## How it was tuned

Prompts were changed only on the 10 dev tasks:

1. With answer-only replies, the single agent got 12 of 40 dev questions right and the pipeline 19 of 40. The judge, which wrote out its working, was far more accurate than the workers.
2. A free-form `working` field did not help: the model often stopped after the first question (single agent 10 of 40).
3. One entry per question, each with its own working before the answer, and the required ids listed in the prompt, gave 24 of 40 (single agent), 29 of 40 (pipeline without judge) and 31 of 40 (pipeline).

The third version was committed before the test tasks were run.

## More

- [Design](docs/DESIGN.md)
- [Failure analysis](docs/FAILURES.md)
- [Limitations](docs/LIMITATIONS.md)

## Licence

MIT, see [LICENSE](LICENSE).
