# owner-message

One message to the owner by the Bot API of Telegram (`sendMessage`). When to send is a rule of `AGENTS.md`,
"Telling the owner"; the tool does not decide it.

```
make owner-message LABEL=Пауза TEXT="Достигнут порог 90 %, продолжу в 14:05."
```

Sends `[<LABEL>] <TEXT>` once. `LABEL` is `Решение`, `Прерывание` or `Пауза`; `TEXT` is valid UTF-8, not empty, and
the whole message is at most 4096 characters. The text is sent as written, quotes and `$` included.

## Secrets

Two files in `secrets/work/` of the main working copy (git-ignored), put in place by the owner:
`telegram_bot_token` and `telegram_chat_id`. Surrounding white space is ignored. The tool reads them itself: the
token is not an argument, not in the environment and not in any output. It runs on the host with the standard
library of `python3`, without a container.

`OWNER_MESSAGE_SECRETS_DIR=<dir>` replaces the directory, for tests of the tool only. The address of the API
cannot be changed from outside.

## Result

One line: `owner-message: sent [<LABEL>]` on stdout, or `owner-message: <kind>: <cause>` on stderr. No file.

| Exit | Meaning |
| --- | --- |
| 0 | sent |
| 1 | `not sent`: network failure, HTTP error or a refusal of the Bot API |
| 2 | `refused`: unknown label; empty, too long or not UTF-8 text |
| 3 | `no credentials`: a file is missing, empty or cannot be a token or a chat id |

`make` reports a non-zero code as `Error <n>` with its own exit 2. There is no retry: on a failure write an entry
in the incident log and a message in the session.

## Background

Not needed: one request with a time limit of 30 s.

## Tests

`make lint-tools`, `make test-tools`. The tests use a local fake of the API and a closed local port; nothing
leaves the host.
