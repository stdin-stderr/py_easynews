from __future__ import annotations

import base64
import json
import logging
import os
import re
from urllib.parse import parse_qs, quote, urlencode, urlparse, urlunparse

import httpx
import redis as redis_lib
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from StremioEasynews import StremioEasynews

app = FastAPI(docs_url=None, redoc_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET"],
    allow_headers=["*"],
)

logger = logging.getLogger(__name__)

_REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379")
_CACHE_TTL = 1800
_RESOLVE_TTL = 300
_redis_kwargs = dict(decode_responses=True, socket_connect_timeout=2, socket_timeout=2)

try:
    _redis: redis_lib.Redis | None = redis_lib.from_url(_REDIS_URL, **_redis_kwargs)
    _redis.ping()
    logger.info("Redis connected: %s", _REDIS_URL)
except Exception as _exc:
    logger.warning("Redis unavailable, caching disabled: %s", _exc)
    _redis = None

_aredis: redis_lib.asyncio.Redis | None = (
    redis_lib.asyncio.from_url(_REDIS_URL, **_redis_kwargs) if _redis is not None else None
)

MANIFEST = {
    "id": "community.py-easynews",
    "version": "1.0.0",
    "name": "Easynews",
    "description": "Easynews Usenet streams",
    "catalogs": [],
    "resources": [{"name": "stream", "types": ["movie", "series"], "idPrefixes": ["tt"]}],
    "types": ["movie", "series"],
    "behaviorHints": {"configurable": True, "configurationRequired": False},
}

