# Limitations

- **Small and synthetic.** Thirty generated tasks from five templates over very short documents. Real documents are longer, messier and ambiguous.
- **Twenty test tasks.** Intervals are wide. Differences whose interval includes zero should not be read as real.
- **Dev and test share templates.** Prompts tuned on dev tasks saw the same kinds of question that appear in test.
- **One main model.** `qwen3:8b` (fallback `qwen3:4b`), thinking off, temperature 0. Larger or hosted models may rank the systems differently.
- **The judge is the same model as the workers.** It can share their mistakes. A different or stronger judge was not tried.
- **Injected faults are simple.** Truncated replies and off-by-a-few answers are not the only ways agents fail. A 30% fault rate is far above what a healthy system sees; it was chosen to make effects visible.
- **Injected timeouts are free.** They raise at once, so the reported time does not include the wait a real timeout would cost. A real deployment would add the timeout length for every one.
- **Fault decisions are per call.** Systems that make more calls are exposed to more faults.
- **Time is model compute, not wall-clock.** Parallel workers only save wall-clock time if the server can run requests together. This code sends one request at a time.
- **The handling is basic.** No circuit breaker, backoff, voting or task-level timeout.
