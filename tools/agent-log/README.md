# agent-log

Appends one entry to a log file: the decision logs and the incident log (D-095, `docs/design-i9.md`, "Log tool").
**The tool sets the time**; no variable or argument can pass one. Write an entry at the moment of the decision, not
at the end from memory.

```
make agent-log LOG=reports/i9/T-I9-01-1/decisions.md AUTHOR=T-I9-01-1 TEXT="flock chosen: several writers."
```

appends the line

```
2026-12-14T12:30:05Z T-I9-01-1: flock chosen: several writers.
```

- The time is UTC, to the second.
- `LOG` - the file. A relative name is taken from the **main** working copy, so the same command works from any
  worktree; an absolute name is used as it is. Missing parent directories are created.
- `AUTHOR`, `TEXT` - one line each, not blank. `LOG`, `AUTHOR` and `TEXT` are not expanded by `make`: `$` and
  quotes are written as given. The shell of the caller still expands a double-quoted value before `make` sees it:
  put a text with `$` or backquotes in single quotes.
- Entries of several processes at once are neither lost nor mixed: each is appended under an exclusive lock of the
  file. A last line without its end (a hand edit) is ended before the new entry.

It runs on the host with the standard library of `python3`, without a container.

## Result

One line: `agent-log: written to <file>` on stdout, or `agent-log: <kind>: <cause>` on stderr.

| Exit | Meaning |
| --- | --- |
| 0 | written |
| 1 | `not written`: the file or a directory cannot be opened or written |
| 2 | `refused`, the file is unchanged: no `LOG`; blank `AUTHOR` or `TEXT`; a line break; not UTF-8 |

`make` reports a non-zero code as `Error <n>` with its own exit 2.

## Background

Not needed: it returns at once.

## Tests

`make lint-tools`, `make test-tools`. The tool image has no `git` and no `make`: the wrapper, the target and the
resolution from a worktree are checked by hand (AC-I9-02).
