# Iteration 9: incident log (lead only)
| Time | Incident | Cause | Consequences | Action |
| --- | --- | --- | --- | --- |
| 2026-12-14T13:14:26Z | Dev acceptance run of strategy-execution broken by a parallel image rebuild | shared tag trader-assistant/acceptance:local | one run repeated, about 20 min | no acceptance target in other worktrees during a run (finding 9) |
| 2026-12-14T19:29:30Z | The owner was not notified that work waits for a new lead session after integration | the lead did not check D-102 at the handover | the owner learned it from the chat only; time lost: not known | send [Прерывание] at such handovers |
2026-12-16T12:05:59Z lead: | Trackers detached from the lead session (owner: trackers not started) | load-wait-critical and usage-wait-stop left running with parent PID 1, not as background tasks of the session | a PAUSE or critical signal would not have woken the lead; no threshold reached (usage 8%) | restarted both as background tasks of the session; check after every new session |
2026-12-16T12:08:05Z lead: | Note (owner): during this lead session the VM was rebooted several times, planned; the work went on in the same session, not in new ones | planned reboots by the owner | background tasks and /tmp do not survive a reboot; monitors must be started again as tasks of the session after each one (see the previous row) | noted for the iteration report |
