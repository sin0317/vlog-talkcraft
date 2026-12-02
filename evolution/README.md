# 自进化目录

这个目录让 `vlog-talkcraft` **越用越贴合你**。它不是让模型"自己变聪明"，而是把每次剪片里的
判断沉淀成可复用的参数和经验，并在下一次开工时强制注入。

## 三层结构

| 文件 | 作用 | 谁来写 |
|---|---|---|
| `taste.md` | 长期口味（审美、节奏、封面风格）。硬规则没覆盖的那部分 | 人 / Agent 提议后人工确认 |
| `lessons.json` | 结构化经验条目，带证据、置信度、状态机 | `evolve.py learn` |
| `runs.jsonl` | 每次交付的量化记录 + 你的评分 | `evolve.py record` |

## 状态机（防止经验变噪音）

```
candidate（候选，1 次观察）
   │  第二次独立验证（hits>=2 且 confidence>=3）
   ▼
active（已确认，会注入 digest）
   │  被新证据推翻
   ▼
superseded（停用，保留原文可追溯，不再注入）
```

- 同一条结论重复 `learn` 会自动 `hits+1`，够数自动升级，不需要手工维护。
- `active` 超过 120 天没被再次验证，`digest` 里会降权排到后面（不删除）。
- 任何条目都必须有 `evidence`（run id 或用户原话）。**没有证据的总结一律不许写进来**。

## 为什么这样能"越剪越好"

光记笔记不会变好，必须能测。`runs.jsonl` 每次记：成片时长、镜头数、平均镜长、标签密度、
retime 偏移量、返工轮次、你的 1–5 分评分。`evolve.py stats` 直接给趋势对比——
评分在涨、返工在降，才算真的变好；只有笔记变多不算。

## 常用命令

```bash
python scripts/evolve.py digest                 # 开工：注入经验
python scripts/evolve.py digest --show-candidates
python scripts/evolve.py record --run-id 1202-a --minutes 11.4 --shots 68 --labels 47 --reworks 1 --rating 4
python scripts/evolve.py learn --text "开场用 3 秒内的动作镜头，不要空镜" \
    --tags 开场,节奏 --confidence 3 --evidence "2026-12-02 用户反馈：开头太闷"
python scripts/evolve.py list --status active
python scripts/evolve.py stats                  # 趋势
python scripts/evolve.py validate               # 数据体检
```

## 边界

1. **`SKILL.md` 的硬规则优先级最高**。evolution 只能补充，不能覆盖硬规则
   （例如"封面必须亮底""标签 58px 下限"这类是用户明确拍过的，不允许被"经验"推翻）。
2. 一次收工最多写 **3 条** 新经验。写多了说明没想清楚哪条真的有用。
3. 不记录素材隐私内容（房间号、人脸、地址），只记剪辑判断。
