# RingGuard-GNN learning guide

This guide is a beginner-oriented tour of the implementation: where code lives, how synthetic events become model scores, how the API and React console use those scores, and how to verify the pipeline. It follows the checked-in implementation and related project documents rather than describing unimplemented blueprint features.

> **Important:** RingGuard is an educational research application built around generated synthetic transactions. Its scores, evidence, account summaries, and detected groups are exploratory signals. They do not prove fraud, identify a real criminal, establish real-world model performance, or make an AML/compliance decision.

## What the project does

At a high level, one reproducible local run:

1. Generates a time-ordered synthetic transaction table with labels for model development and evaluation.
2. Derives per-event features using only information available strictly before each event.
3. Splits events into chronological train, validation, and test periods.
4. Fits rules, tabular baselines, and four PyTorch graph encoders.
5. Uses validation results for model selection, probability calibration, and an alert threshold; reports final metrics on the held-out test period.
6. Writes local data and model artifacts.
7. Serves investigation and scoring endpoints through FastAPI; the React UI reads these endpoints and can save analyst review notes to a local database.

The distinction between prediction-time context and retrospective analysis matters. New-event prediction sees historical events before its timestamp; the UI's account and ring pages summarize the generated dataset and held-out scores for investigation. They are not predictions made at one common historical cutoff.

## Repository map

| Location | Responsibility |
|---|---|
| `app/api.py` | FastAPI app, validation, routes, CORS/origin handling, request IDs, metrics, and serving the built frontend. |
| `src/ringguard/data.py` | Pydantic transaction request contract, seeded synthetic event generator, validation, chronological split, and CSV/optional Parquet helpers. |
| `src/ringguard/features.py` | Ordered feature contract, strictly prior-history state, equal-timestamp batch handling, and human-readable heuristic evidence. |
| `src/ringguard/graph.py` | Weekly historical graph snapshots and native PyTorch mean-aggregation, attention, typed, and temporal graph models. |
| `src/ringguard/training.py` | Baselines, graph training, calibration, threshold selection, evaluation, and local artifact/report writing. |
| `src/ringguard/investigation.py` | Held-out score joins, overview summaries, retrospective account context, alert-community discovery, and transaction evidence. |
| `src/ringguard/predictor.py` | Trusted local artifact loading and point-in-time scoring for a new event. |
| `src/ringguard/reviews.py` | SQLAlchemy persistence for analyst review status and notes. |
| `src/ringguard/settings.py` | Workspace resolution, reproducible seeding, and logging configuration. |
| `frontend/src/main.tsx` | React navigation, API calls, page rendering, forms, charts, and interactive SVG network. |
| `frontend/src/types.ts`, `frontend/src/styles.css` | Frontend response types and visual/responsive styling. |
| `tests/` | Unit and API integration checks for data/features, graph models, foundation behavior, endpoints, inference, and review persistence. |
| `configs/demo.json` | Default reference seed, event count, time span, epochs, and optional tracking flag. |
| `docs/` | Operational and technical references. Start with [ARCHITECTURE.md](./ARCHITECTURE.md), then [DATA-CONTRACT.md](./DATA-CONTRACT.md), [EVALUATION.md](./EVALUATION.md), [API.md](./API.md), [DATABASE.md](./DATABASE.md), [TESTING.md](./TESTING.md), and [ASSUMPTIONS.md](./ASSUMPTIONS.md). |

Generated files normally live in `data/workspace/`. The workspace can be changed with `RINGGUARD_WORKSPACE`; paths in config and the default workspace are relative to the process working directory unless an absolute path is used.

## A staged learning path

You do not need to understand every model before running the app. Follow the stages in order; each stage gives you a concrete output to inspect.

### Stage 1 — Run the complete local application

On Windows, install the prerequisites listed in [SETUP.md](./SETUP.md), open the project folder in VS Code, and run from PowerShell:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\start.ps1
```

The launcher syncs Python dependencies, prepares the workspace if necessary, installs/builds the frontend, then starts Uvicorn bound to `127.0.0.1:8000`. Open `http://127.0.0.1:8000`; the generated API reference is at `http://127.0.0.1:8000/docs`. Stop with Ctrl+C. This is a local research app; do not expose it directly to the public internet.

To force regeneration and retraining, use `.\start.ps1 -Retrain`. The standard path trains all nine candidates and can take longer than simply loading an existing workspace. The launcher skips preparation when a report already exists, so an old workspace can continue to serve its prior artifacts.

### Stage 2 — Understand the generated event table

`generate(seed, n, weeks)` creates background transactions and injects eight labeled synthetic motifs: chain, fan-in, fan-out, pass-through, cycle, shared device, shared IP, and location. The default experiment uses seed 42, 12,000 requested background events, 18 weeks, and adds motif events, producing 12,738 total events in the documented reference run.

