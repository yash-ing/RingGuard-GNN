# Contributing

Use a branch per change. Keep the data contract and point-in-time invariants intact. Run `uv run pytest -q` and `npm run build` before proposing a change. Add regression tests and update model cards for changes affecting metrics. Never introduce real financial identifiers, secrets, untrusted artifacts or claims unsupported by measured evidence. Commit source/config/docs; keep generated workspaces and dependencies out of Git.
