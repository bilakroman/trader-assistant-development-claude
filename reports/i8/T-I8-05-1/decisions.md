2026-12-12T14:47Z plan written; TD-12 hypothesis: test lacks M3 (reproduce before fix). AC-I8-12 set test added to test_f_start_line.py (reuses ContainerLog), not a new module.
2026-12-12T14:55Z reproduced: three integration tests fail, all on M3 lines only; cause is in the tests (M3 missing), contracts and code agree; tests fixed and strengthened.
2026-12-12T15:10Z TD-15: info request line seen in the real log; no service code change; the set test field `path` corrected to `path_template`.
2026-12-12T15:12Z wait-sweep once listed a `sleep 15` (13 s old) right after the acceptance run; second sweep clean; nothing killed.
