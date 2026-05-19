# py-easynews

Stremio addon that serves Easynews Usenet streams. Search by IMDB ID, filter by title/year/season/episode, return ranked playable links.

## Requirements

- Easynews account
- Docker (recommended) or Python 3.12+

## Run with Docker Compose

```bash
docker compose up -d
```

Open [http://localhost:8000](http://localhost:8000), enter your Easynews credentials, and install the generated link in Stremio.

## Run locally

```bash
pip install -r requirements.txt
uvicorn addon:app --host 0.0.0.0 --port 8000
```

Redis is optional. Without it the addon works but skips caching. To enable, set `REDIS_URL`:

```bash
REDIS_URL=redis://localhost:6379 uvicorn addon:app --host 0.0.0.0 --port 8000
```

## Configuration

Credentials are passed via a base64url-encoded path segment — no server-side storage. The configure page at `/configure` generates the install URL.

| Env var | Default | Description |
|---|---|---|
| `REDIS_URL` | `redis://localhost:6379` | Redis connection URL |

## Caching

| Endpoint | TTL | Key |
|---|---|---|
| `stream` | 30 min | `stream:{type}:{imdb_id}` |
| `resolve` | 5 min | `resolve:{payload}` |

## Architecture

```
addon.py          FastAPI server — manifest, stream, resolve endpoints
StremioEasynews.py  IMDB lookup, search, filtering, ranking
easynews.py       Easynews HTTP API client
```
