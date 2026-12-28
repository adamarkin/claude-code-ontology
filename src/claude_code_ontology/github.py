"""Minimal GitHub REST client (stdlib only) with rate-limit handling and a tree cache."""

from __future__ import annotations

import base64
import datetime as dt
import email.utils
import http.client
import json
import os
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = "https://api.github.com"

# Decoded JSON null is a successful read; None remains a fetch/decode failure.
JSON_NULL = object()


def find_token() -> str | None:
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if tok:
        return tok
    try:
        out = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=True, timeout=10)
        return out.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


class GitHub:
    def __init__(self, token: str | None = None, cache_dir: Path | None = None, log=print):
        self.token = token if token is not None else find_token()
        self.cache_dir = cache_dir
        self.log = log
        self.calls = 0
        self._last_search = 0.0

    def get(self, path: str, params: dict | None = None):
        url = path if path.startswith("http") else API + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "claude-code-ontology",
        }
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        for attempt in range(6):
            self.calls += 1
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=40) as resp:
                    return json.load(resp)
            except urllib.error.HTTPError as err:
                if err.code in (404, 409, 410, 451):
                    return None  # missing, empty or blocked repo
                if err.code == 403:
                    try:
                        body = err.read()
                    except (OSError, http.client.HTTPException, ValueError):
                        body = b""  # a dropped error body is retried like any other dropped connection
                    if b"access blocked" in body:
                        return None  # GitHub closed this repo: waiting does not help
                if err.code in (403, 429) and attempt < 5:
                    retry = err.headers.get("retry-after") or ""
                    reset = err.headers.get("x-ratelimit-reset")
                    wait = None
                    if retry.isdigit():
                        wait = int(retry)
                    elif retry:
                        try:
                            retry_at = email.utils.parsedate_to_datetime(retry)
                        except (TypeError, ValueError):
                            pass
                        else:
                            if retry_at.tzinfo is None:
                                retry_at = retry_at.replace(tzinfo=dt.UTC)
                            wait = max(0, int(retry_at.timestamp() - time.time()))
                    if wait is None and err.headers.get("x-ratelimit-remaining") == "0" and reset:
                        wait = max(1, int(reset) - int(time.time()) + 1)
                    if wait is None:
                        wait = 10 * (attempt + 1)
                    self.log(f"  rate limited ({err.code}), waiting {min(wait, 300)}s")
                    time.sleep(min(wait, 300))
                    continue
                if err.code >= 500 and attempt < 5:
                    time.sleep(2**attempt)
                    continue
                raise
            except (OSError, http.client.HTTPException, ValueError):  # no connection, or it dropped halfway through the reply
                if attempt < 5:
                    time.sleep(2**attempt)
                    continue
                raise
        return None

    def search_repos(self, query: str, max_results: int = 100) -> list[dict]:
        items: list[dict] = []
        page = 1
        while len(items) < max_results:
            per_page = min(100, max_results - len(items))
            wait = 2.1 - (time.time() - self._last_search)  # search API: 30 requests/minute
            if wait > 0:
                time.sleep(wait)
            self._last_search = time.time()
            params = {"q": query, "sort": "stars", "order": "desc", "per_page": per_page, "page": page}
            data = self.get("/search/repositories", params)
            for _ in range(2):  # GitHub's search ran out of time: some repos are missing from this answer
                if not (data or {}).get("incomplete_results"):
                    break
                time.sleep(5)
                self._last_search = time.time()
                again = self.get("/search/repositories", params)
                if len((again or {}).get("items", [])) >= len((data or {}).get("items", [])):
                    data = again
            if (data or {}).get("incomplete_results"):
                self.log(f"  warning: incomplete search results for {query!r}, page {page}")
            batch = (data or {}).get("items", [])
            items.extend(batch)
            if len(batch) < per_page or page >= 10:
                break
            page += 1
        return items[:max_results]

    def repo(self, full_name: str) -> dict | None:
        return self.get(f"/repos/{full_name}")

    def tree(self, full_name: str, branch: str, pushed_at: str = "") -> dict | None:
        cache = None
        if self.cache_dir:
            key = full_name.replace("/", "__") + "__" + "".join(c for c in pushed_at if c.isalnum())
            cache = self.cache_dir / "trees" / f"{key}.json"
            try:
                cached = json.loads(cache.read_text())
                if (
                    isinstance(cached, dict)
                    and isinstance(cached.get("paths"), list)
                    and all(isinstance(path, str) for path in cached["paths"])
                    and isinstance(cached.get("truncated", False), bool)
                ):
                    return cached
            except (OSError, ValueError):
                pass  # not cached yet, or a file cut off by an interrupted run
        data = self.get(f"/repos/{full_name}/git/trees/{urllib.parse.quote(branch, safe='')}", {"recursive": "1"})
        if data is None:
            return None
        result = {
            "paths": [t["path"] for t in data.get("tree", []) if t.get("type") == "blob"],
            "truncated": bool(data.get("truncated")),
        }
        if cache:
            cache.parent.mkdir(parents=True, exist_ok=True)
            tmp = cache.with_suffix(f".{os.getpid()}.tmp")
            tmp.write_text(json.dumps(result))
            os.replace(tmp, cache)
        return result

    def file_json(self, full_name: str, path: str):
        data = self.get(f"/repos/{full_name}/contents/{path}")
        if not data or data.get("encoding") != "base64":
            return None
        try:
            value = json.loads(base64.b64decode(data["content"]).decode("utf-8"))
            return JSON_NULL if value is None else value
        except (ValueError, RecursionError):
            return None
