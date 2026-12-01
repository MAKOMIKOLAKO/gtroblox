"""Content-addressed, atomic HTTP cache with explicit offline behavior."""
from __future__ import annotations

import hashlib
import json
import logging
import os
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request

log = logging.getLogger(__name__)


class AcquisitionError(RuntimeError):
    pass


class HttpCache:
    def __init__(self, root: Path, offline: bool = False, user_agent: str | None = None):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.offline = offline
        self.user_agent = user_agent or os.getenv("CAMPUS_USER_AGENT", "CampusToRoblox/0.1 (local research prototype)")
        self.last: dict[str, float] = {}
        self.hits = self.misses = 0

    @staticmethod
    def key(url: str, data: bytes | None = None) -> str:
        return hashlib.sha256(url.encode() + b"\0" + (data or b"")).hexdigest()

    def get(self, url: str, data: bytes | None = None, timeout: int = 90) -> bytes:
        key = self.key(url, data)
        path = self.root / (key + ".bin")
        if path.exists():
            self.hits += 1
            return path.read_bytes()
        if self.offline:
            raise AcquisitionError(f"Offline cache miss: {url.split('?')[0]} ({key})")
        host = urllib.parse.urlparse(url).netloc
        interval = 1.1 if "nominatim" in host else 0.35
        for attempt in range(3):
            time.sleep(max(0, self.last.get(host, 0) + interval - time.monotonic()))
            self.last[host] = time.monotonic()
            try:
                req = urllib.request.Request(url, data=data, headers={"User-Agent": self.user_agent})
                with urllib.request.urlopen(req, timeout=timeout) as response:
                    payload = response.read(60_000_001)
                    if len(payload) > 60_000_000:
                        raise AcquisitionError("Response exceeds 60 MB safety limit; use a smaller campus radius")
                    content_type = response.headers.get("Content-Type", "")
                tmp = path.with_suffix(".tmp")
                tmp.write_bytes(payload)
                tmp.replace(path)
                self.root.joinpath(key + ".json").write_text(json.dumps({
                    "url": url, "method": "POST" if data else "GET", "downloaded_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "sha256": hashlib.sha256(payload).hexdigest(), "content_type": content_type,
                }, indent=2), encoding="utf-8")
                self.misses += 1
                log.info("download", extra={"source": host, "bytes": len(payload)})
                return payload
            except (OSError, urllib.error.URLError) as exc:
                if isinstance(exc, urllib.error.HTTPError) and exc.code not in (429, 500, 502, 503, 504):
                    raise AcquisitionError(f"HTTP {exc.code}: {url.split('?')[0]}") from exc
                if attempt == 2:
                    raise AcquisitionError(f"Download failed: {url.split('?')[0]}: {exc}") from exc
                retry = exc.headers.get("Retry-After", "") if isinstance(exc, urllib.error.HTTPError) else ""
                time.sleep(min(float(retry), 45) if retry.isdigit() else 2 ** attempt * 2)
        raise AssertionError("unreachable")

    def json(self, url: str, params: dict | None = None, data: bytes | None = None, timeout: int = 90):
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        try:
            return json.loads(self.get(url, data, timeout))
        except (ValueError, UnicodeError) as exc:
            # Never persist an HTML proxy error as a valid JSON response.
            self.root.joinpath(self.key(url, data) + ".bin").unlink(missing_ok=True)
            raise AcquisitionError(f"Invalid JSON from {url.split('?')[0]}") from exc
