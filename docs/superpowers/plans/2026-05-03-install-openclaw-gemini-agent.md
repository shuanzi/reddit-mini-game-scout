# Install Reddit Mini Game Scout Into OpenClaw Gemini Agent Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Install this project's Reddit Mini Game Scout worker into the local OpenClaw `gemini` agent and schedule hourly/daily runs through OpenClaw cron.

**Architecture:** The Python worker remains a normal local project installed at `/home/shuanzi/reddit-mini-game-scout`. The OpenClaw `gemini` agent only receives a local skill and cron messages that invoke `./run.sh`; Reddit and Feishu API access stay inside the worker and `.env`, not in agent prompts.

**Tech Stack:** OpenClaw 2026.4.27, bash, Python 3.11+, venv, SQLite, Reddit official Data API, Feishu OpenAPI, OpenClaw cron.

---

## File Structure

- Source project: `/home/shuanzi/code/reddit-mini-game-scout`
- Install target: `/home/shuanzi/reddit-mini-game-scout`
- Gemini workspace: `/home/shuanzi/.openclaw/workspace-gemini`
- Gemini local skill target: `/home/shuanzi/.openclaw/workspace-gemini/skills/reddit-mini-game-scout/SKILL.md`
- OpenClaw config: `/home/shuanzi/.openclaw/openclaw.json`
- Secret/config files after install:
  - `/home/shuanzi/reddit-mini-game-scout/.env`
  - `/home/shuanzi/reddit-mini-game-scout/config.yaml`
  - `/home/shuanzi/reddit-mini-game-scout/state.sqlite`
- Runtime outputs:
  - `/home/shuanzi/reddit-mini-game-scout/reports/*.md`
  - `/home/shuanzi/reddit-mini-game-scout/reports/*.json`

## Preconditions

- Local OpenClaw CLI is available as `openclaw`.
- The OpenClaw `gemini` agent exists and points at `/home/shuanzi/.openclaw/workspace-gemini`.
- This project is readable from `/home/shuanzi/code/reddit-mini-game-scout`.
- Credentials are not yet required for offline validation, but are required before live Reddit/Feishu runs.

### Task 1: Snapshot Current OpenClaw State

**Files:**
- Read: `/home/shuanzi/.openclaw/openclaw.json`
- Create: `/home/shuanzi/.openclaw/openclaw.json.pre-reddit-mini-game-scout-gemini.20260503`

- [ ] **Step 1: Back up OpenClaw config**

```bash
cp /home/shuanzi/.openclaw/openclaw.json \
  /home/shuanzi/.openclaw/openclaw.json.pre-reddit-mini-game-scout-gemini.20260503
```

Expected: backup file exists and has nonzero size.

- [ ] **Step 2: Confirm `gemini` agent config**

```bash
python3 - <<'PY'
import json
from pathlib import Path

cfg = json.loads(Path('/home/shuanzi/.openclaw/openclaw.json').read_text())
agents = cfg.get('agents', {}).get('list', [])
gemini = next((a for a in agents if a.get('id') == 'gemini'), None)
assert gemini is not None, 'missing gemini agent'
assert gemini.get('workspace') == '/home/shuanzi/.openclaw/workspace-gemini', gemini
print('gemini workspace:', gemini['workspace'])
PY
```

Expected: prints `gemini workspace: /home/shuanzi/.openclaw/workspace-gemini`.

### Task 2: Install Project Worker For Gemini

**Files:**
- Read: `/home/shuanzi/code/reddit-mini-game-scout/openclaw/install_for_agent.sh`
- Create/Modify: `/home/shuanzi/reddit-mini-game-scout/*`
- Create/Modify: `/home/shuanzi/.openclaw/workspace-gemini/skills/reddit-mini-game-scout/*`

- [ ] **Step 1: Run the existing installer with gemini-specific environment**

```bash
cd /home/shuanzi/code/reddit-mini-game-scout
INSTALL_DIR=/home/shuanzi/reddit-mini-game-scout \
OPENCLAW_AGENT=gemini \
OPENCLAW_WORKSPACE=/home/shuanzi/.openclaw/workspace-gemini \
bash openclaw/install_for_agent.sh
```

