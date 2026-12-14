# Failure analysis

From the test runs. Every example can be replayed in `docs/viewer.html` (fault seed 0).

## The judge shares the workers' mistakes

On clean test tasks the pipeline got 18 of 20 tasks at least partly wrong, and 10 of those were reported as `ok`.

- **greenhouse-3, q2** (how many bays had a reading out of range; truth 5). The worker read the calibration note for bay B2 and then checked only bay B2: "For other bays, the readings are not corrected. Thus, no bays had at least one corrected reading outside the range". The judge made the same reading and agreed with the answer 0.
- **expenses-4, q4** (how many claims are cut to the limit; truth 3). Worker and judge both listed the software claims C3 and C6 and both missed C9, 240 credits against a limit of 160.

A judge that is the same model with the same documents is a second sample, not an independent check.

## Revision can overrule a correct doubt

**fleet-2, q2** (usable capacity; truth 2450). The worker included a vehicle that was off the road and answered 2900. The judge rejected it with 1950, which was also wrong. The revision then read the workshop log as saying the vehicle had been repaired, which it does not say, and returned 2900 again. A revision that matches the first answer counts as settled, so the run was reported `ok`.

## Splitting the job removes shared context

Room bookings were the one template where the pipeline was clearly worse: 6 of 16 questions correct against 14 of 16 for the single agent. In **rooms-2**, the planner gave "which group pays the highest fee" to a worker on its own. The worker answered `18`, a fee, instead of a group name. When the judge sent the total-fee question back, the revision saw it alone and multiplied people by hours by hourly fee, giving 6669 instead of 225.

The single agent answers in order, so the fee it works out for the first question is in front of it for the later ones. That this is why it does better here is an inference from the traces, not something tested separately. It also made the people-times-fee mistake in some of its own working.

## What failures look like without handling

With timeouts or cut-off replies at 30% of calls, the pipeline without handling answered 22% of questions. The planner is a single point of failure there: if its one call fails, nothing else runs. With handling, a failed plan becomes one subtask per question.

## Failures that handling cannot see

A well formed wrong answer raises no error, so retries and fallback do nothing: the single agent with handling scores the same as without it (57%). Only the judge can catch it. Over all runs with injected wrong answers it turned 42 wrong or missing answers right and 7 right answers wrong.

## Judge output format

Across all runs the judge's reply was often rejected because a check had no `id` field. The retry, which quotes the error, then recovers. This costs extra calls and time for the pipeline that the single agent does not pay.
