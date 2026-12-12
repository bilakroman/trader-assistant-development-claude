# ci-wait

`make ci-wait [PR=<n>]` waits for the CI of a pull request (default: the pull request of the current branch).
Use it after every push of a branch that has a pull request, instead of polling `gh`.

It waits until a run of the head commit exists (the local `HEAD` when the pull request's branch is checked out,
else the head GitHub reports), then watches that run. It changes nothing and writes no file.

## Result

Lines on stdout: the start line, `ci-wait: run <conclusion>: <url>`, for a failed run one line per failed job with
its failed steps, and `ci-wait: pull request <n> passed|failed`.

| Exit of the script | Meaning |
| --- | --- |
| 0 | all checks passed |
| 1 | a check failed, or no run of the commit appeared within `CI_WAIT_START_TIMEOUT` (600 s) |
| 2 | bad value of `CI_WAIT_INTERVAL` or `CI_WAIT_START_TIMEOUT` |
| 124 | `CI_WAIT_TIMEOUT` (3600 s) passed |
| other | the error of `gh` (no retry) |

`make` reports a non-zero code as `Error <n>` and exits 2.

## Background

Yes, this is its intended use: run it in the background as it is (no outer `timeout`, no pipe). It needs `gh`
logged in on the host.
