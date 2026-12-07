# StoryWeave / 《灰塔》

作者定主题与结局，AI 规划重大选择节点与通往各结局的路，作者按章精修；
每个选择都有代价，最终以遗憾收尾。单次通关目标 20 万字。

## 快速开始

```powershell
# 1. 依赖
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 2. 环境变量
copy .env.example .env   # 填 LLM_API_KEY、AUTHOR_PASSWORD

# 3. 初始化数据与索引
.\.venv\Scripts\python.exe -m app.seed
.\.venv\Scripts\python.exe -m app.rag_cli --rebuild

# 4. 起服务
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

- 读者端：`http://127.0.0.1:8000/`
- 作者端：`http://127.0.0.1:8000/author`（本地访问或密码登录）
- 结局清单：`http://127.0.0.1:8000/endings`

## 长篇流水线

```powershell
# 1) 规划：主题 + 3 个结局 → 40~56 章大纲（JSON 模式，失败重试，结局章自动补全并排到最后）
python -m app.cli plan --input brief.json --chapters 56

# 2) 写作：按章生成（writer）+ 共情四维审校（critic）+ 事实/伏笔/状态抽取（extractor）
python -m app.cli write --story <story_id> --chapters 1-56 --words 4200

# 3) 补抽（历史章节）
python -m app.cli extract --story <story_id>

# 4) 统计：字数 / AgentRun / 耗时 / 估算成本
python -m app.cli stats --story <story_id>

# 5) 评测：重复率、共情四维、结局可达、一致性 judge
python -m app.cli eval --story <story_id> --judge --out reports/eval.md
```

章节写完后在作者端「章节 / 生成」页逐章走状态机发布（草稿 → 待审 → 已发布），
或参考 `docs/DEMO.md` 的演示脚本。

## 质量守卫（四层）

| 层 | 机制 | 位置 |
|---|---|---|
| 单章循环 | 句级 + 8-gram 重复检测，命中重写一次，仍坏判失败 | `app/services/quality.py` |
| 跨章复用 | 全书句台账，写前禁用、写后校验，命中重写 | `longform._banned_sentences` |
| 状态一致 | 章末 `chapter_state`（时间/地点/物件/人物/未完成动作），写前硬注入 | `app/services/states.py` |
| 世界事实 | 事实去重写 `world_fact` 并重建 Chroma；伏笔 `open → paid` | `app/services/facts.py` |

## 目录

```
app/
  agents/        planner writer critic extractor judge plot character merge
  services/      longform facts states quality evaluation reader snapshot rag ...
  routers/       api reader author
templates/       reader 端 / 作者端
static/          reader.css reader.js
tests/           pytest（121 条）
docs/            PLAN PROGRESS ARCHITECTURE DECISIONS ENVIRONMENT DEMO INTERVIEW RETRO
```

## 实测指标（同一题材三本书）

| 指标 | 13 章 | 40 章 | 56 章（守卫全开） |
|---|---|---|---|
| 字数 | 4.4 万 | 14.4 万 | **25.3 万** |
| 跨章重复率 | 1.16% | 4.73% | 4.42% |
| 一致性问题/章 | 2.8 | 3.1 | 2.96 |
| high 级问题 | 0 | 0 | 0 |
| 估算成本 | ¥0.12 | ¥0.41 | ¥0.67 |

## 测试

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

## 已知限制

- 长程一致性仍在 ~3 条/章：状态台账只约束后续章节，judge 的问题尚未反向驱动重写；
- 跨章重复率仍 4% 左右：只拦「完全相同的句子」，模型换说法就漏；
- 20 万字需要 45~56 章；单章 4.5k 字时 56 章约 25 万字；
- 演示数据在 `storyweave.db`，评测报告在 `reports/`（已 gitignore）。
