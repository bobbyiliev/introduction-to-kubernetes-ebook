# The notes app

A small web app used as the example in the book. It is a Python web server that stores short notes in PostgreSQL, or in memory when no database is set.

Build the image:

```bash
docker build -t notes:1.0 .
docker build --build-arg APP_VERSION=2.0 -t notes:2.0 .
```

The images are also published on GitHub Container Registry for `amd64` and `arm64`, as `ghcr.io/bobbyiliev/notes:1.0` and `ghcr.io/bobbyiliev/notes:2.0`. The [notes image workflow](../.github/workflows/notes-image.yml) builds them again when this folder changes.

## Endpoints

| Path | What it does |
|------|--------------|
| `GET /` | Returns a greeting with the app version and the Pod name |
| `GET /notes` | Lists the notes as JSON |
| `POST /notes` | Adds a note, for example `{"text": "buy milk"}` |
| `GET /healthz` | Returns `ok` while the process runs (liveness) |
| `GET /readyz` | Returns `ready` when the database answers (readiness) |
| `GET /work?ms=200` | Uses the CPU for the given time (scaling tests) |

## Settings

| Variable | Default | What it does |
|----------|---------|--------------|
| `APP_VERSION` | `1.0` | The version in the greeting (set at build time) |
| `GREETING` | `Hello` | The first word of the greeting |
| `PORT` | `8080` | The port the app listens on |
| `DATABASE_URL` | empty | A PostgreSQL connection string, for example `postgresql://notes:secret@postgres:5432/notes` |
