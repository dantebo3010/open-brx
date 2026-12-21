## What this changes

<!-- One or two sentences: what changes, and why. Link the issue if there is one. -->

## How I tested it

<!-- `pnpm run test:all` result (add `-- --ui` for a change to app/src, webapp/mc/src or a browser test).
     Hardware work: which taggers, firmware version and what you saw. -->

## Checklist

- [ ] The stock BRX firmware is not modified, and no new command bypasses the known-safe list in `mcp/brx_mcp/protocol.py`.
- [ ] A new fact in `docs/manual/` is confirmed, and its evidence is in `docs/experiment-log/` (see `docs/manual/README.md`).
- [ ] The change holds no real player names, LAN addresses, tokens or unscrubbed field evidence.
