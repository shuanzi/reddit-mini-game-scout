from __future__ import annotations

import argparse
import json
import logging
import sys
import traceback
from pathlib import Path
from typing import Any

from .config import (
    ConfigError,
    env_from_cfg,
    get_cfg,
    load_config,
    resolve_path,
    validate_for_feishu_publish,
    validate_for_live_reddit,
)
from .feishu_client import FeishuClient
from .filters import dedupe_posts, filter_posts
from .models import Candidate, RedditPost
from .reddit_client import RedditClient
from .renderer import render_group_message, render_markdown_report, report_title
from .sample_data import load_sample_posts
from .scoring import score_posts, suppress_duplicates_for_hourly
from .state import StateStore
from .utils import ensure_dir, setup_logging, utc_now_ts, write_json

log = logging.getLogger(__name__)


def build_reddit_client(cfg: dict[str, Any]) -> RedditClient:
    return RedditClient(
        client_id=env_from_cfg(cfg, "reddit.client_id_env", required=True),
        client_secret=env_from_cfg(cfg, "reddit.client_secret_env", required=True),
        refresh_token=env_from_cfg(cfg, "reddit.refresh_token_env", required=True),
        user_agent=str(get_cfg(cfg, "reddit.user_agent", "")),
        timeout_seconds=int(get_cfg(cfg, "run.request_timeout_seconds", 20)),
        max_retry_sleep_seconds=int(get_cfg(cfg, "run.max_retry_sleep_seconds", 90)),
    )


def build_feishu_client(cfg: dict[str, Any]) -> FeishuClient:
    return FeishuClient(
        app_id=env_from_cfg(cfg, "feishu.app_id_env", required=True),
        app_secret=env_from_cfg(cfg, "feishu.app_secret_env", required=True),
        base_url=str(get_cfg(cfg, "feishu.base_url", "https://open.feishu.cn")),
        tenant_domain=str(get_cfg(cfg, "feishu.tenant_domain", "")),
        doc_url_template=str(get_cfg(cfg, "feishu.doc_url_template", "https://{tenant_domain}/docx/{document_id}")),
        webhook_url=env_from_cfg(cfg, "feishu.webhook_url_env", required=bool(get_cfg(cfg, "feishu.webhook_required", True))),
        webhook_secret=env_from_cfg(cfg, "feishu.webhook_secret_env", required=False),
        timeout_seconds=int(get_cfg(cfg, "run.request_timeout_seconds", 20)),
    )


def collect_live_posts(cfg: dict[str, Any], mode: str) -> tuple[list[RedditPost], dict[str, Any]]:
    client = build_reddit_client(cfg)
    subreddits = list(get_cfg(cfg, "reddit.subreddits", []) or [])
    queries = list(get_cfg(cfg, "reddit.queries", []) or [])
    posts: list[RedditPost] = []
    time_filter = "day" if mode == "hourly" else "week"
    per_sub = int(get_cfg(cfg, "run.max_posts_per_subreddit", 50))
    per_query = int(get_cfg(cfg, "run.max_search_results_per_query", 25))

    for subreddit in subreddits:
        log.info("Scanning r/%s /new", subreddit)
        posts.extend(client.list_new(subreddit, limit=per_sub))
        if mode == "daily":
            posts.extend(client.list_hot(subreddit, limit=min(per_sub, 50)))
            posts.extend(client.list_rising(subreddit, limit=min(per_sub, 25)))
        for query in queries:
            log.debug("Searching r/%s query=%s", subreddit, query)
            posts.extend(client.search_subreddit(subreddit=subreddit, query=query, sort="new", time_filter=time_filter, limit=per_query))
            posts.extend(client.search_subreddit(subreddit=subreddit, query=query, sort="comments", time_filter=time_filter, limit=per_query))
    return posts, client.rate_limit


