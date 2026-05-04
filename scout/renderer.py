from __future__ import annotations

from collections import defaultdict
from typing import Any

from .config import get_cfg
from .models import Candidate
from .utils import truncate, ts_to_local, utc_now_ts


def report_title(mode: str, cfg: dict[str, Any], now_utc: int | None = None) -> str:
    now_utc = now_utc or utc_now_ts()
    tz = get_cfg(cfg, "run.timezone", "Asia/Singapore")
    mode_cn = "快扫" if mode == "hourly" else "日报"
    return f"Reddit 小游戏机会雷达｜{mode_cn}｜{ts_to_local(now_utc, tz)}"


def render_markdown_report(
    *,
    candidates: list[Candidate],
    mode: str,
    cfg: dict[str, Any],
    scanned_posts: int,
    started_at_utc: int,
    finished_at_utc: int,
    rate_limit: dict[str, Any] | None = None,
) -> str:
    tz = get_cfg(cfg, "run.timezone", "Asia/Singapore")
    subreddits = ", ".join(get_cfg(cfg, "reddit.subreddits", []) or [])
    window_hours = int(get_cfg(cfg, "run.hourly_window_hours" if mode == "hourly" else "run.daily_window_hours", 24))
    a_count = sum(1 for c in candidates if c.class_label == "A")
    b_count = sum(1 for c in candidates if c.class_label == "B")

    lines: list[str] = []
    lines.append(f"# {report_title(mode, cfg, finished_at_utc)}")
    lines.append("")
    lines.append(f"- 运行时间：{ts_to_local(started_at_utc, tz)} - {ts_to_local(finished_at_utc, tz)}")
    lines.append(f"- 时间窗口：过去 {window_hours} 小时")
    lines.append(f"- 扫描社区：{subreddits}")
    lines.append(f"- 扫描帖子：{scanned_posts}")
    lines.append(f"- 入选候选：{len(candidates)}，A 类：{a_count}，B 类：{b_count}")
    if rate_limit:
        lines.append(f"- Reddit Rate Limit：{rate_limit}")
    lines.append("")

    if not candidates:
        lines.append("## 一句话结论")
        lines.append("本轮没有达到阈值的微信小游戏迁移候选。")
        return "\n".join(lines)

    top_names = "、".join(c.candidate_name for c in candidates[:3])
    lines.append("## 一句话结论")
    lines.append(f"本轮最值得人工评估的是：{top_names}。")
    lines.append("")

    grouped: dict[str, list[Candidate]] = defaultdict(list)
    for c in candidates:
        grouped[c.class_label].append(c)

    for label in ["A", "B", "C"]:
        if not grouped.get(label):
            continue
        section_name = "A 类候选：建议当天评估" if label == "A" else "B 类候选：进入观察列表" if label == "B" else "C 类候选：仅记录"
        lines.append(f"## {section_name}")
        lines.append("")
        for idx, cand in enumerate(grouped[label], 1):
            p = cand.post
            lines.append(f"### {idx}. {cand.candidate_name}")
            lines.append(f"- 来源：r/{p.subreddit}")
            lines.append(f"- 发布时间：{ts_to_local(p.created_utc, tz)}")
            lines.append(f"- Reddit 热度：score={p.score}, comments={p.num_comments}, comment_velocity≈{cand.comment_velocity:.2f}/h")
            lines.append(f"- 综合分：{cand.final_score:.1f}；热度 {cand.reddit_hot_score:.1f} / 新鲜度 {cand.freshness_score:.1f} / 微信适配 {cand.wechat_portability_score:.1f} / 新颖度 {cand.novelty_score:.1f}")
            lines.append(f"- 原帖标题：{truncate(p.title, 180)}")
            if cand.matched_terms:
                lines.append(f"- 命中关键词：{', '.join(cand.matched_terms[:10])}")
            if cand.reasons:
                lines.append("- 推荐理由：")
                for reason in cand.reasons[:4]:
                    lines.append(f"  - {reason}")
            if cand.risks:
                lines.append("- 迁移/合规风险：")
                for risk in cand.risks[:4]:
                    lines.append(f"  - {risk}")
            else:
                lines.append("- 迁移/合规风险：暂未发现明显高风险信号，仍需人工确认玩法授权、资源体积和审核边界。")
            if cand.evidence:
                lines.append("- 证据摘要：")
                for item in cand.evidence[:3]:
                    lines.append(f"  - {item}")
            lines.append(f"- Reddit 链接：{p.reddit_url}")
            if p.url and p.url != p.reddit_url:
                lines.append(f"- 外链：{p.url}")
            lines.append("")

    lines.append("## 本轮过滤原则")
    lines.append("- 排除 PC-only、Steam-only、trailer-only、asset pack、NSFW、赌博、crypto/NFT 等信号。")
    lines.append("- 不保存作者名、用户 ID、评论正文等用户画像信息；本地 SQLite 仅保存 Reddit fullname、分数、评论数、上次推送时间和飞书链接。")
    lines.append("- 本报告是机会发现列表，不代表可直接复刻；进入立项前仍需确认原创性、授权、包体、微信小游戏审核和商业化风险。")
    return "\n".join(lines)


def render_group_message(*, candidates: list[Candidate], doc_url: str, mode: str) -> str:
    mode_cn = "快扫" if mode == "hourly" else "日报"
    a_count = sum(1 for c in candidates if c.class_label == "A")
    b_count = sum(1 for c in candidates if c.class_label == "B")
    lines = [f"【Reddit 小游戏机会雷达｜{mode_cn}】", f"本轮发现 A 类 {a_count} 个，B 类 {b_count} 个。"]
    if candidates:
        lines.append("")
        lines.append("Top 候选：")
        for idx, cand in enumerate(candidates[:5], 1):
            lines.append(f"{idx}. {cand.candidate_name}｜{cand.class_label}｜{cand.final_score:.1f}｜r/{cand.post.subreddit}")
    lines.append("")
    lines.append(f"文档：{doc_url}")
    return "\n".join(lines)
