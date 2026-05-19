from __future__ import annotations

import base64
import dataclasses
import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any


class EasynewsJSONEncoder(json.JSONEncoder):
    def default(self, obj: Any) -> Any:
        if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
            return dataclasses.asdict(obj)
        return super().default(obj)


@dataclass
class RawFileData:
    file_id: str        # 0
    field1: str         # 1 — unknown (empty in observed responses)
    extension: str      # 2
    thumb_res: str      # 3 — thumbnail resolution e.g. "240 x 135"
    size_str: str       # 4 — human-readable size e.g. "1.2 GB"
    post_date: str      # 5
    subject: str        # 6
    poster: str         # 7
    message_id: str     # 8
    group: str          # 9
    filename: str       # 10
    extension2: str     # 11
    video_codec: str    # 12
    video_format: str   # 13
    runtime_str: str    # 14 — human-readable runtime e.g. "43m:58s"
    bps: Any            # 15
    sample_rate: Any    # 16
    fps: Any            # 17
    audio_codec: str    # 18
    field19: str        # 19 — hash
    expire_date: Any    # 20
    field35: str        # 35
    id_suffix: str      # "id" — appended to file_id in download path e.g. "d337"
    content_type: str
    height: str
    width: str
    thumb_height: int
    thumb_width: int
    fullres: str
    audio_langs: list[str] | None
    subtitle_langs: Any
    passwd: bool
    virus: bool
    expires: Any
    nfo: str
    ts: int
    raw_size: int
    volume: bool
    sc: bool
    primary_url: str
    fallback_url: str
    sb: int
    size: int | float
    runtime: int | float
    sig: str

    @classmethod
    def from_dict(cls, d: dict) -> RawFileData:
        return cls(
            file_id=d.get("0", ""),
            field1=d.get("1", ""),
            extension=d.get("2", ""),
            thumb_res=d.get("3", ""),
            size_str=d.get("4", ""),
            post_date=d.get("5", ""),
            subject=d.get("6", ""),
            poster=d.get("7", ""),
            message_id=d.get("8", ""),
            group=d.get("9", ""),
            filename=d.get("10", ""),
            extension2=d.get("11", ""),
            video_codec=d.get("12", ""),
            video_format=d.get("13", ""),
            runtime_str=d.get("14", ""),
            bps=d.get("15"),
            sample_rate=d.get("16"),
            fps=d.get("17"),
            audio_codec=d.get("18", ""),
            field19=d.get("19", ""),
            expire_date=d.get("20"),
            field35=d.get("35", ""),
            id_suffix=d.get("id", ""),
            content_type=d.get("type", ""),
            height=d.get("height", ""),
            width=d.get("width", ""),
            thumb_height=d.get("theight", 0),
            thumb_width=d.get("twidth", 0),
            fullres=d.get("fullres", ""),
            audio_langs=d.get("alangs"),
            subtitle_langs=d.get("slangs"),
            passwd=d.get("passwd", False),
            virus=d.get("virus", False),
            expires=d.get("expires"),
            nfo=d.get("nfo", ""),
            ts=d.get("ts", 0),
            raw_size=d.get("rawSize", 0),
            volume=d.get("volume", False),
            sc=d.get("sc", False),
            primary_url=d.get("primaryURL", ""),
            fallback_url=d.get("fallbackURL", ""),
            sb=d.get("sb", 0),
            size=d.get("size", 0),
            runtime=d.get("runtime", 0),
            sig=d.get("sig", ""),
        )


