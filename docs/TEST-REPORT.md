# Test report — packaging environment

## Executed

- Python 3.13.5, Node 22.16.0, TypeScript 5.8.3 installed. Python library versions: NumPy 2.3.5, pandas 2.2.3, scikit-learn 1.8.0, LightGBM 4.6.0, PyTorch 2.10.0 CPU, NetworkX 3.6.1, FastAPI 0.128.2, Pydantic 2.13.5.
- `PYTHONPATH=src python -m ringguard.cli prepare --epochs 8`: nine candidates trained and measured; reference results in reports/reference-metrics.json.
- `PYTHONPATH=src python -m pytest -q`: seven passed, two sklearn/LightGBM feature-name warnings (not failures). Includes a smaller independent training run and API integration.
- TestClient on reference model: health, ready, model info, overview, transactions, accounts, rings, reviews, detail, prediction and review endpoints responded successfully.
- TypeScript 5.8.3 `transpileModule` syntax diagnostics: none. Full type checking requires installed React declarations and was not available.
- Chromium compatibility smoke test: rendered dashboard and transaction detail, saved and retrieved review, displayed model results, scored a new event, rendered ring graph and zoom, rendered account views, mobile overview at 390px had no horizontal overflow; no page errors after fix. Screenshots in reports/screenshots. Due to blocked localhost navigation and unavailable npm registry, the temporary harness transpiled TSX with React 16 bundled in the environment, replaced fragments/createRoot for that older runtime, and used a bridge to the real FastAPI TestClient. Navigation was simulated via a hash-change event. It is not the shipped React 19/Vite build. No old React runtime or temporary frontend build is shipped.

## Fixes

- Fixed route state reset so stale data is not rendered under the newly selected route. Prior smoke test reproduced a crash when transitioning from overview to details. Re-ran compatibility smoke successfully.
- Updated graph coloring to use actual model alert threshold and neutral ring badges; no fixed assumed model threshold.

## Blocked / not executed

- npm registry DNS blocked: `npm view react version` failed with EAI_AGAIN. Cannot verify npm install, lockfile, full TypeScript typecheck, lint, React 19 production build, real HTTP browser E2E. Local Chromium HTTP navigation was blocked by administrator policy; TestClient compatibility harness used instead.
- No Python 3.12 or optional PyG/PyArrow/Polars/DuckDB/MLflow/Ruff/Pyright installed in sandbox; fresh uv install, lockfile, strict lint/typing, MLflow and Parquet tracking not verified. Windows, Docker, PostgreSQL, CI remote run not verified.
- No production security review/penetration test, dependency audit, production compliance certification, advanced blueprint completion.

## Verification on target machine

Follow SETUP.md; run `uv run pytest -q`, `npm run build` and manual flows in TESTING.md. Then try optional analytics and Docker separately. Record actual results in this report and regenerate metrics locally. Do not treat CI configuration as passing until a real run completes.
