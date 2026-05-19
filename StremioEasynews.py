from __future__ import annotations

import difflib
import json
import re
import urllib.request
from typing import Any

from PTT import parse_title

from easynews import EasynewsClient, FileData


_RESOLUTION_RANK: dict[str, int] = {
    "2160p": 4,
    "4k": 4,
    "1080p": 3,
    "720p": 2,
    "480p": 1,
}

_ACCEPTED_EXTENSIONS = {
    ".mkv", ".mp4", ".avi", ".mov", ".wmv",
    ".mpg", ".mpeg", ".m4v", ".flv", ".webm",
    ".divx", ".xvid",
}

_MIN_RUNTIME_SECONDS = 300  # 5 minutes


def _normalize_title(t: str) -> str:
    t = t.lower()
    t = re.sub(r"[^\w\s]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _title_similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, _normalize_title(a), _normalize_title(b)).ratio()


class StremioEasynews:
    IMDB_SUGGESTION_URL = "https://v2.sg.media-imdb.com/suggestion/t/{imdb_id}.json"
    TITLE_MATCH_THRESHOLD = 0.80

    def __init__(self, username: str, password: str) -> None:
        self._client = EasynewsClient(username, password)

    def resolve_imdb(self, imdb_id: str) -> dict[str, Any]:
        url = self.IMDB_SUGGESTION_URL.format(imdb_id=imdb_id)
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode())

        entries = data.get("d", [])
        if not entries:
            raise ValueError(f"No IMDB results for {imdb_id}")

        entry = next((e for e in entries if e.get("id") == imdb_id), entries[0])
        return {
            "title": entry.get("l", ""),
            "year": entry.get("y"),
            "qid": entry.get("qid", "movie"),
        }

    def _build_queries(
        self,
        title: str,
        year: int | None,
        qid: str,
        season: int | None,
        episode: int | None,
    ) -> list[str]:
        if qid == "tvSeries" and season is not None and episode is not None:
            return [
                f"{title} S{season:02d}E{episode:02d}"
            ]
        if year:
            return [f"{title} {year}"]
        return [title]

    def _dedupe(self, results: list[FileData]) -> list[FileData]:
        seen: set[str] = set()
        out: list[FileData] = []
        for f in results:
            if f.file_id not in seen:
                seen.add(f.file_id)
                out.append(f)
        return out

    def _match_file(
        self,
        file_data: FileData,
        parsed: dict,
        title: str,
        year: int | None,
        season: int | None,
        episode: int | None,
        qid: str,
    ) -> bool:
        parsed_title = parsed.get("title", "")
        if not parsed_title:
            return False
        if _title_similarity(parsed_title, title) < self.TITLE_MATCH_THRESHOLD:
            return False

        parsed_year = parsed.get("year")
        if year and parsed_year:
            if abs(int(parsed_year) - int(year)) > 1:
                return False

        if qid == "tvSeries" and season is not None and episode is not None:
            if season not in parsed.get("seasons", []):
                return False
            if episode not in parsed.get("episodes", []):
                return False

        return True

    def _filter(
        self,
        results: list[FileData],
        title: str,
        year: int | None,
        season: int | None,
        episode: int | None,
        qid: str,
        debug: bool = False,
    ) -> list[FileData]:
        out: list[FileData] = []
        for f in results:
            if f.passwd:
                if debug:
                    print(f"[SKIP passwd] {f.filename}")
                continue
            if f.virus:
                if debug:
                    print(f"[SKIP virus] {f.filename}")
                continue
            if (f.runtime or 0) < _MIN_RUNTIME_SECONDS:
                if debug:
                    print(f"[SKIP runtime={f.runtime}s] {f.filename}")
                continue
            if f.extension.lower() not in _ACCEPTED_EXTENSIONS:
                if debug:
                    print(f"[SKIP ext={f.extension!r}] {f.filename}")
                continue
            parsed = parse_title(f.filename)
            if not self._match_file(f, parsed, title, year, season, episode, qid):
                if debug:
                    sim = _title_similarity(parsed.get("title", ""), title)
                    print(
                        f"[SKIP match] {f.filename!r} "
                        f"parsed={parsed.get('title')!r} sim={sim:.2f} "
                        f"year={parsed.get('year')} s={parsed.get('season')} e={parsed.get('episode')}"
                    )
                continue
            out.append(f)
        return out

    def debug_streams(
        self,
        imdb_id: str,
        season: int | None = None,
        episode: int | None = None,
    ) -> list[dict]:
        meta = self.resolve_imdb(imdb_id)
        title: str = meta["title"]
        year: int | None = meta.get("year")
        qid: str = meta.get("qid", "movie")
        print(f"[IMDB] title={title!r} year={year} qid={qid}")

        queries = self._build_queries(title, year, qid, season, episode)
        print(f"[QUERIES] {queries}")

        raw: list[FileData] = []
        for q in queries:
            results = self._client.search(q)
            print(f"[SEARCH] {q!r} → {len(results)} results")
            raw.extend(results)

        deduped = self._dedupe(raw)
        print(f"[DEDUPED] {len(deduped)} results")
        filtered = self._filter(deduped, title, year, season, episode, qid, debug=True)
        print(f"[FILTERED] {len(filtered)} results")
        sorted_results = self._sort(filtered)
        return [self._to_stream(f) for f in sorted_results]

    def _sort(self, results: list[FileData]) -> list[FileData]:
        def sort_key(f: FileData) -> tuple[int, int]:
            parsed = parse_title(f.filename)
            res = (parsed.get("resolution") or "").lower()
            rank = _RESOLUTION_RANK.get(res, 0)
            return (-rank, -(f.raw_size or 0))

        return sorted(results, key=sort_key)

    def _to_stream(self, f: FileData) -> dict:
        parsed = parse_title(f.filename)
        resolution = parsed.get("resolution") or f.fullres or ""
        codec = f.video_codec or parsed.get("codec") or ""
        detail = " | ".join(filter(None, [resolution, codec, f.size_str]))
        return {
            "url": f.download_url,
            "title": f"{f.filename}\n{detail}",
            "behaviorHints": {
                "filename": f.filename,
                "videoSize": f.raw_size,
            },
        }

    def get_streams(
        self,
        imdb_id: str,
        season: int | None = None,
        episode: int | None = None,
    ) -> list[dict]:
        meta = self.resolve_imdb(imdb_id)
        title: str = meta["title"]
        year: int | None = meta.get("year")
        qid: str = meta.get("qid", "movie")

        queries = self._build_queries(title, year, qid, season, episode)

        raw: list[FileData] = []
        for q in queries:
            raw.extend(self._client.search(q))

        deduped = self._dedupe(raw)
        filtered = self._filter(deduped, title, year, season, episode, qid)
        sorted_results = self._sort(filtered)
        return [self._to_stream(f) for f in sorted_results]

    def resolve_url(self, url: str) -> str:
        return self._client.resolve_url(url)