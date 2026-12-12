# secrets

The container that creates and checks the secret files of a stack (`python -m ta_secrets`).

| Command | When | What it does |
| --- | --- | --- |
| `make secrets [SECRETS_DIR=<dir>]` | before the first start of a stack | creates every missing file with a random value; never overwrites |
| `make set-password [SECRETS_DIR=<dir>]` | to set or change the application account | asks for user name, password and the password again; writes `app_account` (Argon2id hash), replacing an old one |
| `make check-secrets [SECRETS_DIR=<dir>]` | run by `make up` | checks that every file exists |

The default directory is `secrets/deploy/prod/` of the main working copy (the working stack; the same from every working copy). `make dev-set-password` is the same for the dev
secrets.

Without a terminal the three values are read from stdin, one per line:

```sh
p=$(cat <password file>); printf '%s\n%s\n%s\n' <user name> "$p" "$p" | make set-password
```

## Result

- `secrets`: `created <n> secret file(s)` and the file names (never values). Files in the directory. Exit 0.
- `set-password`: `account '<name>' written`, exit 0; `error: ...` (for example `the two passwords differ`), exit 1.
- `check-secrets`: silent and exit 0 when complete; else `missing secret file <directory>/<name>` lines, with
  the absolute path of `SECRETS_DIR`, and exit 1.

`make` reports a non-zero code as `Error <n>` and exits 2.

## Background

`secrets` and `check-secrets`: not needed (short). `set-password`: only with its input piped as above.
