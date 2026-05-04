from __future__ import annotations

import sqlite3
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Iterable

from .models import Candidate, SeenPostState
from .utils import ensure_dir, utc_now_ts

SCHEMA = """
CREATE TABLE IF NOT EXISTS seen_posts (
  reddit_fullname TEXT PRIMARY KEY,
  subreddit TEXT NOT NULL,
  first_seen_utc INTEGER NOT NULL,
  last_seen_utc INTEGER NOT NULL,
  last_score INTEGER NOT NULL DEFAULT 0,
  last_num_comments INTEGER NOT NULL DEFAULT 0,
  last_reported_utc INTEGER,
  last_final_score REAL,
  feishu_doc_url TEXT
);

CREATE TABLE IF NOT EXISTS runs (
  run_id TEXT PRIMARY KEY,
  started_at INTEGER NOT NULL,
  finished_at INTEGER,
  candidate_count INTEGER NOT NULL DEFAULT 0,
  reported_count INTEGER NOT NULL DEFAULT 0,
  status TEXT NOT NULL,
  error TEXT,
  doc_url TEXT
);

CREATE INDEX IF NOT EXISTS idx_seen_posts_last_seen ON seen_posts(last_seen_utc);
CREATE INDEX IF NOT EXISTS idx_seen_posts_last_reported ON seen_posts(last_reported_utc);
CREATE INDEX IF NOT EXISTS idx_runs_started_at ON runs(started_at);
"""


class StateStore:
    def __init__(self, path: str | Path):
        self.path = Path(path).expanduser().resolve()
        ensure_dir(self.path.parent)
        self.conn = sqlite3.connect(self.path)
        self.conn.row_factory = sqlite3.Row
        self.init()

    def init(self) -> None:
        self.conn.executescript(SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def start_run(self, mode: str) -> str:
        run_id = f"{mode}-{utc_now_ts()}-{uuid.uuid4().hex[:8]}"
        self.conn.execute(
            "INSERT INTO runs(run_id, started_at, status) VALUES (?, ?, ?)",
            (run_id, utc_now_ts(), "running"),
        )
        self.conn.commit()
        return run_id

    def finish_run(
        self,
        run_id: str,
        *,
        candidate_count: int,
        reported_count: int,
        status: str,
        error: str | None = None,
        doc_url: str | None = None,
    ) -> None:
        self.conn.execute(
            """
            UPDATE runs
               SET finished_at = ?, candidate_count = ?, reported_count = ?, status = ?, error = ?, doc_url = ?
             WHERE run_id = ?
            """,
            (utc_now_ts(), candidate_count, reported_count, status, error, doc_url, run_id),
        )
        self.conn.commit()

    def get_seen_map(self, fullnames: Iterable[str]) -> dict[str, SeenPostState]:
        names = sorted(set(fullnames))
        if not names:
            return {}
        placeholders = ",".join("?" for _ in names)
        rows = self.conn.execute(
            f"SELECT * FROM seen_posts WHERE reddit_fullname IN ({placeholders})", names
        ).fetchall()
        out: dict[str, SeenPostState] = {}
        for row in rows:
            item = SeenPostState(
                reddit_fullname=row["reddit_fullname"],
                subreddit=row["subreddit"],
                first_seen_utc=row["first_seen_utc"],
                last_seen_utc=row["last_seen_utc"],
                last_score=row["last_score"],
                last_num_comments=row["last_num_comments"],
                last_reported_utc=row["last_reported_utc"],
                last_final_score=row["last_final_score"],
                feishu_doc_url=row["feishu_doc_url"],
            )
            out[item.reddit_fullname] = item
        return out

    def upsert_candidates(
        self,
        candidates: Iterable[Candidate],
        *,
        reported_fullnames: set[str] | None = None,
        doc_url: str | None = None,
    ) -> None:
        now = utc_now_ts()
        reported_fullnames = reported_fullnames or set()
        for cand in candidates:
            existing = self.get_seen_map([cand.post.fullname]).get(cand.post.fullname)
            first_seen = existing.first_seen_utc if existing else now
            last_reported = existing.last_reported_utc if existing else None
            existing_doc = existing.feishu_doc_url if existing else None
            if cand.post.fullname in reported_fullnames:
                last_reported = now
                existing_doc = doc_url or existing_doc
            self.conn.execute(
                """
                INSERT INTO seen_posts(
                  reddit_fullname, subreddit, first_seen_utc, last_seen_utc,
                  last_score, last_num_comments, last_reported_utc,
                  last_final_score, feishu_doc_url
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(reddit_fullname) DO UPDATE SET
                  subreddit = excluded.subreddit,
                  last_seen_utc = excluded.last_seen_utc,
                  last_score = excluded.last_score,
                  last_num_comments = excluded.last_num_comments,
                  last_reported_utc = excluded.last_reported_utc,
                  last_final_score = excluded.last_final_score,
                  feishu_doc_url = excluded.feishu_doc_url
                """,
                (
                    cand.post.fullname,
                    cand.post.subreddit,
                    first_seen,
                    now,
                    int(cand.post.score),
                    int(cand.post.num_comments),
                    last_reported,
                    float(cand.final_score),
                    existing_doc,
                ),
            )
        self.conn.commit()

    def cleanup(self, seen_ttl_days: int, runs_ttl_days: int) -> tuple[int, int]:
        now = utc_now_ts()
        seen_cutoff = now - int(seen_ttl_days) * 86400
        runs_cutoff = now - int(runs_ttl_days) * 86400
        cur1 = self.conn.execute("DELETE FROM seen_posts WHERE last_seen_utc < ?", (seen_cutoff,))
        cur2 = self.conn.execute("DELETE FROM runs WHERE started_at < ?", (runs_cutoff,))
        self.conn.commit()
        return cur1.rowcount or 0, cur2.rowcount or 0

    def stats(self) -> dict[str, int | str]:
        seen_count = self.conn.execute("SELECT COUNT(*) AS c FROM seen_posts").fetchone()["c"]
        runs_count = self.conn.execute("SELECT COUNT(*) AS c FROM runs").fetchone()["c"]
        return {"path": str(self.path), "seen_posts": seen_count, "runs": runs_count}
