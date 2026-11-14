# check-boundaries

Enforces the import rules of `docs/design.md` ("Service structure") on Go, Python and
TypeScript sources of every service under `services/`:

- a file under a `domain/` directory may import only the language's standard library and its own
  `domain/` package;
- a file under `application/` must not import `adapters/` or `entrypoints/`.

```
python -m boundaries services          # every service
python -m boundaries services/gateway  # one service
```

Run it with `make boundaries` (also part of `make lint`). Exit code 1 means violations, printed
as `path:line: message`.

Notes and limits:

- A directory is a service when it has `go.mod`, `pyproject.toml`, `package.json` or `README.md`.
- Test files inside `domain/` are checked like any other file.
- TypeScript: relative imports and the aliases `@/` and `~/` (both mean `src/`) are resolved;
  other path aliases are treated as external dependencies.
- Python: imports of names that are not installed standard library and not found in the service's
  source roots are external.

Tests (`make test-tools`) contain one passing and one failing fixture service per language in
`tests/fixtures/`.
