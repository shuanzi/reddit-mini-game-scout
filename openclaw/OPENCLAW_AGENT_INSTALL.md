# OpenClaw Agent 安装与定时任务配置指南

目标：让 OpenClaw 的 `reddit-scout` agent 安装并调度本工程。OpenClaw 只负责调度和执行本地脚本；Reddit/飞书 API 由 Python worker 负责。

## 0. 前提

- OpenClaw 已部署且当前 shell 能运行 `openclaw`。
- OpenClaw exec 工具能运行 `bash`、`python3`、`rsync`。
- 已准备：Reddit 官方 Data API OAuth 凭据、飞书自建应用凭据、飞书群机器人 webhook。
- 不要把任何 token 放进 OpenClaw prompt 或 cron message；只放到 `.env`。

## 1. 给 OpenClaw agent 的执行任务卡

把下面这段发给当前有 exec 权限的 OpenClaw agent。假设 zip 已解压到当前目录，或者 agent 能看到解压目录。

```text
请安装 Reddit Mini Game Scout 定时任务：

1. 进入 reddit-mini-game-scout 工程根目录。
2. 执行：bash openclaw/install_for_agent.sh
3. 安装完成后，不要把任何密钥写入聊天或 cron message。
4. 提醒我编辑 $HOME/reddit-mini-game-scout/.env 和 config.yaml。
5. 用以下命令做离线验证：
   cd $HOME/reddit-mini-game-scout && python -m scout.main --mode hourly --config config.yaml --offline-sample --dry-run
6. 不要浏览或爬取 Reddit 页面；不要使用 browser、web_fetch、代理或 public .json endpoint；只允许本地 worker 使用 Reddit 官方 Data API。
```

## 2. 手动安装步骤

```bash
cd /path/to/reddit-mini-game-scout
bash openclaw/install_for_agent.sh
```

默认安装到：

```bash
$HOME/reddit-mini-game-scout
```

可覆盖安装路径：

```bash
INSTALL_DIR=/opt/reddit-mini-game-scout \
OPENCLAW_AGENT=reddit-scout \
bash openclaw/install_for_agent.sh
```

## 3. 轻量 SQLite 存储

安装脚本会执行：

```bash
python -m scout.state_cli init --config config.yaml
```

默认库：

```text
$HOME/reddit-mini-game-scout/state.sqlite
```

只保存：

```text
reddit_fullname
subreddit
first_seen_utc
last_seen_utc
last_score
last_num_comments
last_reported_utc
last_final_score
feishu_doc_url
```

不会保存：

```text
Reddit 作者名
Reddit 用户 ID
用户 profile URL
头像
原始评论正文
用户画像
长正文
```

查看状态：

```bash
cd $HOME/reddit-mini-game-scout
source .venv/bin/activate
python -m scout.state_cli stats --config config.yaml
```

清理过期状态：

```bash
python -m scout.state_cli cleanup --config config.yaml
```

TTL 在 `config.yaml` 中配置：

```yaml
state:
  ttl_days: 14
  runs_ttl_days: 30
```

## 4. 配置密钥

编辑：

```bash
cd $HOME/reddit-mini-game-scout
cp .env.example .env   # 如果还没有
nano .env
```

填写：

```bash
REDDIT_CLIENT_ID=...
REDDIT_CLIENT_SECRET=...
REDDIT_REFRESH_TOKEN=...
FEISHU_APP_ID=...
FEISHU_APP_SECRET=...
FEISHU_GROUP_WEBHOOK=...
FEISHU_GROUP_WEBHOOK_SECRET=
```

编辑 `config.yaml`：

```yaml
reddit:
  user_agent: "linux:com.yourcompany.reddit-mini-game-scout:v0.1.0 (by /u/your_reddit_username)"

feishu:
  folder_token: "fld_xxx"
  tenant_domain: "yourcompany.feishu.cn"
```

## 5. 验证

离线验证，不访问 Reddit/飞书：

```bash
cd $HOME/reddit-mini-game-scout
source .venv/bin/activate
python -m scout.main --mode hourly --config config.yaml --offline-sample --dry-run
```

实时 Reddit 采集，不发飞书：

```bash
python -m scout.main --mode hourly --config config.yaml --dry-run
```

正式运行：

```bash
./run.sh hourly
./run.sh daily
```

## 6. OpenClaw cron

安装脚本会尝试创建两个任务：

```bash
openclaw cron add \
  --name "reddit-mini-game-scout-hourly" \
  --cron "7 * * * *" \
  --tz "Asia/Singapore" \
  --session isolated \
  --light-context \
  --no-deliver \
  --message "Use exec to run: cd \"$HOME/reddit-mini-game-scout\" && ./run.sh hourly ..."

openclaw cron add \
  --name "reddit-mini-game-scout-daily" \
  --cron "0 10 * * *" \
  --tz "Asia/Singapore" \
  --session isolated \
  --light-context \
  --no-deliver \
  --message "Use exec to run: cd \"$HOME/reddit-mini-game-scout\" && ./run.sh daily ..."
```

查看：

```bash
openclaw cron list
```

手动触发：

```bash
openclaw cron run <job-id>
openclaw cron runs --id <job-id> --limit 20
```

如果你的 OpenClaw 版本支持把 cron 任务绑定到 agent：

```bash
openclaw cron edit <job-id> --agent reddit-scout
```

## 7. 推荐 agent 构建

如果还没有专用 agent：

```bash
openclaw agents add reddit-scout \
  --workspace "$HOME/.openclaw/workspace-reddit-scout" \
  --non-interactive
```

安装本地 skill：

```bash
mkdir -p "$HOME/.openclaw/workspace-reddit-scout/skills"
cp -R "$HOME/reddit-mini-game-scout/openclaw/skills/reddit-mini-game-scout" \
  "$HOME/.openclaw/workspace-reddit-scout/skills/"
```

这个 skill 只告诉 agent 如何安全运行本地 worker，不包含密钥，也不会让 agent 学会绕过 Reddit 限制。

## 8. 故障排查

```bash
cd $HOME/reddit-mini-game-scout
source .venv/bin/activate
python -m scout.state_cli stats --config config.yaml
ls -lah reports/
openclaw cron list
openclaw cron runs --id <job-id> --limit 50
```

常见问题：

- `reddit.user_agent must be changed`：把 `config.yaml` 里的 User-Agent 改成真实值。
- `Environment variable REDDIT_* is required`：`.env` 未填写或 cron 执行目录不对。
- 飞书文档创建失败：检查应用权限、folder_token、目标文件夹是否给应用可写权限。
- 飞书群不通知：检查 webhook、机器人是否在群里、签名密钥是否正确。
- 运行成功但没有发群：小时快扫默认只有发现达标候选才通知；日报固定发布。
