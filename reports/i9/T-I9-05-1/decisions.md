2026-12-14T12:23:48Z T-I9-05-1: gateway: new use case ReplayProxy (pause, resume) beside GetMarketSource, not a rename of it: smallest change, no refactoring outside the task
2026-12-14T12:23:48Z T-I9-05-1: web: paused is treated by DataFreshness like finished (age frozen, never delayed); the change paused to running restarts the age, so freshness counts from the resume
2026-12-14T12:23:48Z T-I9-05-1: web: the source generation is bumped when the answer of the own request is applied (covers polls sent before and during the request); a failed request does not bump it
2026-12-14T12:23:49Z T-I9-05-1: web: the button is rendered only for a replay that is not finished, and is disabled while its own request is pending so that two answers cannot cross
2026-12-14T12:23:49Z T-I9-05-1: web: the rule for when a silent replay is verified stays as for finished; a pause made elsewhere right after a poll can show delayed until the next poll (10 s), noted in the report
2026-12-14T12:26:41Z T-I9-05-1: SourceState.test: the rejected value state 'paused' is valid in contract set 1.6.0; the case now uses the unknown value 'stopped', the check is kept
