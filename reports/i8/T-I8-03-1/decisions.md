2026-12-12 15:46:49 | exit codes 0 sent, 1 send failed, 2 refused input, 3 credentials missing or malformed | each cause has its own code; no retry
2026-12-12 15:46:49 | test override is env OWNER_MESSAGE_SECRETS_DIR; no override of the API address | an address override would let the token be sent elsewhere; unit tests inject the address through the constructor
2026-12-12 15:50:55 | Request built inside the try | Request() raises ValueError with the full address, token included (found by a test)
2026-12-12 15:50:55 | scrub only text from outside, not the built cause | a short chat id changed the digits of the HTTP status
2026-12-12 15:50:55 | unexport LABEL TEXT at the top of the Makefile | make stopped on an unbalanced reference in TEXT
2026-12-12 15:50:55 | own element tool-owner-message in elements.toml | same pattern as run-times: checks and dev-tools image, no set
2026-12-12 15:53:58 | non-UTF-8 text is refused with exit 2, not 1 | it is bad input and nothing is sent