def attach_comments_for_top(cfg: dict[str, Any], posts: list[RedditPost], prior_map: dict[str, Any], mode: str) -> tuple[list[RedditPost], dict[str, Any]]:
    # Score once without comments, then fetch comments for the strongest candidates only.
    prelim = score_posts(posts, prior_map=prior_map, cfg=cfg)
    max_threads = int(get_cfg(cfg, "run.max_comment_threads", 20))
    top = prelim[:max_threads]
    by_name = {p.fullname: p for p in posts}
    if not top:
        return posts, {}
    client = build_reddit_client(cfg)
    for cand in top:
        post = by_name.get(cand.post.fullname)
        if not post:
            continue
        try:
            post.comments = client.get_comments(
                subreddit=post.subreddit,
                article_id=post.id,
                limit=int(get_cfg(cfg, "run.comment_limit", 20)),
                depth=int(get_cfg(cfg, "run.comment_depth", 2)),
                sort="top",
            )
        except Exception as exc:  # Keep the run alive; comments are optional enrichment.
            log.warning("Failed to fetch comments for %s: %s", post.fullname, exc)
    return posts, client.rate_limit


def select_report_candidates(candidates: list[Candidate], cfg: dict[str, Any], mode: str) -> list[Candidate]:
    threshold = float(get_cfg(cfg, "run.min_final_score_to_report", 65))
    selected = [c for c in candidates if c.final_score >= threshold]
    if mode == "hourly":
        selected = suppress_duplicates_for_hourly(selected, cfg)
    max_report = int(get_cfg(cfg, "run.max_report_candidates", 12))
    return selected[:max_report]


def write_local_report(
    *,
    cfg: dict[str, Any],
    run_id: str,
    markdown: str,
    candidates: list[Candidate],
    dry_run: bool,
) -> tuple[Path, Path]:
    reports_dir = resolve_path(cfg, get_cfg(cfg, "run.reports_dir", "./reports"), "./reports")
    ensure_dir(reports_dir)
    suffix = "dry_run" if dry_run else "run"
    md_path = reports_dir / f"{run_id}_{suffix}.md"
    json_path = reports_dir / f"{run_id}_{suffix}.json"
    md_path.write_text(markdown, encoding="utf-8")
    write_json(json_path, [c.to_summary_dict() for c in candidates])
    return md_path, json_path


