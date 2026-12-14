# Design

## Pipeline

| Node | Job | If it fails (handling on) | If it fails (handling off) |
| --- | --- | --- | --- |
| planner | Group the four questions into 2 to 4 subtasks | One subtask per question | The whole task fails |
| worker (parallel) | Answer one subtask from the documents | Its questions are left open and sent to revision | Its questions stay unanswered |
| judge | Re-solve each answered question and compare | Answers are kept but marked unchecked | Not run |
| revise (parallel) | One more attempt for each rejected or missing question | The earlier answer is kept | Not run |
| finalise | Merge, then set `ok` or `degraded` with reasons | | |

The graph is built with LangGraph. Workers and revisions are dispatched with `Send`. There is exactly one round of revision, so a run always ends.

The judge's own computed value decides, not its `ok` flag: a "false" verdict next to a matching value is not treated as a disagreement. A revised answer that matches neither the first answer nor the judge's value is marked `disputed`.

## Failure handling

With handling on, every agent call gets up to three attempts: the main model, the main model again with the error message, then the smaller fallback model. With handling off it gets one. A result is `degraded` when a question has no answer, when answers could not be checked, or when a revision is disputed. A failure that a retry repaired does not degrade the result.

## Fault injection

Faults are applied at the call boundary, to 30% of calls:

| Fault | What is injected |
| --- | --- |
| timeout | The call raises a timeout before reaching the model |
| malformed | The reply is cut in half |
| wrong | One answer in a well formed reply is changed to another value (only for roles that answer: single, worker, revise) |
| mixed | One of the three, chosen per call |

Each decision is a hash of (fault seed, task, role, subtask, attempt), so two systems making the same call get the same fault. Three fault seeds are run and averaged per task.

The rate is per call. The pipeline makes more calls than a single agent, so it meets more faults in a run. That is part of the comparison, not corrected for.

## Tasks

`src/pipebench/data.py` writes both the documents and the ground truth, so answers are correct by construction. Five templates (orders, vehicle fleet, room bookings, expense claims, greenhouse sensors), six seeded instances each, four questions per task. Each template has a rule that changes the obvious reading: a price notice, a returned vehicle, a moved booking, a payment limit, a sensor correction. Instances 0 and 1 are dev (10 tasks), 2 to 5 are test (20 tasks). Dev and test share templates, so test measures new values, not new kinds of task.

The agents receive only the documents and questions, never the answers.

## Scoring

Answers are compared after trimming units, commas and case. A task is correct only if all four answers are. Intervals are 95% bootstrap intervals over tasks; differences are paired on the same tasks.

Tokens are prompt plus reply tokens. Model seconds are the prompt and generation time reported by Ollama, summed over calls, so time spent queueing between parallel workers is not counted and wall-clock time will differ.

Clean model replies are cached on disk by the exact request, so conditions that make the same call see the same reply. The cached token and time figures are those of the original call.
