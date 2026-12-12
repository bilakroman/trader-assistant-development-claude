2026-12-12 15:46:49 | exit codes 0 sent, 1 send failed, 2 refused input, 3 credentials missing or malformed | each cause has its own code; no retry
2026-12-12 15:46:49 | test override is env OWNER_MESSAGE_SECRETS_DIR; no override of the API address | an address override would let the token be sent elsewhere; unit tests inject the address through the constructor