Expected:
- `/home/shuanzi/reddit-mini-game-scout/.venv` exists.
- `/home/shuanzi/reddit-mini-game-scout/config.yaml` exists.
- `/home/shuanzi/reddit-mini-game-scout/.env` exists.
- `/home/shuanzi/reddit-mini-game-scout/state.sqlite` exists.
- `/home/shuanzi/.openclaw/workspace-gemini/skills/reddit-mini-game-scout/SKILL.md` exists.

- [ ] **Step 2: Verify installed Python entry points**

```bash
cd /home/shuanzi/reddit-mini-game-scout
source .venv/bin/activate
python -m scout.state_cli stats --config config.yaml
```

Expected: command exits 0 and prints SQLite state stats.

### Task 3: Replace Unbound Cron Jobs With Gemini-Bound Jobs

**Files:**
- Modify: OpenClaw cron registry through `openclaw cron` CLI

The current installer may create cron jobs without an agent binding. For this installation, the desired final state is:

- `reddit-mini-game-scout-hourly` bound to agent `gemini`
- `reddit-mini-game-scout-daily` bound to agent `gemini`
- both use `--session isolated`, `--light-context`, and `--no-deliver`

- [ ] **Step 1: List current cron jobs**

```bash
openclaw cron list
```

Expected: inspect whether `reddit-mini-game-scout-hourly` and `reddit-mini-game-scout-daily` already exist.

- [ ] **Step 2: If duplicate unbound jobs exist, disable or remove them**

Prefer disabling over deletion if history should be retained:

```bash
openclaw cron edit <existing-hourly-job-id> --disable
openclaw cron edit <existing-daily-job-id> --disable
```

Expected: old duplicate jobs are disabled and will not run.

- [ ] **Step 3: Add gemini-bound hourly cron**

```bash
openclaw cron add \
  --name "reddit-mini-game-scout-hourly" \
  --cron "7 * * * *" \
  --tz "Asia/Shanghai" \
  --session isolated \
  --light-context \
  --no-deliver \
  --agent gemini \
  --message 'Use exec to run: cd "/home/shuanzi/reddit-mini-game-scout" && ./run.sh hourly. Use only the local Python worker, Reddit official Data API, and Feishu OpenAPI. Do not browse Reddit pages, scrape public .json endpoints, use browser automation, rotate proxies, post, vote, comment, or DM. If the script exits 0, reply exactly: NO_REPLY. If it fails, summarize the shell error briefly.'
```

Expected: command exits 0 and creates one hourly job with Agent ID `gemini`.

- [ ] **Step 4: Add gemini-bound daily cron**

```bash
openclaw cron add \
  --name "reddit-mini-game-scout-daily" \
  --cron "0 10 * * *" \
  --tz "Asia/Shanghai" \
  --session isolated \
  --light-context \
  --no-deliver \
  --agent gemini \
  --message 'Use exec to run: cd "/home/shuanzi/reddit-mini-game-scout" && ./run.sh daily. Use only the local Python worker, Reddit official Data API, and Feishu OpenAPI. Do not browse Reddit pages, scrape public .json endpoints, use browser automation, rotate proxies, post, vote, comment, or DM. If the script exits 0, reply exactly: NO_REPLY. If it fails, summarize the shell error briefly.'
```

Expected: command exits 0 and creates one daily job with Agent ID `gemini`.

- [ ] **Step 5: Confirm cron bindings**

```bash
openclaw cron list
```

Expected:
- `reddit-mini-game-scout-hourly` appears with Agent ID `gemini`.
- `reddit-mini-game-scout-daily` appears with Agent ID `gemini`.

### Task 4: Configure Secrets And Live Targets

**Files:**
- Modify: `/home/shuanzi/reddit-mini-game-scout/.env`
- Modify: `/home/shuanzi/reddit-mini-game-scout/config.yaml`

- [ ] **Step 1: Edit `.env` locally without pasting secrets into chat**

```bash
nano /home/shuanzi/reddit-mini-game-scout/.env
```

Set these keys:

```bash
REDDIT_CLIENT_ID=...
REDDIT_CLIENT_SECRET=...
REDDIT_REFRESH_TOKEN=...
FEISHU_APP_ID=...
FEISHU_APP_SECRET=...
FEISHU_GROUP_WEBHOOK=...
FEISHU_GROUP_WEBHOOK_SECRET=
```

Expected: credentials are stored only in `.env`.

- [ ] **Step 2: Edit worker config**

