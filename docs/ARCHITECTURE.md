# Architecture and implementation plan

## Requirements

The original Complete Project Plan and Product Development Blueprint specify an educational multi-hop temporal graph research platform, not a compliance engine. Main users: fraud analysts, AML investigators, ML engineers, data scientists, portfolio reviewers. Required outputs: transaction scores, account risk, ranked groups, evidence, reproducible evaluation, API, investigator interface. The user explicitly replaced Streamlit with a polished frontend.

## Components

| Component | Responsibility |
|---|---|
| `data.py` | Pydantic event contract, seeded background and motif generator, chronological split, CSV and optional Parquet |
| `features.py` | Stateful causal event features; simultaneous events do not see each other |
| `graph.py` | Weekly snapshots, account and entity nodes, reverse relations, GraphSAGE-style/GAT/typed/time-decay encoders |
| `training.py` | Baseline-first training, train-only normalization, validation AP, Platt scaling, threshold optimization, held-out metrics |
| `investigation.py` | Risk-score joins, rank communities, historical context, motif evidence, ring evaluation |
| `predictor.py` | Trusted artifact loading, point-in-time scoring of new event |
| `reviews.py` | SQLAlchemy persistent review records |
| `app/api.py` | FastAPI endpoint validation, request ID, CORS, health and metrics, static frontend |
| `frontend/src/` | Typed API responses, React navigation, responsive SVG charts, graph selection/zoom, forms and loading/error states |

The UI consumes API data, not hardcoded mock metrics. Offline graph modeling uses native PyTorch to avoid compiled extension dependencies. `Snapshot.as_pyg()` optionally exports a Data object with node features, relation IDs, edge weights. No learned node IDs: unseen candidate accounts enter as isolated nodes until historical edges become available. Weekly graph histories include preceding events even during test, but never labels and never candidate edges. The retrospective account/ring views are distinct from prediction-time context.

## Phase sequence executed

Foundation → seeded data → historical features and splits → tabular baselines → graph snapshots → GraphSAGE/GAT → typed heterogeneity and temporal decay → ring analytics → evidence → local artifacts/inference → API → React → tests/docs. Partial validation gates were executed using installed tools; fresh dependency installs, strict formatting/type checks, PyG/MLflow integrations, and Docker are not verified. See [gap matrix](ASSUMPTIONS.md).
