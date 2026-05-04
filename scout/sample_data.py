from __future__ import annotations

from pathlib import Path

from .models import RedditPost
from .utils import read_json, utc_now_ts


def load_sample_posts(path: str | Path | None = None) -> list[RedditPost]:
    if path is None:
        path = Path(__file__).resolve().parent.parent / "fixtures" / "sample_reddit_posts.json"
    data = read_json(path)
    now = utc_now_ts()
    posts: list[RedditPost] = []
    for item in data:
        offset = int(item.get("created_utc_offset_hours", -1))
        posts.append(
            RedditPost(
                fullname=item["fullname"],
                id=item["id"],
                subreddit=item["subreddit"],
                title=item["title"],
                selftext=item.get("selftext", ""),
                url=item.get("url", ""),
                permalink=item.get("permalink", ""),
                created_utc=now + offset * 3600,
                score=int(item.get("score", 0)),
                num_comments=int(item.get("num_comments", 0)),
                over_18=bool(item.get("over_18", False)),
                stickied=bool(item.get("stickied", False)),
                is_self=bool(item.get("is_self", False)),
                domain=item.get("domain", ""),
                retrieved_at_utc=now,
                comments=list(item.get("comments", [])),
                matched_queries=["offline_sample"],
            )
        )
    return posts