class FileData(dict):
    """Dict subclass — JSON serializable by default, attribute access via dot notation."""

    def __getattr__(self, name: str) -> Any:
        try:
            return self[name]
        except KeyError:
            raise AttributeError(name)

    def to_dict(self) -> dict:
        return dict(self)

    def to_json(self, **kwargs) -> str:
        return json.dumps(self, **kwargs)

    @classmethod
    def from_raw(
        cls,
        raw: RawFileData,
        down_url: str,
        dl_farm: str,
        dl_port: str | int,
        thumb_url: str,
        sid: str,
    ) -> FileData:
        ext = raw.extension2  # field 11, matches reference impl createStreamPath
        download_url = (
            f"{down_url}/{dl_farm}/{dl_port}"
            f"/{raw.file_id}{raw.id_suffix}{ext}"
            f"/{raw.filename}{ext}"
        )
        # format from reference impl createThumbnailUrl:
        # {thumbURL}{id[:3]}/pr-{id}.jpg/th-{filename}.jpg
        thumbnail_url = (
            f"{thumb_url}{raw.file_id[:3]}/pr-{raw.file_id}.jpg/th-{raw.filename}.jpg"
        )
        return cls(
            file_id=raw.file_id,
            id_suffix=raw.id_suffix,
            filename=raw.filename,
            extension=ext,
            subject=raw.subject,
            poster=raw.poster,
            post_date=raw.post_date,
            group=raw.group,
            size_str=raw.size_str,
            raw_size=raw.raw_size,
            runtime=raw.runtime,
            runtime_str=raw.runtime_str,
            video_codec=raw.video_codec,
            audio_codec=raw.audio_codec,
            width=raw.width,
            height=raw.height,
            fullres=raw.fullres,
            fps=raw.fps,
            bps=raw.bps,
            sample_rate=raw.sample_rate,
            audio_langs=raw.audio_langs,
            subtitle_langs=raw.subtitle_langs,
            passwd=raw.passwd,
            virus=raw.virus,
            ts=raw.ts,
            sig=raw.sig,
            download_url=download_url,
            thumbnail_url=thumbnail_url,
        )


@dataclass
class EasynewsSearchResponse:
    sid: str
    results: int
    per_page: str
    num_pages: int
    dl_farm: str
    dl_port: str | int
    base_url: str
    down_url: str
    thumb_url: str
    page: int
    data: list[FileData]
    returned: int
    unfiltered_results: int
    hidden: int
    classic_thumbs: int | str
    hthm: int
    h_info: int
    st: str
    s_s: str
    stemmed: str
    large_thumb: int | str
    large_thumb_size: list | str
    groups: list[dict]
    fields: dict
    gs_columns: list

    def to_dict(self) -> dict:
        return dataclasses.asdict(self)

    def to_json(self, **kwargs) -> str:
        return json.dumps(self.to_dict(), cls=EasynewsJSONEncoder, **kwargs)

    @classmethod
    def from_dict(cls, d: dict) -> EasynewsSearchResponse:
        sid = d.get("sid", "")
        down_url = d.get("downURL", "")
        dl_farm = d.get("dlFarm", "")
        dl_port = d.get("dlPort", "")
        thumb_url = d.get("thumbURL", "")
        raw_data = d.get("data") or []
        files = [
            FileData.from_raw(
                RawFileData.from_dict(item),
                down_url, dl_farm, dl_port, thumb_url, sid,
            )
            for item in raw_data
        ]
        return cls(
            sid=sid,
            results=d.get("results", 0),
            per_page=d.get("perPage", ""),
            num_pages=d.get("numPages", 0),
            dl_farm=dl_farm,
            dl_port=dl_port,
            base_url=d.get("baseURL", ""),
            down_url=down_url,
            thumb_url=thumb_url,
            page=d.get("page", 1),
            data=files,
            returned=d.get("returned", 0),
            unfiltered_results=d.get("unfilteredResults", 0),
            hidden=d.get("hidden", 0),
            classic_thumbs=d.get("classicThumbs", 0),
            hthm=d.get("hthm", 0),
            h_info=d.get("hInfo", 0),
            st=d.get("st", ""),
            s_s=d.get("sS", ""),
            stemmed=d.get("stemmed", ""),
            large_thumb=d.get("largeThumb", 0),
            large_thumb_size=d.get("largeThumbSize", []),
            groups=d.get("groups") or [],
            fields=d.get("fields") or {},
            gs_columns=d.get("gsColumns") or [],
        )


