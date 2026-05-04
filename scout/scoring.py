from __future__ import annotations

import math
import re
from typing import Any

from .config import get_cfg
from .models import Candidate, RedditPost, SeenPostState
from .utils import clamp, contains_any, normalize_text, truncate, utc_now_ts


def extract_candidate_name(title: str) -> str:
    cleaned = re.sub(r"\[[^\]]+\]", "", title).strip()
    cleaned = re.sub(r"^(i made|i built|looking for feedback for|feedback wanted:?|demo out:?|play my|check out)\s+", "", cleaned, flags=re.I).strip()
    quoted = re.findall(r"[\"“”']([^\"“”']{2,60})[\"“”']", cleaned)
    if quoted:
        return truncate(quoted[0], 80)
    # Prefer text before common separators when it looks like a game title.
    for sep in [" - ", " — ", " | ", ": "]:
        if sep in cleaned:
            head = cleaned.split(sep, 1)[0].strip()
            if 2 <= len(head) <= 80:
                return head
    return truncate(cleaned, 96)


def _text_for_scoring(post: RedditPost) -> str:
    comments = "\n".join(post.comments[:8])
    return f"{post.title}\n{post.selftext}\n{post.url}\n{post.domain}\n{comments}"


def _comment_velocity(post: RedditPost, prior: SeenPostState | None, now: int) -> float:
    if prior and prior.last_seen_utc and now > prior.last_seen_utc:
        hours = max((now - prior.last_seen_utc) / 3600.0, 0.1)
        return max(0.0, (post.num_comments - prior.last_num_comments) / hours)
    age_hours = max((now - (post.created_utc or now)) / 3600.0, 1.0)
    return max(0.0, post.num_comments / age_hours)


def _reddit_hot_score(post: RedditPost, velocity: float) -> float:
    raw = math.log1p(max(post.score, 0)) * 18 + math.log1p(max(post.num_comments, 0)) * 25
    raw += min(20, velocity * 5)
    return clamp(raw)


def _freshness_score(post: RedditPost, now: int) -> float:
    if not post.created_utc:
        return 40.0
    age_hours = (now - post.created_utc) / 3600.0
    if age_hours <= 24:
        return 100.0
    if age_hours <= 72:
        return 80.0
    if age_hours <= 168:
        return 60.0
    if age_hours <= 336:
        return 35.0
    return 10.0


def _portability_score(cfg: dict[str, Any], text: str, post: RedditPost) -> tuple[float, list[str], list[str], list[str]]:
    score = 50.0
    reasons: list[str] = []
    risks: list[str] = []
    matched_terms: list[str] = []

    positive = get_cfg(cfg, "scoring.portability_positive", {}) or {}
    for name, rule in positive.items():
        terms = list(rule.get("terms", []))
        matched = contains_any(text, terms)
        if matched:
            weight = float(rule.get("weight", 0))
            score += weight
            matched_terms.extend(matched)
            reasons.append(_positive_reason(name, matched, weight))

    negative = get_cfg(cfg, "scoring.portability_negative", {}) or {}
    for name, rule in negative.items():
        terms = list(rule.get("terms", []))
        matched = contains_any(text, terms)
        if matched:
            weight = float(rule.get("weight", 0))
            score -= weight
            matched_terms.extend(matched)
            risks.append(_negative_reason(name, matched, weight))

    if post.over_18:
        score -= 30
        risks.append("NSFW/成人内容标记，微信小游戏审核风险高。")
    if "youtube.com" in post.domain or "youtu.be" in post.domain:
        score -= 8
        risks.append("来源更像视频/预告片，需确认是否有可玩 demo。")
    if any(domain in (post.domain or "") for domain in ["steampowered.com", "store.steampowered.com"]):
        score -= 12
        risks.append("Steam 链接优先，需确认是否有 Web/移动端可玩版本。")

    return clamp(score), reasons, risks, sorted(set(matched_terms), key=str.lower)


def _positive_reason(name: str, matched: list[str], weight: float) -> str:
    mapping = {
        "browser_web": "出现 Web/浏览器/无需下载信号，迁移到小游戏运行环境的技术风险较低。",
        "mobile_touch": "出现移动端/触控信号，交互更接近微信小游戏。",
        "light_2d_short_loop": "玩法关键词偏轻量 2D/益智/增量/休闲，适合短局体验。",
        "short_session": "出现短局/回合/日常循环信号，适合小游戏高频使用。",
        "simple_resources": "出现简单资源/原型/文本化信号，包体和美术迁移压力较低。",
    }
    return f"{mapping.get(name, '适配信号明确')} 匹配：{', '.join(matched[:5])}。"


