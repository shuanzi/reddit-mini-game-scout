# 评分说明

综合分：

```text
final_score = 0.35 * reddit_hot_score
            + 0.20 * freshness_score
            + 0.35 * wechat_portability_score
            + 0.10 * novelty_score
```

## Reddit 热度分

```text
reddit_hot_score = log1p(score) * 18
                 + log1p(num_comments) * 25
                 + min(20, comment_velocity * 5)
```

最终 clamp 到 0-100。

## 新鲜度分

```text
0-24h: 100
24-72h: 80
3-7d: 60
7-14d: 35
14d+: 10
```

## 微信小游戏适配分

基础分 50。

加分项来自 `config.yaml > scoring.portability_positive`：

- browser/web/HTML5/no download/itch.io
- mobile/touch/iOS/Android/phone
- 2D/puzzle/idle/incremental/tower defense/hidden object/text-based
- quick/short/round/daily
- simple/minimal/prototype/small

扣分项来自 `config.yaml > scoring.portability_negative`：

- PC-only/Steam-only/download required
- heavy 3D/UE5/cinematic/ray tracing
- real-time multiplayer/MMO/PVP shooter
- NSFW/gambling/crypto/NFT
- Pokemon/Mario/Tetris/Disney/Marvel 等明显 IP 风险关键词

## 分级

```text
A 类：final_score >= 80，建议当天人工评估
B 类：65-79，进入观察列表
C 类：低于 65，默认不推送
```

## 去重与重复推送

小时快扫默认 36 小时内不重复推送同一 Reddit fullname。若综合分较上次推送上涨超过 `resurface_score_delta`，允许重新出现。
