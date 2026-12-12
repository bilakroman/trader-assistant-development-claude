# T-I8-03 Messages to the owner (BL-1)

Complexity: standard
Depends on: T-I8-02, T-I8-01

## Goal
The lead can tell the owner in Telegram that the owner is needed.

## Requirements
`design-i8.md`, "Messages to the owner"; `AGENTS.md`, "Telling the owner".

## Constraints that matter
The token never leaves its file (item 4). The owner's step: creating the bot and placing the two files.

## Results
The tool, its target, its description and entry in the common list.

## Verification
AC-I8-07, AC-I8-08, AC-I8-11, NC-I8-03; `make lint-tools`, `make test-tools`.