```bash
nano /home/shuanzi/reddit-mini-game-scout/config.yaml
```

Set at minimum:

```yaml
reddit:
  user_agent: "linux:com.yourcompany.reddit-mini-game-scout:v0.1.0 (by /u/your_reddit_username)"

feishu:
  folder_token: "fld_xxx"
  tenant_domain: "yourcompany.feishu.cn"
```

Expected:
- Reddit `user_agent` is unique and identifies the app.
- Feishu folder token points to a folder where the app can create docs.
- No secrets are placed in `config.yaml` unless they are non-sensitive public identifiers.

### Task 5: Verify Offline, Dry-Run, And Scheduled Execution

**Files:**
- Read/Modify: `/home/shuanzi/reddit-mini-game-scout/state.sqlite`
- Create: `/home/shuanzi/reddit-mini-game-scout/reports/*.md`
- Create: `/home/shuanzi/reddit-mini-game-scout/reports/*.json`

- [ ] **Step 1: Run offline validation**

```bash
cd /home/shuanzi/reddit-mini-game-scout
source .venv/bin/activate
python -m scout.main --mode hourly --config config.yaml --offline-sample --dry-run
```

Expected: command exits 0, does not contact Reddit or Feishu, and writes local report files.

- [ ] **Step 2: Run live Reddit dry-run after credentials are configured**

```bash
cd /home/shuanzi/reddit-mini-game-scout
source .venv/bin/activate
python -m scout.main --mode hourly --config config.yaml --dry-run
```

Expected: command exits 0, contacts Reddit official Data API, does not send Feishu group notification.

- [ ] **Step 3: Run formal worker manually**

```bash
cd /home/shuanzi/reddit-mini-game-scout
./run.sh hourly
```

Expected: command exits 0, creates a Feishu document, and sends the document link to the configured Feishu group.

- [ ] **Step 4: Trigger one OpenClaw cron run manually**

```bash
openclaw cron list
openclaw cron run <reddit-mini-game-scout-hourly-job-id>
openclaw cron runs --id <reddit-mini-game-scout-hourly-job-id> --limit 20
```

Expected:
- The run uses Agent ID `gemini`.
- The agent invokes the local script via exec.
- Successful run returns `NO_REPLY` or shows no fallback delivery because `--no-deliver` is set.

### Task 6: Operational Checks And Rollback

**Files:**
- Read: `/home/shuanzi/reddit-mini-game-scout/reports/*`
- Read: `/home/shuanzi/reddit-mini-game-scout/state.sqlite`
- Restore if needed: `/home/shuanzi/.openclaw/openclaw.json.pre-reddit-mini-game-scout-gemini.20260503`

- [ ] **Step 1: Check local state**

```bash
cd /home/shuanzi/reddit-mini-game-scout
source .venv/bin/activate
python -m scout.state_cli stats --config config.yaml
ls -lah reports | tail -20
```

Expected: state command exits 0 and recent reports are visible.

- [ ] **Step 2: Check cron health**

```bash
openclaw cron list
openclaw cron runs --id <reddit-mini-game-scout-hourly-job-id> --limit 20
openclaw cron runs --id <reddit-mini-game-scout-daily-job-id> --limit 20
```

Expected: latest runs show `ok` after successful execution.

- [ ] **Step 3: Roll back cron if needed**

```bash
openclaw cron edit <reddit-mini-game-scout-hourly-job-id> --disable
openclaw cron edit <reddit-mini-game-scout-daily-job-id> --disable
```

Expected: both jobs are disabled.

- [ ] **Step 4: Roll back installed project if needed**

```bash
mv /home/shuanzi/reddit-mini-game-scout \
  /home/shuanzi/reddit-mini-game-scout.disabled.20260503
```

Expected: installed worker no longer runs from the original path.

## Self-Review

- Spec coverage: The plan installs the project into local OpenClaw, targets the existing `gemini` agent, copies the local skill, registers cron jobs bound to `gemini`, preserves secret boundaries, and includes offline/live/manual/cron validation.
- Placeholder scan: The only angle-bracket placeholders are runtime IDs or user-owned secrets that cannot be known before execution; all commands and paths are concrete.
- Type consistency: Agent id is consistently `gemini`; install path is consistently `/home/shuanzi/reddit-mini-game-scout`; source path is consistently `/home/shuanzi/code/reddit-mini-game-scout`.
