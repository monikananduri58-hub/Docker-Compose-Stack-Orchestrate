# Day 4: Docker-Compose Stack Orchestration

Three containers wired together with Docker Compose:

| Service  | Image / Build        | Role                                   | Network            |
|----------|----------------------|----------------------------------------|--------------------|
| `client` | nginx (`./client`)   | Serves the web UI, proxies `/api/*`    | frontend           |
| `api`    | Flask + gunicorn     | REST API with input validation         | frontend, backend  |
| `db`     | postgres:16-alpine   | Persistent storage (named volume)      | backend            |

```
browser -> client:80 (nginx) -> api:5000 (Flask) -> db:5432 (Postgres)
```

The database is only on the `backend` network, so the client can't reach it directly.
Startup order is enforced with healthchecks: `db` healthy -> `api` healthy -> `client` starts.

## Run

```bash
cp .env.example .env        # optional; defaults work too
docker compose up -d --build
```
Open http://localhost:8080 (change with `CLIENT_PORT` in `.env`).

Stop: `docker compose down` (add `-v` to also delete the database volume).

## API

| Method | Path                | Notes                                |
|--------|---------------------|--------------------------------------|
| GET    | `/api/health`       | API liveness                         |
| GET    | `/api/health/db`    | Checks the Postgres connection       |
| GET    | `/api/items`        | `?limit=1..100&offset>=0`            |
| POST   | `/api/items`        | `{"name": str, "quantity": int>=0}`  |
| GET    | `/api/items/{id}`   | id must be a positive integer        |
| DELETE | `/api/items/{id}`   | 204 on success                       |

## Input checks

- `name`: required, non-empty string, max 100 characters (trimmed)
- `quantity`: required integer >= 0 (booleans and decimals rejected)
- `id`, `limit`, `offset`: validated integers
- Body must be valid JSON object
- Errors return `400` with `{"error": "bad_request", "message": "..."}`
- The database also enforces `quantity >= 0` with a CHECK constraint

## Tests

1. Unit tests (no Docker needed):
   ```bash
   cd api && pip install flask && python -m unittest -v
   ```
2. Integration tests against the running stack:
   ```bash
   docker compose up -d --build
   python tests/test_stack.py
   ```
   They are skipped automatically if the stack is not running.

## Project layout

```
docker-compose.yml
.env.example
db/init.sql
api/        Dockerfile, app.py, requirements.txt, test_app.py
client/     Dockerfile, nginx.conf, index.html
tests/      test_stack.py
```