Each row has a unique transaction ID, UTC timestamp, sender and receiver account IDs, amount, currency, type, channel, device/IP/merchant/location IDs, and training/evaluation-only columns such as `is_fraud`, `ring_id`, and `pattern`. All IDs and behavior are synthetic. Accounts `ACC_1100` through `ACC_1199` are reserved for test-period unseen-account evaluation; before the test period the generator samples from the other accounts.

`Transaction` is the current-event input contract for online scoring. It validates ID patterns, finite positive bounded amount, enumerated currency/type/channel, aware timestamp, and distinct sender and receiver. It rejects extra fields, including labels. Generated labels help train and evaluate offline; they are not accepted as inference input and must not enter the feature vector.

Read [DATA-CONTRACT.md](./DATA-CONTRACT.md) for the complete field and feature definitions. The generated dataset is deliberately not a statistically representative simulator of financial behavior.

### Stage 3 — Follow chronological splitting and feature construction

`temporal_split` uses whole-week cutoffs: the first 60% of weeks are training, through 78% are validation, and the remainder is test. With the default 18 weeks, the documented reference counts are 7,171 train, 2,810 validation, and 2,757 test.

`build_features` expects rows sorted by timestamp and advances a `History` state:

1. It groups rows with the same timestamp.
2. It builds every feature vector in the group against the same pre-group state.
3. Only after all vectors exist does it add the batch's events to history.

This prevents same-timestamp rows from seeing one another. Each event's vector uses prior amounts, counts, counterparties, devices/IPs, locations, and directed graph structure. The 29-value feature order is defined by `FEATURES`; the first 21 are the tabular-only subset (`TABULAR`). No label, ring ID, or pattern is used to make the vector.

This is the project's main leakage guard: an event at time `t` cannot use rows at `t` or later as its feature history. Feature scaling is also fitted on training rows only. `tests/test_data_features.py` checks deterministic generation, chronological ordering, same-time isolation, and that changing a label does not change features.

### Stage 4 — Learn how graph snapshots differ from event features

The feature engine describes an event and its prior activity. The graph engine describes a weekly history:

- For each candidate week, `snapshot` first filters history to `timestamp < cutoff`.
- The current candidate event is represented as a sender/receiver pair for the decoder; it is **not** added as a message-passing history edge.
- Nodes are accounts in the ordinary graph. In heterogeneous mode, historical devices, IPs, merchants, and locations are included as typed nodes.
- Historical edges are represented in both directions with relation IDs. Temporal snapshots attach an exponentially decayed edge weight with a four-week time constant.

The model encodes nodes through two message-passing layers and combines sender embedding, receiver embedding, and the current event feature vector in a directed event decoder. The implemented candidates are:

| Candidate | What the code implements |
|---|---|
| `graphsage` | Two-layer mean neighbor aggregation, with a self transformation. |
| `gat` | Multi-head attention over graph neighbors. |
| `heterogeneous` | Mean aggregation with relation-specific transformations and reverse relations in a typed homogeneous tensor representation. |
| `temporal` | Mean aggregation weighted by age-decayed historical edges. |

The graph implementation uses native PyTorch and NetworkX, not a required PyTorch Geometric runtime. `Snapshot.as_pyg()` is an optional export helper; training does not use PyG `HeteroData`. There are no learned account-ID embeddings: an unseen account can be represented as a new/isolated account node until historical edges exist.

`test_graph.py` checks the strict weekly cutoff and that each encoder produces finite outputs and supports backpropagation. Read [ARCHITECTURE.md](./ARCHITECTURE.md) and [EVALUATION.md](./EVALUATION.md) for additional design details and known omissions.

### Stage 5 — Trace training, model selection, and evaluation

Run preparation directly when working on the backend:

```powershell
uv sync --python 3.12 --extra dev
uv run ringguard prepare --config configs/demo.json
uv run ringguard report
```

The training sequence is baseline-first:

1. Build the generated table, all chronological features, and labels.
2. Fit `StandardScaler` on train rows only.
3. Evaluate the deterministic rule baseline.
4. Fit logistic regression, random forest, LightGBM, and LightGBM with all graph/statistical features.
5. Build homogeneous and heterogeneous snapshots and train the four graph encoders.
6. For each candidate, fit a logistic Platt calibrator on validation predictions, then choose the threshold maximizing validation F1.
7. Rank candidates by calibrated validation average precision (AP); choose the serving candidate from that validation ranking.
8. Use the test labels only to report held-out metrics and save scores for test-period transactions.

