2026-12-12 15:2x | Detached worktree T-I8-02-1-V at 4004cc0; heavy commands run one at a time (static, dev-up, test stack) | brief
2026-12-12 15:3x | make test does not include tools/secrets; its pytest run separately in a python image (8 passed) | cover the changed unit
2026-12-12 15:36 | wait-for probe on a summary file ended "stuck" after 300 s: needed to wait for the last line of a multi-step script; the probe prints nothing, so no progress is seen during a long quiet step. Switched to wait-for pid with --log | tool result not as expected
2026-12-12 15:39 | NC-I8-02 checked with the mount flags taken from make -n (CURDIR=main copy) and a find that counts files only, no content read; no dummy secrets created | real secrets stay unread