CONFIGURE_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Easynews — Configure</title>
  <style>
    *, *::before, *::after { box-sizing: border-box; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      max-width: 480px; margin: 60px auto; padding: 0 20px;
      background: #1a1a2e; color: #eee;
    }
    h1 { color: #e94560; margin-bottom: 4px; }
    p { color: #aaa; font-size: 14px; margin-top: 4px; }
    label { display: block; margin-top: 16px; font-size: 13px; color: #aaa; }
    input[type=text], input[type=password] {
      width: 100%; padding: 10px 12px; margin-top: 6px;
      background: #16213e; border: 1px solid #0f3460; color: #fff;
      border-radius: 6px; font-size: 15px; outline: none;
      transition: border-color 0.2s;
    }
    input:focus { border-color: #e94560; }
    button {
      margin-top: 24px; width: 100%; padding: 12px;
      background: #e94560; border: none; color: #fff;
      font-size: 15px; border-radius: 6px; cursor: pointer;
      transition: background 0.2s;
    }
    button:hover { background: #c73652; }
    #result { display: none; margin-top: 28px; border-top: 1px solid #0f3460; padding-top: 20px; }
    #result label { margin-top: 0; }
    #install-url {
      width: 100%; padding: 10px 12px; margin-top: 6px;
      background: #16213e; border: 1px solid #0f3460; color: #aaa;
      border-radius: 6px; font-size: 12px; font-family: monospace;
      cursor: text;
    }
    #install-btn {
      display: block; margin-top: 14px; padding: 12px;
      background: #0f3460; color: #fff; text-decoration: none;
      border-radius: 6px; font-size: 15px; text-align: center;
      transition: background 0.2s;
    }
    #install-btn:hover { background: #1a4d8f; }
    .copy-hint { font-size: 12px; color: #666; margin-top: 6px; }
  </style>
</head>
<body>
  <h1>Easynews</h1>
  <p>Enter your Easynews credentials to generate a Stremio install link.</p>
  <form id="form">
    <label for="username">Username</label>
    <input id="username" name="username" type="text" autocomplete="username" placeholder="your username" required>
    <label for="password">Password</label>
    <input id="password" name="password" type="password" autocomplete="current-password" placeholder="your password" required>
    <button type="submit">Generate Install Link</button>
  </form>
  <div id="result">
    <label>Install URL</label>
    <input id="install-url" type="text" readonly onclick="this.select()">
    <p class="copy-hint">Click to select, then copy &amp; paste into Stremio — or use the button below.</p>
    <a id="install-btn" href="#">&#9654; Install in Stremio</a>
  </div>
  <script>
    function b64url(str) {
      // UTF-8 safe base64url (handles non-ASCII usernames/passwords)
      var bytes = new TextEncoder().encode(str);
      var binary = String.fromCharCode.apply(null, bytes);
      return btoa(binary).replace(/\\+/g, '-').replace(/\\//g, '_').replace(/=/g, '');
    }

    document.getElementById('form').addEventListener('submit', function(e) {
      e.preventDefault();
      var u = document.getElementById('username').value.trim();
      var p = document.getElementById('password').value;
      if (!u || !p) return;

      var cfg = b64url(JSON.stringify({u: u, p: p}));
      var host = window.location.host;
      var protocol = window.location.protocol;
      var manifestPath = '/' + cfg + '/manifest.json';

      document.getElementById('install-url').value = protocol + '//' + host + manifestPath;
      document.getElementById('install-btn').href = 'stremio://' + host + manifestPath;
      document.getElementById('result').style.display = 'block';
    });
  </script>
</body>
</html>"""


def _decode_config(config: str) -> dict:
    padded = config + "=" * (-len(config) % 4)
    return json.loads(base64.urlsafe_b64decode(padded))


def _encode_resolve_payload(url: str, username: str, password: str) -> str:
    sep = "&" if "?" in url else "?"
    auth_url = f"{url}{sep}u={quote(username, safe='')}&p={quote(password, safe='')}"
    return base64.urlsafe_b64encode(auth_url.encode()).rstrip(b"=").decode()


@app.get("/")
def root():
    return RedirectResponse("/configure")


@app.get("/configure", response_class=HTMLResponse)
def configure():
    return CONFIGURE_HTML


@app.get("/resolve/{payload}/{filename}")
async def resolve(payload: str, filename: str):
    if _aredis is not None:
        try:
            cached_url = await _aredis.get(f"resolve:{payload}")
            if cached_url:
                return RedirectResponse(cached_url, status_code=307)
        except Exception as exc:
            logger.warning("Redis GET failed: %s", exc)

    padded = payload + "=" * (-len(payload) % 4)
    auth_url = base64.urlsafe_b64decode(padded).decode()

    parsed = urlparse(auth_url)
    qs = parse_qs(parsed.query, keep_blank_values=True)
    username = qs.get("u", [""])[0]
    password = qs.get("p", [""])[0]

    clean_qs = {k: v[0] for k, v in qs.items() if k not in ("u", "p")}
    clean_url = urlunparse(parsed._replace(query=urlencode(clean_qs) if clean_qs else ""))

    host = parsed.hostname or ""
    if not re.fullmatch(r"([a-z0-9-]+\.)*easynews\.com", host, re.IGNORECASE):
        return JSONResponse({"error": "domain not allowed"}, status_code=403)

    auth = base64.b64encode(f"{username}:{password}".encode()).decode()
    async with httpx.AsyncClient(follow_redirects=True) as client:
        resp = await client.get(
            clean_url,
            headers={"Authorization": f"Basic {auth}", "Range": "bytes=0-0"},
        )
    resolved_url = str(resp.url)

    if _aredis is not None:
        try:
            await _aredis.set(f"resolve:{payload}", resolved_url, ex=_RESOLVE_TTL)
        except Exception as exc:
            logger.warning("Redis SET failed: %s", exc)

    return RedirectResponse(resolved_url, status_code=307)


@app.get("/{config}/manifest.json")
def manifest(config: str):
    return JSONResponse(MANIFEST)


@app.get("/{config}/stream/{type_}/{id_}.json")
def stream(config: str, type_: str, id_: str, request: Request):
    cfg = _decode_config(config)
    username, password = cfg["u"], cfg["p"]

    parts = id_.split(":")
    imdb_id = parts[0]
    season = int(parts[1]) if len(parts) >= 3 else None
    episode = int(parts[2]) if len(parts) >= 3 else None

    cache_key = f"stream:{type_}:{id_}"
    raw_streams: list | None = None

    if _redis is not None:
        try:
            cached = _redis.get(cache_key)
            if cached is not None:
                raw_streams = json.loads(cached)
                logger.debug("Cache HIT %s", cache_key)
        except Exception as exc:
            logger.warning("Redis GET failed, bypassing cache: %s", exc)

    if raw_streams is None:
        se = StremioEasynews(username, password)
        raw_streams = se.get_streams(imdb_id, season, episode)
        if _redis is not None:
            try:
                _redis.set(cache_key, json.dumps(raw_streams), ex=_CACHE_TTL)
                logger.debug("Cache SET %s (TTL=%ds)", cache_key, _CACHE_TTL)
            except Exception as exc:
                logger.warning("Redis SET failed: %s", exc)

    base_url = str(request.base_url).rstrip("/")
    proxied = []
    for s in raw_streams:
        original_url = s["url"]
        filename = quote(os.path.basename(original_url), safe="")
        payload = _encode_resolve_payload(original_url, username, password)
        proxied.append({**s, "url": f"{base_url}/resolve/{payload}/{filename}"})

    return JSONResponse({"streams": proxied})