def _negative_reason(name: str, matched: list[str], weight: float) -> str:
    mapping = {
        "pc_or_client_only": "出现 PC/客户端/Steam-only 信号，小游戏迁移成本或不确定性高。",
        "heavy_3d": "出现重 3D/高规格渲染信号，包体和性能风险较高。",
        "real_time_multiplayer": "出现强实时多人信号，后端同步、反作弊和延迟成本较高。",
        "compliance_risk": "出现成人、赌博、crypto/NFT 等审核风险信号。",
        "ip_risk": "出现知名 IP/克隆信号，版权或合规风险较高。",
    }
    return f"{mapping.get(name, '风险信号')} 匹配：{', '.join(matched[:5])}。"


def _novelty_score(cfg: dict[str, Any], text: str) -> tuple[float, list[str]]:
    positive_terms = list(get_cfg(cfg, "scoring.novelty_positive_terms", []) or [])
    matched = contains_any(text, positive_terms)
    base = 55 + min(35, len(matched) * 8)
    if "clone" in normalize_text(text):
        base -= 15
    return clamp(base), matched


def score_posts(
    posts: list[RedditPost],
    *,
    prior_map: dict[str, SeenPostState],
    cfg: dict[str, Any],
) -> list[Candidate]:
    now = utc_now_ts()
    candidates: list[Candidate] = []
    a_threshold = float(get_cfg(cfg, "run.min_final_score_for_a_class", 80))
    for post in posts:
        prior = prior_map.get(post.fullname)
        text = _text_for_scoring(post)
        velocity = _comment_velocity(post, prior, now)
        reddit_score = _reddit_hot_score(post, velocity)
        freshness = _freshness_score(post, now)
        portability, reasons, risks, matched_terms = _portability_score(cfg, text, post)
        novelty, novelty_terms = _novelty_score(cfg, text)
        matched_terms = sorted(set(matched_terms + novelty_terms), key=str.lower)
        final = 0.35 * reddit_score + 0.20 * freshness + 0.35 * portability + 0.10 * novelty
        label = "A" if final >= a_threshold else "B" if final >= float(get_cfg(cfg, "run.min_final_score_to_report", 65)) else "C"
        evidence = [
            f"Reddit score={post.score}, comments={post.num_comments}, comment_velocity≈{velocity:.2f}/h",
            f"来源 r/{post.subreddit}; 命中来源：{', '.join(post.matched_queries[:4])}",
        ]
        if post.url and post.url != post.reddit_url:
            evidence.append(f"外链域名：{post.domain or post.url}")
        candidates.append(
            Candidate(
                post=post,
                candidate_name=extract_candidate_name(post.title),
                class_label=label,
                final_score=clamp(final),
                reddit_hot_score=reddit_score,
                freshness_score=freshness,
                wechat_portability_score=portability,
                novelty_score=novelty,
                comment_velocity=velocity,
                reasons=reasons[:6],
                risks=risks[:6],
                matched_terms=matched_terms[:12],
                evidence=evidence,
                prior=prior,
            )
        )
    candidates.sort(key=lambda c: (c.final_score, c.post.num_comments, c.post.score), reverse=True)
    return candidates


def suppress_duplicates_for_hourly(candidates: list[Candidate], cfg: dict[str, Any]) -> list[Candidate]:
    now = utc_now_ts()
    suppress_hours = int(get_cfg(cfg, "run.suppress_duplicate_report_hours", 36))
    resurface_delta = float(get_cfg(cfg, "run.resurface_score_delta", 12))
    out: list[Candidate] = []
    for cand in candidates:
        prior = cand.prior
        if not prior or not prior.last_reported_utc:
            out.append(cand)
            continue
        hours_since_reported = (now - prior.last_reported_utc) / 3600.0
        prior_score = prior.last_final_score or 0
        if hours_since_reported >= suppress_hours or cand.final_score - prior_score >= resurface_delta:
            out.append(cand)
    return out
