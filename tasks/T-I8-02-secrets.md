# T-I8-02 The directory of secrets (BL-5)

Complexity: hard (every stack depends on it)
Depends on: T-I8-00; no other task runs a stack meanwhile

## Goal
Every secret used in the work lives under `secrets/`, split by environment, and nothing leaks from there.

## Requirements
`design-i8.md`, "Secrets".

## Constraints that matter
The constraints of item 6 there. Copy, do not move or delete; never print a content. The real secrets are in the
main working copy of the owner: the copying is done there.

## Results
The new layout, the changed commands and guards, the copied files, the final structure in the report.

## Verification
AC-I8-04, AC-I8-05, AC-I8-06, NC-I8-01, NC-I8-02; the checks of every unit (`deploy/` changed); `make compose-check`.
