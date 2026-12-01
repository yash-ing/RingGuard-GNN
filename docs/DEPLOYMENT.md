# Deployment

Local: use `start.ps1` or `start.sh`. For container build:

```bash
docker compose up --build
# Open http://127.0.0.1:8000
# Stop but preserve generated workspace and reviews
docker compose down
# Destructive: delete workspace and reviews only if intentionally resetting
# docker compose down -v
```

Multi-stage Dockerfile builds React in Node 22 and installs CPU PyTorch + backend in Python 3.12. The named data volume persists artifacts and SQLite reviews. Healthcheck waits for model readiness. Builds were not executed in this sandbox. If training is interrupted, regenerate before starting; delete only incomplete generated model artifacts, preserve notes separately. For Windows Docker, ensure Linux containers and WSL2 are configured.

Staging/production-style hosting is out of scope for this release: keep local port private. Add HTTPS gateway, identity/RBAC, secret management, managed Postgres with migrations/backups, artifact registry, monitoring and an independent model review before sharing. Request-level Prometheus counters and latency are exposed at `/metrics`; long-term drift service and alerting are not implemented. For offline drift assessment, compare model weekly metrics in Model lab; compare volume and score histogram in Overview. See SECURITY.md.
