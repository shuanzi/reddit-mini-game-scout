---
name: reddit-mini-game-scout
description: Install and run the Reddit Mini Game Scout worker using only Reddit official Data API and Feishu OpenAPI. Use when setting up or operating scheduled Reddit mini-game opportunity reports.
metadata: {"openclaw":{"requires":{"bins":["bash","python3"]}}}
---

# Reddit Mini Game Scout

Use this skill only for the local project `reddit-mini-game-scout`.

Rules:

1. Use `exec` to run the local Python worker or shell scripts. Do not browse Reddit pages.
2. Do not use browser automation, CAPTCHA bypass, proxy rotation, public `.json` scraping, or non-official Reddit data scraping.
3. Do not post, comment, vote, DM, moderate, or otherwise write to Reddit.
4. Keep credentials in `.env` or a secret manager; never place tokens in prompts, cron messages, logs, or Feishu documents.
5. Keep storage light: do not persist Reddit raw text, comments, authors, user IDs, profile URLs, avatars, or user-level inferences.
6. For scheduled runs, prefer OpenClaw cron with `--session isolated`, `--light-context`, and `--no-deliver`; the Python worker sends the Feishu notification itself.
7. Use these commands from the project directory:

```bash
./install.sh
python -m scout.main --mode hourly --config config.yaml --offline-sample --dry-run
python -m scout.main --mode hourly --config config.yaml --dry-run
./run.sh hourly
./run.sh daily
```

8. If a run fails, inspect local `reports/`, `state.sqlite`, `.env`, `config.yaml`, and OpenClaw cron logs. Do not attempt web scraping as a fallback.
