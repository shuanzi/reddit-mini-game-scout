from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class RedditPost:
    fullname: str
    id: str
    subreddit: str
    title: str
    selftext: str = ""
    url: str = ""
    permalink: str = ""
    created_utc: int = 0
    score: int = 0
    num_comments: int = 0
    over_18: bool = False
    stickied: bool = False
    is_self: bool = False
    domain: str = ""
    retrieved_at_utc: int = 0
    comments: list[str] = field(default_factory=list)
    matched_queries: list[str] = field(default_factory=list)

    @property
    def reddit_url(self) -> str:
        if self.permalink.startswith("http"):
            return self.permalink
        if self.permalink:
            return f"https://www.reddit.com{self.permalink}"
        return ""


@dataclass(slots=True)
class SeenPostState:
    reddit_fullname: str
    subreddit: str
    first_seen_utc: int
    last_seen_utc: int
    last_score: int
    last_num_comments: int
    last_reported_utc: int | None
    last_final_score: float | None
    feishu_doc_url: str | None


@dataclass(slots=True)
class Candidate:
    post: RedditPost
    candidate_name: str
    class_label: str
    final_score: float
    reddit_hot_score: float
    freshness_score: float
    wechat_portability_score: float
    novelty_score: float
    comment_velocity: float
    reasons: list[str] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
    matched_terms: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    prior: SeenPostState | None = None

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "fullname": self.post.fullname,
            "id": self.post.id,
            "subreddit": self.post.subreddit,
            "title": self.post.title,
            "candidate_name": self.candidate_name,
            "class_label": self.class_label,
            "final_score": round(self.final_score, 2),
            "reddit_hot_score": round(self.reddit_hot_score, 2),
            "freshness_score": round(self.freshness_score, 2),
            "wechat_portability_score": round(self.wechat_portability_score, 2),
            "novelty_score": round(self.novelty_score, 2),
            "comment_velocity": round(self.comment_velocity, 2),
            "score": self.post.score,
            "num_comments": self.post.num_comments,
            "created_utc": self.post.created_utc,
            "url": self.post.url,
            "reddit_url": self.post.reddit_url,
            "reasons": self.reasons,
            "risks": self.risks,
            "matched_terms": self.matched_terms,
            "evidence": self.evidence,
        }


@dataclass(slots=True)
class RunOutput:
    run_id: str
    mode: str
    started_at_utc: int
    finished_at_utc: int | None
    scanned_posts: int
    candidate_count: int
    reported_count: int
    doc_url: str | None
    status: str
    rate_limit: dict[str, Any] = field(default_factory=dict)
