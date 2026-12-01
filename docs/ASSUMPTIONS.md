# Assumptions, tradeoffs and blueprint gap matrix

Based on both original RingGuard project documents and the pasted implementation brief. The user explicitly requested a complete ZIP and React-style advanced frontend instead of Streamlit, overriding the earlier staged conversation workflow. Implementation kept baseline-first ordering, but some phase exit gates could not be completed.

| Area | Implemented | Gap / risk |
|---|---|---|
| Foundation | uv project, seed/config, CLI, Git commits, VS Code, tests/CI files | Python 3.13 here vs 3.12 target; dependency download blocked; no generated uv.lock, npm lock, full lint/type gate |
| Data | 12,738 events, 1,200 accounts, eight suspicious patterns, validation, CSV, optional Parquet | No real/public dataset; no separate account/entity tables; no external ingest UI; pandas instead of Polars; DuckDB optional not used |
| Feature pipeline | 29 strict prior-event features, label/time isolation tests | Not every feature in blueprint (account age, distance, etc.); no versioned feature-store service |
| Baselines | Rules, logistic, forest, LightGBM, graph statistics | No Optuna search, full PR/calibration plots, memory profiling, production comparison |
| Graph learning | Native two-layer mean GraphSAGE-style, GAT attention, typed heterogeneous, time-decay walk-forward | PyG Data export optional/unverified, no HeteroData training, neighbor sampling, attention diagnostics, or entity ablation |
| Evaluation | AP/ROC/F1/top-K/Brier, temporal and reserved unseen accounts, weekly/per-pattern metrics, validation selection | Validation reused for tuning/calibration; no external evaluation, separate inductive training experiment or production promotion criteria |
| Ring analytics | Weak components, Louvain on large groups, motifs, ranked groups, Jaccard metrics | Shared entities inform features and motifs but do not independently link disconnected alerts; no ring-label training |
| Explanations | Deterministic historical evidence and graph context | SHAP, GNNExplainer, counterfactual attribution absent; not causal |
| Tracking | Local artifact loader, model-version label, optional MLflow run logging | MLflow dependency/registry integration unverified; no registry promotion or remote artifact loading |
| API and UI | FastAPI, React/TS, all principal investigator pages, review persistence, scoring, SVG graph zoom/select | TypeScript syntax only checked, real React19/Vite build unavailable; no login/RBAC/rate limit; local research use only |
| Storage | SQLite reviews, optional PostgreSQL URL, CSV + optional Parquet | Postgres untested; no versioned migrations; no MinIO/DVC/lakeFS/Dagster/SQLMesh |
| Monitoring | Request counts/latency, weekly performance, volume and score distribution | No automated Evidently drift monitor or production alerting |
| Release | ZIP, reference screenshots/results, setup, tests, Docker/CI config | Windows/npm/Docker not run; not production certified; actual phase gates incomplete |

No email, payment, user administration, upload or OAuth was specified as a core research requirement. They are not implemented. Custom CSS and SVG instead of Tailwind/Cytoscape; hash navigation instead of React Router; browser fetch instead of TanStack Query; native form constraints with server-side Pydantic instead of Zod/React Hook Form. These choices reduce dependencies and keep the interface usable. Optional extensions listed in the blueprint can be added after verification.