class EasynewsClient:
    BASE_URL = "https://members.easynews.com"
    TIMEOUT = 20
    DEFAULT_EXTENSIONS = "m4v,3gp,mov,divx,xvid,wmv,avi,mpg,mpeg,mp4,mkv,avc,flv,webm"

    def __init__(self, username: str, password: str) -> None:
        token = base64.b64encode(f"{username}:{password}".encode()).decode()
        self._auth_header = f"Basic {token}"

    def _build_params(
        self,
        query: str,
        page_nr: int,
        max_results: int,
        sort1: str,
        sort1_dir: str,
        sort2: str,
        sort2_dir: str,
        sort3: str,
        sort3_dir: str,
    ) -> str:
        params = [
            ("st", "adv"),
            ("sb", "1"),
            ("fex", self.DEFAULT_EXTENSIONS),
            ("fty[]", "VIDEO"),
            ("spamf", "1"),
            ("u", "1"),
            ("gx", "1"),
            ("pno", str(page_nr)),
            ("sS", "3"),
            ("s1", sort1),
            ("s1d", sort1_dir),
            ("s2", sort2),
            ("s2d", sort2_dir),
            ("s3", sort3),
            ("s3d", sort3_dir),
            ("pby", str(max_results)),
            ("safeO", "0"),
            ("gps", query),
        ]
        return urllib.parse.urlencode(params)

    def _get(self, query_string: str) -> dict:
        url = f"{self.BASE_URL}/2.0/search/solr-search/advanced?{query_string}"
        print(f"Requesting URL: {url}")
        req = urllib.request.Request(url, headers={"Authorization": self._auth_header})
        with urllib.request.urlopen(req, timeout=self.TIMEOUT) as resp:
            if resp.status >= 400:
                raise urllib.error.HTTPError(url, resp.status, resp.reason, {}, None)
            return json.loads(resp.read().decode())

    def resolve_url(self, download_url: str) -> str:
        """Follow EasyNews redirects and return the final CDN URL."""
        req = urllib.request.Request(
            download_url,
            headers={
                "Authorization": self._auth_header,
                "Range": "bytes=0-0",
            },
        )
        with urllib.request.urlopen(req, timeout=self.TIMEOUT) as resp:
            return resp.geturl()

    def _search_page(
        self,
        query: str,
        page_nr: int,
        max_results: int,
        sort1: str,
        sort1_dir: str,
        sort2: str,
        sort2_dir: str,
        sort3: str,
        sort3_dir: str,
    ) -> EasynewsSearchResponse:
        qs = self._build_params(
            query, page_nr, max_results, sort1, sort1_dir, sort2, sort2_dir, sort3, sort3_dir
        )
        return EasynewsSearchResponse.from_dict(self._get(qs))

    def search(
        self,
        query: str,
        page_nr: int = 1,
        max_results: int = 1000,
        sort1: str = "dsize",
        sort1_dir: str = "-",
        sort2: str = "relevance",
        sort2_dir: str = "-",
        sort3: str = "dtime",
        sort3_dir: str = "-",
    ) -> list[FileData]:
        return self._search_page(
            query, page_nr, max_results, sort1, sort1_dir, sort2, sort2_dir, sort3, sort3_dir
        ).data

    def search_all(
        self,
        query: str,
        max_results: int = 1000,
        sort1: str = "dsize",
        sort1_dir: str = "-",
        sort2: str = "relevance",
        sort2_dir: str = "-",
        sort3: str = "dtime",
        sort3_dir: str = "-",
    ) -> list[FileData]:
        accumulated: list[FileData] = []
        prev_first_id: str | None = None
        page = 1

        while True:
            resp = self._search_page(
                query, page, max_results, sort1, sort1_dir, sort2, sort2_dir, sort3, sort3_dir
            )
            if not resp.data:
                break
            first_id = resp.data[0].file_id
            if first_id == prev_first_id:
                break
            prev_first_id = first_id
            accumulated.extend(resp.data)
            page += 1

        return accumulated


__all__ = ["EasynewsClient", "EasynewsSearchResponse", "FileData", "RawFileData", "EasynewsJSONEncoder"]
