# API 与合规说明

## Reddit

本工程只调用：

- `POST https://www.reddit.com/api/v1/access_token`
- `GET https://oauth.reddit.com/r/{subreddit}/new`
- `GET https://oauth.reddit.com/r/{subreddit}/hot`
- `GET https://oauth.reddit.com/r/{subreddit}/rising`
- `GET https://oauth.reddit.com/r/{subreddit}/search`
- `GET https://oauth.reddit.com/r/{subreddit}/comments/{article_id}`

要求：

- 使用已注册且获批用途覆盖本项目的 Reddit OAuth app。
- 使用 refresh token 换取 access token。
- User-Agent 必须唯一、描述性、真实。
- 读取并记录 `X-Ratelimit-*` headers。
- 不持久化原始评论、正文、作者名、用户 ID。
- 不做发帖、评论、投票、私信等写入操作。

## 飞书

本工程调用：

- `POST /open-apis/auth/v3/tenant_access_token/internal`
- `POST /open-apis/docx/v1/documents`
- `POST /open-apis/docx/v1/documents/{document_id}/blocks/{block_id}/children`
- 飞书群自定义机器人 webhook

文档写入策略：

- 每轮新建一篇 Docx 文档。
- 内容以 plain text block 写入，避免复杂表格/图片/文件块。
- 群消息只发送报告摘要和文档链接。

## 微信小游戏迁移判断

本工程只做机会发现，不做法律/合规结论。进入立项前需要人工复核：

- 玩法原创性与授权。
- 微信小游戏包体和分包策略。
- 是否需要 WebView、外部 JS、外部下载脚本等不适合小游戏的能力。
- 审核风险：成人、赌博、crypto/NFT、血腥、版权/IP 克隆。
- 多人联网、反作弊、账号体系、支付和广告合规。
