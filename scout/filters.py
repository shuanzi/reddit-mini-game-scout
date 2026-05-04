from __future__ import annotations

from .models import RedditPost
from .utils import contains_any, normalize_text, utc_now_ts


def dedupe_posts(posts: list[RedditPost]) -> list[RedditPost]:
    seen: dict[str, RedditPost] = {}
    for post in posts:
        if post.fullname not in seen:
            seen[post.fullname] = post
        else:
            existing = seen[post.fullname]
            existing.matched_queries = sorted(set(existing.matched_queries + post.matched_queries))
    return list(seen.values())


def filter_posts(
    posts: list[RedditPost],
    *,
    window_hours: int,
    exclude_keywords: list[str],
    game_signal_keywords: list[str],
) -> list[RedditPost]:
    now = utc_now_ts()
    cutoff = now - int(window_hours) * 3600
    out: list[RedditPost] = []
    for post in posts:
        if post.created_utc and post.created_utc < cutoff:
            continue
        if post.over_18 or post.stickied:
            continue
        text = f"{post.title}\n{post.selftext}\n{post.url}\n{post.domain}"
        if contains_any(text, exclude_keywords):
            continue
        # Keep all posts from strongly relevant communities, otherwise require a game signal.
        subreddit = normalize_text(post.subreddit)
        strongly_relevant = subreddit in {
            "playmygame",
            "indiegames",
            "webgames",
            "incremental_games",
            "iosgaming",
            "androidgaming",
        }
        if not strongly_relevant and not contains_any(text, game_signal_keywords):
            continue
        out.append(post)
    return out
