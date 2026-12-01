# RingGuard-GNN

**Temporal graph intelligence for synthetic transaction-risk research.** An end-to-end portfolio application with a React investigation console, FastAPI, tabular and graph-learning experiments, and persistent analyst reviews. Model output is an uncertain risk signal, not proof of fraud or an AML compliance decision.

![Investigator overview](reports/screenshots/overview.png)

## Quick start — Windows + VS Code

1. Install [Git](https://git-scm.com/downloads), [VS Code](https://code.visualstudio.com/), [uv](https://docs.astral.sh/uv/), and [Node.js LTS](https://nodejs.org/). Python 3.12 is installed by uv if needed. Docker is optional. Internet is required for the first dependency installation.
2. Extract the ZIP and open the `ringguard-gnn` folder in VS Code.
3. Open the integrated PowerShell terminal and run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\start.ps1
```

4. Open **http://127.0.0.1:8000**. Swagger UI: **http://127.0.0.1:8000/docs**. Ctrl+C stops the server. The script installs dependencies, generates data, trains all nine candidates, builds React and serves the UI/API together. The script skips retraining if an existing workspace report is present; use `-Retrain` to regenerate. Use `-Analytics -Retrain` for optional Parquet and MLflow tracking. Do not expose the server publicly.

Linux/macOS: `bash start.sh`. Docker: `docker compose up --build`, then open the same URL. Docker and first-install workflows were not executable in the packaging environment; see the test report.

## Manual development

```powershell
uv sync --python 3.12 --extra dev
uv run ringguard prepare --config configs/demo.json
uv run pytest -q
uv run uvicorn app.api:app --host 127.0.0.1 --port 8000
```

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Vite serves http://127.0.0.1:5173 and proxies API paths to port 8000. For a single service, run `npm run build` in `frontend`, then restart FastAPI. `uv run ringguard report` prints measured metrics. The first training generates all model weights and scores locally; weights are intentionally not shipped as pickles to avoid portability/security problems. The included `reports/reference-metrics.json` is a real reference run (not a fabricated benchmark).

## What works

- Seeded synthetic normal and eight ring-pattern categories; 1,200 synthetic accounts in the reference run.
- 29 chronological transaction/behavior/graph features, strict equal-time batch isolation and weekly graph cutoffs.
- Rules, logistic regression, random forest, LightGBM, LightGBM+graph statistics; two-layer GraphSAGE-style mean aggregation, multi-head GAT, relation-specific heterogeneous message passing, time-decayed snapshot model (native PyTorch).
- Train/validation/test temporal split, reserved unseen accounts, calibration, validation threshold selection, AP/ROC-AUC/precision/recall/F1/top-K/Brier, weekly and per-pattern metrics.
- Risk-ranked alert communities, directed graph and motifs, ring-level evaluation, historical evidence explanations.
- Responsive React/TypeScript investigator interface: overview, transactions, account profiles, ring explorer, model lab, review queue, online inference.
- SQLite review notes; optional PostgreSQL URL with analytics extra. FastAPI validation and OpenAPI. Prometheus request counts and latency. Docker/CI configuration.

## Technology and architecture

Python 3.12 target (3.13 tested), uv, NumPy, pandas, scikit-learn, LightGBM, PyTorch, NetworkX, FastAPI/Pydantic, SQLAlchemy/SQLite, React, TypeScript, Vite, CSS/SVG, optional MLflow/PyArrow/PyG. See [architecture](docs/ARCHITECTURE.md) and [assumptions](docs/ASSUMPTIONS.md). The native graph implementation is real message passing; it does not rely on PyG runtime. Optional PyG export is provided. The full advanced blueprint was **not fully verified or implemented**: see the explicit gap matrix.

```text
Synthetic events → validation → strictly historical features
                       │                        │
                       ├─ train/val/test ──────→ baselines
                       └─ weekly snapshots ───→ graph models
                                       ↓
                        validation calibration / selection
                                       ↓
                           held-out evaluation + ring analytics
                                       ↓
                    FastAPI ← review DB → React investigation UI
```

## Reference experiment

Seed 42, 18 weeks, 12,738 total events: 7,171 train / 2,810 validation / 2,757 test. Temporal model chosen using validation AP 0.8092; test AP 0.7557. LightGBM with graph statistics scored test AP 0.7584, so the experiment does **not** establish GNN superiority. Detailed metrics and plots: `reports/`. Scores and performance depend on environment and seed. The dataset is synthetic and cannot establish real-world effectiveness.

## Documentation

[Setup](docs/SETUP.md) · [API](docs/API.md) · [Database](docs/DATABASE.md) · [Data contract](docs/DATA-CONTRACT.md) · [Evaluation](docs/EVALUATION.md) · [Model card](docs/MODEL-CARD.md) · [Security](docs/SECURITY.md) · [Testing](docs/TESTING.md) · [Test report](docs/TEST-REPORT.md) · [Deployment](docs/DEPLOYMENT.md) · [Assumptions and gaps](docs/ASSUMPTIONS.md) · [Portfolio](docs/PORTFOLIO.md)

## Layout

```text
ringguard-gnn/
  app/                  FastAPI service
  src/ringguard/        generator, features, graph models, training, inference, analytics
  frontend/             React/TypeScript console
  tests/                unit + integration tests
  configs/              reference experiment configuration
  docs/                 contracts, operations, reports and limitations
  reports/              measured reference metrics, plots, browser screenshots
  data/                 generated workspace (created on first launch)
  start.ps1 / start.sh  local launchers
  Dockerfile / docker-compose.yml
  .github/workflows/ci.yml
  .vscode/              workspace configuration
```

## Troubleshooting

- `uv` or `npm` not found: install the prerequisites and reopen VS Code.
- API responds 503: run `uv run ringguard prepare`, then restart API.
- Root returns 404: build frontend (`cd frontend; npm install; npm run build`) and restart API; or use Vite development mode.
- Port occupied: stop the conflicting process, or use another API port and change Vite proxy/CORS if needed.
- After retraining, restart the API (artifacts are cached in memory). Back up analyst notes before replacing the workspace: reviews refer to generated transaction IDs and do not automatically migrate between dataset versions.
- `ExecutionPolicy` error: use the scoped PowerShell invocation in Quick start. Do not change system-wide policy.
- Optional analytics install or MLflow fails: omit `-Analytics` for the core path; see setup.

## GitHub and author

Create an empty GitHub repository, run `git init`, `git add .`, `git commit -m "Initial RingGuard-GNN research release"`, `git branch -M main`, `git remote add origin <your-repository-url>`, and `git push -u origin main`. Do not commit generated workspaces, notes, secrets or node_modules. Review and understand the project before claiming skills on a resume. Add your name and GitHub link to this README when publishing.
