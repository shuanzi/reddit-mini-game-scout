# Reddit Mini Game Scout

用 Reddit 官方 Data API 定时发现“讨论较多、较新、且适合迁移到微信小游戏”的小游戏/轻游戏线索，并把每次结果写入飞书文档，再将文档链接发到飞书群。

## 能力边界

- 只读 Reddit：不发帖、不评论、不投票、不私信。
- 只使用 Reddit 官方 OAuth Data API，不做网页爬取、浏览器自动化、代理绕过或 public `.json` 抓取。
- 本地按“方案 B”做轻量 SQLite 状态：只保存 Reddit fullname、subreddit、分数、评论数、首次/末次看到时间、上次推送时间、上次综合分、飞书文档链接。
- 不落库 Reddit 原始正文、评论正文、作者名、用户 ID 或用户画像。
- 飞书文档会包含候选标题、摘要性判断、分数、风险、链接；不复制长评论。

## 目录结构

```text
reddit-mini-game-scout/
  scout/                         Python worker
  scripts/generate_reddit_refresh_token.py
  openclaw/                      OpenClaw agent/cron 安装资料
  fixtures/                      离线样例数据
  config.example.yaml
  .env.example
  install.sh
  run.sh
```

## 快速安装

```bash
unzip reddit-mini-game-scout.zip
cd reddit-mini-game-scout
./install.sh
```

`install.sh` 会创建虚拟环境、安装依赖、生成 `config.yaml` 和 `.env`、初始化 `state.sqlite`，并跑一次离线样例自测。

## 配置

### 1. Reddit

编辑 `config.yaml`：

```yaml
reddit:
  user_agent: "linux:com.yourcompany.reddit-mini-game-scout:v0.1.0 (by /u/your_reddit_username)"
```

必须换成真实且唯一的 User-Agent。

编辑 `.env`：

```bash
REDDIT_CLIENT_ID=...
REDDIT_CLIENT_SECRET=...
REDDIT_REFRESH_TOKEN=...
```

生成 refresh token：

```bash
source .venv/bin/activate
python scripts/generate_reddit_refresh_token.py \
  --client-id "$REDDIT_CLIENT_ID" \
  --client-secret "$REDDIT_CLIENT_SECRET" \
  --redirect-uri "http://localhost:8080" \
  --scope "read" \
  --user-agent "linux:com.yourcompany.reddit-mini-game-scout:v0.1.0 (by /u/your_reddit_username)"
```

### 2. 飞书

编辑 `.env`：

```bash
FEISHU_APP_ID=cli_xxx
FEISHU_APP_SECRET=xxx
FEISHU_GROUP_WEBHOOK=https://open.feishu.cn/open-apis/bot/v2/hook/xxx
FEISHU_GROUP_WEBHOOK_SECRET=       # 如果群机器人开启了签名校验再填
```

编辑 `config.yaml`：

```yaml
feishu:
  folder_token: "fld_xxx"          # 推荐填写目标文件夹 token
  tenant_domain: "yourcompany.feishu.cn"
```

飞书应用至少需要能创建/编辑新版文档。目标文件夹要给该应用可写权限；群机器人要被添加到目标群。

## 运行

离线样例：

```bash
python -m scout.main --mode hourly --config config.yaml --offline-sample --dry-run
```

实时 Reddit 采集但不发飞书：

```bash
python -m scout.main --mode hourly --config config.yaml --dry-run
```

正式小时快扫：

```bash
./run.sh hourly
```

正式日报：

```bash
./run.sh daily
```

## 状态库

默认数据库：`./state.sqlite`。

```bash
python -m scout.state_cli stats --config config.yaml
python -m scout.state_cli cleanup --config config.yaml
```

Schema：

```sql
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
```

## OpenClaw

见：

```text
openclaw/OPENCLAW_AGENT_INSTALL.md
openclaw/install_for_agent.sh
openclaw/skills/reddit-mini-game-scout/SKILL.md
```

推荐做法是新建或使用一个 `reddit-scout` agent，让 cron 用 isolated session 调用 `./run.sh hourly` 和 `./run.sh daily`。OpenClaw 只负责调度 shell 命令；Reddit/飞书访问由 Python worker 执行。

## 筛选逻辑

综合分：

```text
final_score = 0.35 * reddit_hot_score
            + 0.20 * freshness_score
            + 0.35 * wechat_portability_score
            + 0.10 * novelty_score
```

重点加分：browser/web/HTML5/no download、mobile/touch、2D/idle/incremental/puzzle/tower defense、短局、资源简单。

重点扣分：PC-only、Steam-only、trailer-only、重 3D、强实时多人、成人/赌博/crypto/NFT、明显 IP 克隆。

## 输出

每次运行都会写本地报告：

```text
reports/<run_id>_run.md
reports/<run_id>_run.json
```

正式运行时会新建飞书文档，并通过群机器人发文档链接。