def run(args: argparse.Namespace) -> int:
    cfg = load_config(args.config)
    setup_logging(str(get_cfg(cfg, "run.log_level", "INFO")))
    started = utc_now_ts()

    if not args.offline_sample:
        validate_for_live_reddit(cfg)
    publish_enabled = not args.dry_run and not args.skip_feishu
    if publish_enabled:
        validate_for_feishu_publish(cfg)

    db_path = resolve_path(cfg, get_cfg(cfg, "state.path", "./state.sqlite"), "./state.sqlite")
    store = StateStore(db_path)
    run_id = args.run_id or store.start_run(args.mode)
    doc_url: str | None = None
    candidates: list[Candidate] = []
    report_candidates: list[Candidate] = []
    scanned_posts = 0
    rate_limit: dict[str, Any] = {}
    try:
        if args.offline_sample:
            posts = load_sample_posts(args.sample_path)
            rate_limit = {"offline_sample": True}
        else:
            posts, rate_limit = collect_live_posts(cfg, args.mode)

        posts = dedupe_posts(posts)
        window = int(get_cfg(cfg, "run.hourly_window_hours" if args.mode == "hourly" else "run.daily_window_hours", 24))
        posts = filter_posts(
            posts,
            window_hours=window,
            exclude_keywords=list(get_cfg(cfg, "reddit.exclude_keywords", []) or []),
            game_signal_keywords=list(get_cfg(cfg, "reddit.game_signal_keywords", []) or []),
        )
        scanned_posts = len(posts)
        prior_map = store.get_seen_map(p.fullname for p in posts)

        if not args.offline_sample:
            posts, rate_limit2 = attach_comments_for_top(cfg, posts, prior_map, args.mode)
            if rate_limit2:
                rate_limit = rate_limit2

        candidates = score_posts(posts, prior_map=prior_map, cfg=cfg)
        report_candidates = select_report_candidates(candidates, cfg, args.mode)
        finished = utc_now_ts()

        should_publish = publish_enabled and (
            bool(report_candidates)
            or args.mode == "daily"
            or not bool(get_cfg(cfg, "run.hourly_notify_only_when_candidates", True))
        )

        markdown = render_markdown_report(
            candidates=report_candidates,
            mode=args.mode,
            cfg=cfg,
            scanned_posts=scanned_posts,
            started_at_utc=started,
            finished_at_utc=finished,
            rate_limit=rate_limit,
        )
        md_path, json_path = write_local_report(
            cfg=cfg,
            run_id=run_id,
            markdown=markdown,
            candidates=report_candidates,
            dry_run=args.dry_run,
        )
        log.info("Local report written: %s", md_path)

        reported_names: set[str] = set()
        if should_publish:
            feishu = build_feishu_client(cfg)
            title = report_title(args.mode, cfg, finished)
            document_id, doc_url = feishu.create_doc(title=title, folder_token=str(get_cfg(cfg, "feishu.folder_token", "")))
            block_id = document_id if str(get_cfg(cfg, "feishu.root_block_id_strategy", "document_id")) == "document_id" else None
            feishu.append_text_blocks(document_id=document_id, markdown_text=markdown, block_id=block_id)
            feishu.send_group_webhook(render_group_message(candidates=report_candidates, doc_url=doc_url, mode=args.mode))
            reported_names = {c.post.fullname for c in report_candidates}
            log.info("Feishu report published: %s", doc_url)
        elif publish_enabled:
            log.info("No Feishu publish needed for this run")

        if not args.dry_run:
            # Store light metrics only. Does not persist title/body/comments/author.
            store.upsert_candidates(candidates[: max(50, len(report_candidates))], reported_fullnames=reported_names, doc_url=doc_url)
            store.cleanup(int(get_cfg(cfg, "state.ttl_days", 14)), int(get_cfg(cfg, "state.runs_ttl_days", 30)))
            store.finish_run(
                run_id,
                candidate_count=len(candidates),
                reported_count=len(report_candidates),
                status="success",
                doc_url=doc_url,
            )
        else:
            store.finish_run(
                run_id,
                candidate_count=len(candidates),
                reported_count=len(report_candidates),
                status="dry_run",
                doc_url=str(md_path),
            )

        print(json.dumps({
            "ok": True,
            "run_id": run_id,
            "mode": args.mode,
            "scanned_posts": scanned_posts,
            "candidate_count": len(candidates),
            "reported_count": len(report_candidates),
            "doc_url": doc_url,
            "local_report": str(md_path),
            "local_json": str(json_path),
            "rate_limit": rate_limit,
        }, ensure_ascii=False, indent=2))
        return 0
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        log.error("Run failed: %s", error)
        if args.debug:
            traceback.print_exc()
        try:
            store.finish_run(
                run_id,
                candidate_count=len(candidates),
                reported_count=len(report_candidates),
                status="failed",
                error=error,
                doc_url=doc_url,
            )
        except Exception:
            pass
        print(json.dumps({"ok": False, "run_id": run_id, "error": error}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2
    finally:
        store.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Scout hot Reddit mini-game ideas suitable for WeChat Mini Games")
    parser.add_argument("--mode", choices=["hourly", "daily"], default="hourly")
    parser.add_argument("--config", default="config.yaml")
    parser.add_argument("--dry-run", action="store_true", help="Do not publish to Feishu and do not mark items as reported")
    parser.add_argument("--skip-feishu", action="store_true", help="Run live Reddit collection but skip Feishu publishing")
    parser.add_argument("--offline-sample", action="store_true", help="Use fixtures/sample_reddit_posts.json and do not call Reddit")
    parser.add_argument("--sample-path", default=None)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()
    try:
        raise SystemExit(run(args))
    except ConfigError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
