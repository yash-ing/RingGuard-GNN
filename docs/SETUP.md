# Local setup

## Windows prerequisites

- VS Code, Git, uv, Node.js 22 LTS or newer compatible LTS, and a network connection for installation. Python 3.12 is the target managed by uv. CPU execution is supported; GPU is not required.
- Optional Docker Desktop with WSL2 for containerized execution. Allocate adequate disk space for PyTorch and dependencies.

Using Windows Terminal if winget is available:

```powershell
winget install --id Microsoft.VisualStudioCode -e
winget install --id Git.Git -e
winget install --id astral-sh.uv -e
winget install --id OpenJS.NodeJS.LTS -e
```

Reopen VS Code after installation. Verify `uv --version`, `node --version`, `npm --version` and `git --version`. Open the extracted folder, run the Windows launcher from README. Optional: select `.venv\Scripts\python.exe` in VS Code's Python interpreter selector. Recommended extensions are in `.vscode/extensions.json`.

## Core and optional analytics

```powershell
uv sync --python 3.12 --extra dev
uv run ringguard prepare --config configs/demo.json
```

For optional PyArrow, Polars, DuckDB, PyG, MLflow, Optuna and PostgreSQL driver:

```powershell
uv sync --python 3.12 --extra dev --extra analytics
uv run ringguard prepare --config configs/demo.json --mlflow
uv run mlflow ui --backend-store-uri data/workspace/mlruns --host 127.0.0.1 --port 5000
```

MLflow logging and optional Parquet are implemented but not verified in this packaging environment. Polars/DuckDB and Optuna are optional tooling dependencies, not used by the core pipeline. With MLflow 3.x local file-store restrictions, configure an appropriate tracking URI such as a local SQLite URI or running tracking server instead. The experiment logger does not implement model registry promotion.

## Environment

Set variables in the shell before launching. `.env.example` documents values; files are not automatically sourced.

| Variable | Default / purpose |
|---|---|
| `RINGGUARD_WORKSPACE` | `data/workspace` (relative to current directory) |
| `RINGGUARD_DATABASE_URL` | SQLite `reviews.db` in workspace; SQLAlchemy URL |
| `RINGGUARD_ORIGINS` | Comma-separated localhost/127.0.0.1 ports 5173, 8000 |
| `MLFLOW_TRACKING_URI` | Local workspace `mlruns` if tracking enabled |

Never commit real credentials. Keep server bound to loopback. To configure PostgreSQL, install analytics extra, create a dedicated database and limited user, set `RINGGUARD_DATABASE_URL=postgresql+psycopg://...`; SQLAlchemy creates the reviews table on first use. No versioned migration or PostgreSQL integration test was performed.
