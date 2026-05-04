from __future__ import annotations

import logging
import time
from typing import Any

import requests

from .models import RedditPost
from .utils import utc_now_ts

log = logging.getLogger(__name__)


class RedditAPIError(RuntimeError):
    pass


class RedditClient:
    TOKEN_URL = "https://www.reddit.com/api/v1/access_token"
    API_BASE = "https://oauth.reddit.com"

    def __init__(
        self,
        *,
        client_id: str,
        client_secret: str,
        refresh_token: str,
        user_agent: str,
        timeout_seconds: int = 20,
        max_retry_sleep_seconds: int = 90,
    ):
        self.client_id = client_id
        self.client_secret = client_secret
        self.refresh_token = refresh_token
        self.user_agent = user_agent
        self.timeout_seconds = timeout_seconds
        self.max_retry_sleep_seconds = max_retry_sleep_seconds
        self.session = requests.Session()
        self.access_token: str | None = None
        self.access_token_expires_at = 0.0
        self.rate_limit: dict[str, Any] = {}

    def refresh_access_token(self) -> None:
        headers = {"User-Agent": self.user_agent}
        data = {"grant_type": "refresh_token", "refresh_token": self.refresh_token}
        resp = self.session.post(
            self.TOKEN_URL,
            auth=(self.client_id, self.client_secret),
            data=data,
            headers=headers,
            timeout=self.timeout_seconds,
        )
        if resp.status_code != 200:
            raise RedditAPIError(f"Reddit OAuth refresh failed: {resp.status_code} {resp.text[:500]}")
        payload = resp.json()
        token = payload.get("access_token")
        if not token:
            raise RedditAPIError(f"Reddit OAuth response has no access_token: {payload}")
        expires_in = int(payload.get("expires_in", 3600))
        self.access_token = token
        self.access_token_expires_at = time.time() + max(60, expires_in - 60)

    def _ensure_token(self) -> None:
        if not self.access_token or time.time() >= self.access_token_expires_at:
            self.refresh_access_token()

    def _capture_rate_headers(self, resp: requests.Response) -> None:
        headers = resp.headers
        latest: dict[str, Any] = {}
        for key in ["X-Ratelimit-Used", "X-Ratelimit-Remaining", "X-Ratelimit-Reset"]:
            if key in headers:
                latest[key] = headers.get(key)
        if latest:
            self.rate_limit = latest
            try:
                remaining = float(latest.get("X-Ratelimit-Remaining", "100"))
                reset = float(latest.get("X-Ratelimit-Reset", "0"))
                if remaining <= 2 and reset > 0:
                    sleep_for = min(reset + 1, self.max_retry_sleep_seconds)
                    log.warning("Reddit rate-limit low; sleeping %.1fs", sleep_for)
                    time.sleep(sleep_for)
            except ValueError:
                pass

    def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        self._ensure_token()
        params = dict(params or {})
        params.setdefault("raw_json", 1)
        url = f"{self.API_BASE}{path}"
        for attempt in range(4):
            headers = {"Authorization": f"Bearer {self.access_token}", "User-Agent": self.user_agent}
            resp = self.session.get(url, params=params, headers=headers, timeout=self.timeout_seconds)
            self._capture_rate_headers(resp)
            if resp.status_code == 401 and attempt == 0:
                self.refresh_access_token()
                continue
            if resp.status_code == 429:
                reset = resp.headers.get("X-Ratelimit-Reset")
                try:
                    sleep_for = float(reset) + 1 if reset else 10 * (attempt + 1)
                except ValueError:
                    sleep_for = 10 * (attempt + 1)
                sleep_for = min(sleep_for, self.max_retry_sleep_seconds)
                log.warning("Reddit 429; sleeping %.1fs", sleep_for)
                time.sleep(sleep_for)
                continue
            if 500 <= resp.status_code < 600:
                sleep_for = min(2 ** attempt, self.max_retry_sleep_seconds)
                time.sleep(sleep_for)
                continue
            if resp.status_code != 200:
                raise RedditAPIError(f"GET {path} failed: {resp.status_code} {resp.text[:500]}")
            return resp.json()
        raise RedditAPIError(f"GET {path} failed after retries")

    def list_new(self, subreddit: str, limit: int = 50) -> list[RedditPost]:
        payload = self._get(f"/r/{subreddit}/new", {"limit": min(int(limit), 100)})
        return self._parse_listing(payload, matched_query="/new")

    def list_hot(self, subreddit: str, limit: int = 50) -> list[RedditPost]:
        payload = self._get(f"/r/{subreddit}/hot", {"limit": min(int(limit), 100)})
        return self._parse_listing(payload, matched_query="/hot")

    def list_rising(self, subreddit: str, limit: int = 25) -> list[RedditPost]:
        payload = self._get(f"/r/{subreddit}/rising", {"limit": min(int(limit), 100)})
        return self._parse_listing(payload, matched_query="/rising")

    def search_subreddit(
        self,
        *,
        subreddit: str,
        query: str,
        sort: str = "new",
        time_filter: str = "day",
        limit: int = 25,
    ) -> list[RedditPost]:
        params = {
            "q": query,
            "restrict_sr": 1,
            "sort": sort,
            "t": time_filter,
            "limit": min(int(limit), 100),
        }
        payload = self._get(f"/r/{subreddit}/search", params)
        return self._parse_listing(payload, matched_query=f"search:{query}:{sort}:{time_filter}")

    def get_comments(
        self,
        *,
        subreddit: str,
        article_id: str,
        limit: int = 20,
        depth: int = 2,
        sort: str = "top",
    ) -> list[str]:
        payload = self._get(
            f"/r/{subreddit}/comments/{article_id}",
            {"limit": min(int(limit), 500), "depth": int(depth), "sort": sort},
        )
        comments: list[str] = []
        if isinstance(payload, list) and len(payload) >= 2:
            listing = payload[1]
            comments.extend(self._extract_comments(listing, max_depth=depth))
        return comments[:limit]

    def _parse_listing(self, payload: Any, matched_query: str) -> list[RedditPost]:
        children = ((payload or {}).get("data") or {}).get("children") or []
        posts: list[RedditPost] = []
        for child in children:
            if child.get("kind") != "t3":
                continue
            data = child.get("data") or {}
            post = RedditPost(
                fullname=data.get("name") or f"t3_{data.get('id', '')}",
                id=data.get("id") or "",
                subreddit=data.get("subreddit") or "",
                title=data.get("title") or "",
                selftext=data.get("selftext") or "",
                url=data.get("url") or "",
                permalink=data.get("permalink") or "",
                created_utc=int(data.get("created_utc") or 0),
                score=int(data.get("score") or 0),
                num_comments=int(data.get("num_comments") or 0),
                over_18=bool(data.get("over_18")),
                stickied=bool(data.get("stickied")),
                is_self=bool(data.get("is_self")),
                domain=data.get("domain") or "",
                retrieved_at_utc=utc_now_ts(),
                matched_queries=[matched_query],
            )
            if post.id and post.title:
                posts.append(post)
        return posts

    def _extract_comments(self, listing: Any, *, max_depth: int, depth: int = 0) -> list[str]:
        if depth > max_depth:
            return []
        children = ((listing or {}).get("data") or {}).get("children") or []
        out: list[str] = []
        for child in children:
            if child.get("kind") != "t1":
                continue
            data = child.get("data") or {}
            body = (data.get("body") or "").strip()
            if body and body not in {"[deleted]", "[removed]"}:
                out.append(body)
            replies = data.get("replies")
            if isinstance(replies, dict):
                out.extend(self._extract_comments(replies, max_depth=max_depth, depth=depth + 1))
        return out
