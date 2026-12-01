# Database and storage

Core analytical storage is immutable-on-run CSV (optional Parquet). `transactions.csv` primary key is transaction_id; `features.csv` and `scores.csv` join one-to-one by that key. The score table covers test transactions only. `metrics.json`, model files and scaler belong to the same generated dataset. SHA-256 records raw CSV identity. No real PII.

Operational metadata uses SQLite by default; SQLAlchemy also supports PostgreSQL when the driver is installed. Table `reviews`:

| Column | Type | Constraint |
|---|---|---|
| transaction_id | VARCHAR(80) | Primary key; API verifies reference exists in analytical data |
| status | VARCHAR(20) | Non-null; API enum: open, reviewing, resolved, dismissed |
| note | TEXT | Non-null; max 2,000 chars at API boundary |
| updated_at | DateTime(timezone=True) | Non-null; server UTC |

Schema bootstraps via SQLAlchemy `create_all`; initial seed is empty. No cross-store SQL foreign key is possible. Dataset regeneration can change IDs' meaning: keep separate workspaces or back up and reset the reviews table when training on a different dataset. Versioned Alembic migrations, user access control, audit history, and PostgreSQL testing are not included. To back up SQLite while API is stopped, copy `reviews.db` and dataset report together. Do not upload review data to GitHub.