The nine candidates are one rules baseline, four tabular/LightGBM baselines, and four graph models. Metrics include average precision (reported as the project's PR-AUC convention), ROC-AUC, precision, recall, F1, Brier score, false positives, top-K precision/recall, inductive metrics for reserved accounts, weekly results, and per-pattern recall.

Avoid interpreting the reference numbers as a production claim. Validation is reused for checkpoint selection, calibration, threshold selection, and candidate ranking; the docs identify this as a source of validation optimism. The test period is a synthetic held-out slice, not independent external validation. The inductive subset is a subset of the temporal test, not a separate training split. No result here demonstrates that a GNN beats a tabular model or that a model detects real fraud.

### Stage 6 — Follow artifact loading and online scoring

Preparation writes the report, tables, scaler, model weights, candidate metadata, and a selected test-score table into the workspace. Depending on the candidate, weights use `.pt` (PyTorch) or `.joblib` (classical model); each candidate's `*-meta.joblib` includes its feature-column count, calibrator, threshold, and model metadata. `metrics.json` records experiment metadata, metrics, selected model, validation cutoff, and dataset hash.

When `Predictor` loads, it reads the local report, data and features, selected model metadata, scaler, and weights, then builds retrospective investigation data. For a new request it:

1. Validates the event with the Pydantic contract.
2. Rejects timestamps before the validation cutoff and transaction IDs already in the generated dataset.
3. Rebuilds historical `History` from generated events strictly earlier than the request timestamp.
4. Creates the request's features; scales them using the train-fitted scaler.
5. Scores with the selected model, calibrates the raw score, and compares it with the saved validation threshold.
6. Returns reasons generated from configured historical rules and `persisted: false`.

The reasons are explanatory heuristics, not causal model attribution. Inference does not write the new transaction into the historical CSV or database. Keep artifacts local and load only artifacts generated by a trusted local run; joblib is pickle-based.

### Stage 7 — Trace the API and frontend

`app/api.py` creates the FastAPI application. Model-dependent routes lazily load and cache a `Predictor`; health is independent of model files, while readiness requires a prepared workspace. The API exposes overview, paginated transactions/accounts, transaction/account/ring details, prediction, reviews, model information, and Prometheus metrics. Validation errors are generally 422, unknown records 404, and missing model artifacts 503.

The React app in `frontend/src/main.tsx` is a single-page app with hash-based navigation. It fetches route data from the API, renders a screen-specific loading/error/empty state, and submits review and scoring forms. A transaction review is persisted through `PUT /v1/reviews/{transaction_id}`; inference is not persisted. See [API.md](./API.md) and [FRONTEND_GUIDE.md](./FRONTEND_GUIDE.md) for a route-by-route account of implemented behavior.

### Stage 8 — Understand storage and test boundaries

The generated transaction, feature, and test-score tables are CSV; Parquet output is optional when PyArrow is installed. `reviews.db` is a SQLite database by default, using SQLAlchemy table `reviews`; `RINGGUARD_DATABASE_URL` can select another supported URL, but PostgreSQL integration is not verified. Reviews are keyed by transaction ID and have status, note, and update time. Replacing the dataset can change what an ID means, so keep workspaces separate or back up/reset reviews when regenerating. See [DATABASE.md](./DATABASE.md).

Run the focused Python suite:

```powershell
uv run pytest -q
```

Frontend checks/build:

```powershell
Set-Location frontend
npm install
npm run typecheck
npm run build
```

The build command runs TypeScript checking and Vite production bundling. Review [TESTING.md](./TESTING.md) and [TEST-REPORT.md](./TEST-REPORT.md) before relying on verification claims: the recorded report states that the shipped React 19/Vite production build and full typecheck were blocked in its packaging environment. A CI workflow or configured Dockerfile is not, by itself, evidence those workflows passed.

## What is implemented, and what is not

Implemented: deterministic synthetic data; chronological windows; causal-history feature generation; native graph encoders; baseline and graph training; validation calibration and thresholding; held-out metrics; local artifact loading; REST API; React investigation pages; SQLite review persistence; request-level metrics.

Not implemented or not verified: production financial-data ingestion; external/real-world validation; authenticated users or role-based access; production AML compliance; automatic enforcement; versioned schema migrations; production-grade model registry/promotion; model explanation by SHAP/GNNExplainer; complete feature store/orchestration stack; and proven React 19 build, Docker, PostgreSQL, or optional analytics integration as documented in [ASSUMPTIONS.md](./ASSUMPTIONS.md), [SECURITY.md](./SECURITY.md), and [TEST-REPORT.md](./TEST-REPORT.md).

## Recommended next steps for a learner

1. Run the application and inspect Overview, Model lab, and a transaction detail before editing.
2. Read `Transaction`, then trace a single row through `build_features` and `History`.
3. Use a test to verify an invariant before changing data/features (strict time cutoff, no equal-time leakage, no label leakage).
4. Trace `train_gnn` and one `EdgeGNN` forward pass; compare a graph model against the LightGBM baseline.
5. Follow one endpoint from route declaration through `Investigation` or `Predictor` into the frontend call.
6. Change only synthetic data/config parameters, regenerate in a separate workspace, and compare the resulting held-out report.
7. Keep claims proportionate to evidence: report the seed, split, dataset hash, and whether a number is validation or test performance.
