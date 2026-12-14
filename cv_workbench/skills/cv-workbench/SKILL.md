---
name: cv-workbench
description: Run or inspect CV tasks through the local CV MCP tools, analyze completed measurements, or plan authorized follow-up batches.
---

Use the `cv` MCP tools for execution and task data. Start with `cv_application_status` when connecting to a workspace; preserve the returned machine identity and synthetic/real evidence.

Treat an operator's original JSON as trusted execution input. `cv_plan_import` preserves it and reports `started=false`. To perform an authorized experiment, use `cv_experiment_start` explicitly. Keep its idempotency key unchanged when recovering an uncertain submission. Query the original task before considering another submission. Device and transport failures are distinct from scientific suggestions.

Read `source_accepted`, `execution_started`, `state`, `stale`, and the reason before describing progress. The current simulator produces fixture data and never confirms instrument motion. A capability declared in the old 200-operation catalog is not evidence that the current adapter implements it.

For completed tasks, `cv_analysis_run` downloads the selected sample and corresponding reference artifacts, verifies their hashes, and invokes existing v9 code locally. Keep execution status and analysis quality separate. Explain warnings and inspect the referenced report when needed. An analysis warning does not forbid an operator's explicitly requested repeat or unrelated diagnostic.

For autonomous optimization, request a goal scope through `cv_campaign_authorize.autonomy` covering objective, stopping conditions, available materials/sample positions/liquid ports, numerical ranges and a total-round or time budget. The operator confirms the whole scope once. Within it, use the latest completed analysis and `cv_plan_propose`. Include `declared_changes` with each path and value, and inspect `verified_changes` before starting. Keep the original plan and tasks immutable. Use exact `allowed_changes` for deliberately fixed steps. Keep narrow grants narrow until the operator approves a new scope.

If `data_review_required` is true, report the positions and earlier task IDs from `duplicate_samples`. Hold autonomous follow-ups and seek review or register analysis_unusable on the latest task. File equality alone cannot establish that an experiment was physically repeated.

For `awaiting_operator`, inspect `recovery.agent_retry_safe`. A true value plus goal-scope recovery permission allows `resume` of the same task without another approval. This retries the original check or failed analyzer channel, preserving completed work. End the turn when a resume acknowledgement is pending and let background supervision deliver the next event. Ordinary human pauses, visual safety releases, unknown hardware states and stop latches remain operator decisions. A stopped campaign cannot be resumed by the model.

The operator can say `暂停自主实验` to pause future progression or `继续自主实验` to allow it again. Takeover and stop still take precedence. Read-only status, analysis and supervision remain available while the operator controls devices. A pause persists across restarting the model. When the objective changes, pause future work, revise the goal scope with the operator, and preserve existing task records.

Continue normal conversation while tasks run. Changing future plans does not modify or pause a running experiment. For immediate stop, prioritize `cv_experiment_control` with `action=stop`; report the returned confirmation scope. Interrupting a model answer is separate from stopping an instrument. Missing or unknown physical state requires checking the original task, not restarting it.

On reconnect, read `execution_context` for retained goals, original tasks, analysis records and remaining budgets. This is historical state, not a new authorization. Close a goal durably with `cv_campaign_pause(paused=true, outcome=..., task_id=..., reason=...)` when its objective or stopping condition is reached. Use `objective_reached`, `budget_exhausted`, `not_achievable` or `analysis_unusable` as supported by the evidence. Finished goals need a revised operator grant before further execution.

If `artifact_retry_only=true`, measurement is already complete: repair or transfer the missing files without resuming or repeating hardware. Analysis failures persist separately from execution; retry only analysis when the error is retryable. `result_index_ref` is the result entry, linking original curves, peak CSV and the full report. Report explicit mA/mV units and synthetic evidence. A lost model reply is reconciled against the same conversation before any bounded continuation; an ambiguous turn is not permission to replay a measurement.
