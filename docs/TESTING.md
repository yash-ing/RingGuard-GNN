# Testing

```powershell
uv sync --python 3.12 --extra dev
uv run pytest -q
uv run python -m compileall -q src app
cd frontend
npm install
npm run typecheck
npm run build
```

Tests cover deterministic seed/generator, chronological split, no future/equal timestamp/label leakage, graph edge cutoff, four neural encoders' forward/backward pass, actual baseline and GNN fitting, API health/readiness, pagination, lookup, prediction schema/ranges, validation failure, origin rejection, review persistence, metrics. Integration tests create a temporary small dataset and train models; no production workspace modified.

Manual E2E after launch: overview → transaction ledger → select first ID → verify graph and reasons → save note/status → review queue → account profile → ring details → model lab → score transaction. Try invalid negative amount and too-early timestamp (should fail); try unknown ID (404). Resize to phone width and verify sidebar, forms and tables. CI runs Python compile + pytest and frontend build. Full ruff/pyright strict gates remain unverified; run `uv run ruff check .` and `uv run pyright` as development checks. Browser compatibility smoke test documented in TEST-REPORT is not a substitute for real React 19/Vite browser build.
