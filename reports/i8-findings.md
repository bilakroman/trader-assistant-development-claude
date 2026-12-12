# Iteration 8: findings
| # | Case | Where found | What happened | Decision / action | For the documentation repository | Consequences |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | TD-15 is probably already met in code | T-I8-00 | `correlation.go` logs `request served` at info since 57447a8; the AC-I7-01 test looks for a field `path`, the line has `path_template`, so it never saw a request line (i7 finding 12) | brief T-I8-05-1 verifies on a real log, adds AC-I8-12, fixes the test field | a finding about logs is checked on the raw log before it becomes debt | none so far |
