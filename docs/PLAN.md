# StoryWeave · 20 天执行计划

> **预算**：20 天 × 6h = 120h，按 **100h 有效建设 + 20h 缓冲** 排。
> **每日节奏**：5h 建设 + 1h 验收/缓冲。最后一小时不许省。
> **交付物**：一个「纵向完整」的互动叙事 Agent 平台 + 不看代码讲 15 分钟。

---

## 0. 每天开工前先读这段

- 这个项目的交付物不是功能，是**解释能力**。
- 每加一个功能，面试官就多一个能问死你的点。
- 到点就砍，不讨价还价。闸门只有两个选项：**继续**或**砍**。

---

## 1. 功能边界（冻结版）

### 做

| 功能 | 增量工时 | 理由 |
|---|---|---|
| 多作品 + 作品切换 | 4h | 成本极低，产品感翻倍 |
| 作者/读者模式切换（代替登录） | 1h | 零成本拿到「双角色」叙事 |
| 节点表单编辑 + draft/published/needs_review 状态机 | 8h | 「产品」与「demo」的分界线 |
| 读者「继续阅读」进度 | 3h | 读者端不只是演示页 |
| 三个 Agent（Plot/Character 真 LLM，World 规则+LLM） | 12h | 技术纵深 |
| Agent 对抗校验（CharacterAgent 审 PlotAgent 候选） | 6h | 「交叉审查」而非单向 gate |
| Chroma + RAG + 评测集 | 12h | 第一个可量化的 RAG 指标 |
| 指标 / 结构化日志 / trace_id | 5h | 工程成熟度 |
| 压测 + 缓存对比实验 | 8h | 简历上的数字全靠这 |
| 图谱（只读）+ 内联编辑（不拖拽） | 12h | 80% 观感，30% 成本 |
| 部署脚本 + README + 架构图 | 5h | **标签的主要来源** |
| 测试 25+（含并发与故障注入） | 6h | 扛追问的底气 |

### 不做（以及为什么）

| 不做 | 工时 | 理由 |
|---|---|---|
| 用户系统 / 登录 / 多租户 | 25h | 成本跳变，且越权、session、隔离全是追问重灾区 |
| 拖拽式图谱编辑器 | 40h | 纯工时黑洞，技术纵深为零 |
| 书签 / 分享 / 评论 / 移动端 | — | 与叙事无关 |
| 自动发布（无审核） | — | 合规红线，且违背项目定位 |

---

## 2. 三个闸门

| 闸门 | 检查 | 不通过就砍 |
|---|---|---|
| **D6** | 读者闭环（点击→出字→状态变→能回退）是否全绿 | 砍 D13 对抗校验 + D16 编辑器，只保核心 |
| **D12** | 一次请求能否产出 3 条 AgentRun + 完整 trace | 砍 WorldAgent 的 LLM 层，退回纯规则 |
| **D16** | 是否已开始写测试 | 冻结所有功能，D17–D18 全给测试与边界 |

---

## 3. 20 天表

| 天 | 任务 | 主要文件 | 验收（可执行） |
|---|---|---|---|
| D1 | 项目骨架、8 张表、WAL、`/healthz` | `app/models.py` `app/db.py` `app/config.py` | `sqlite3 storyweave.db ".tables"` 出 8 张表；`curl /healthz` 200 |
| D2 | 种子数据、阅读器静态排版 | `scripts/seed.py` `seeds/*.json` `templates/reader/` | node=3 / choice=7 / worldfact=10；页面「像书」 |
| D3 | 假 SSE 闭环 | `routers/sse.py` `static/js/reader.js` | 点选择逐字出字；`done` 后连接关闭 |
| D4 | 真 LLM + 内存缓存 | `services/llm.py` `services/cache.py` | 同一 choice 二次点击命中缓存（日志可见） |
| D5 | 状态侧栏 + 快照写入 | `services/snapshot.py` `templates/components/` | 状态变化高亮；快照 JSON 往返测试绿 |
| D6 | 回退 + 分支时间线 | `routers/reader.py` | 回退后状态完全还原；旧快照未被修改 |
| D7 | 作者端列表 + 表单编辑 | `routers/author.py` `templates/author/` | 改正文落库；暗色控制台可读 |
| D8 | 审核状态机 + 多作品 | `services/review.py` | draft→published 后读者端可见；能新建作品并跑通 |
| D9 | PlotAgent | `agents/base.py` `agents/plot.py` | 生成 2–3 个 draft 候选；AgentRun 有 latency/token |
| D10 | CharacterAgent + Conflict + Gate | `agents/character.py` `services/gate.py` | 故意种下的「灰眼睛 vs 琥珀色」被拦成 high，带 evidence |
| D11 | Chroma + RAG + 评测集 | `services/rag.py` `scripts/eval_retrieval.py` | 20 条 query 跑出命中率数字；空结果不阻断主流程 |
| D12 | 编排层 + 埋点 | `orchestrator/` | 一次请求 3 条 AgentRun；trace_id 贯穿日志 |
| D13 | WorldAgent + 对抗校验 | `agents/world.py` | 演示「Plot 生成 → Character 反审 → Gate 拦截」 |
| D14 | 缓存三坑 + 降级 | `services/cache.py` | 改错 API key 仍出字 + 提示；并发同 key 只打一次 LLM |
| D15 | 指标 + 压测 + 对比实验 | `services/metrics.py` `scripts/bench.py` | 三张卡有真数；跑出「有/无缓存」的 P95 对比 |
| D16 | 图谱 + 内联编辑 | `static/js/graph.js` | 点节点改内容，图与库同步；节点按状态上色 |
| D17 | 边界态 | 全站 | 0 分支 / 断线 / 超长文本 / 空作品，每个都有界面表现 |
| D18 | 测试补齐 + **缓冲日** | `tests/` | `pytest -q` 全绿，25+ 用例，不联网 |
| D19 | 部署 + 文档 | `Dockerfile` `README.md` `docs/` | 新机器一条命令起来；README 有架构图与截图 |
| D20 | 演示 + 复盘 | — | 不看代码讲 15 分钟；录屏 2 分钟一遍过 |

---

## 4. 每日收尾（5 分钟，不许省）

1. `git commit`（message 说人话：`feat: 分支快照与回退`）
2. 往 `docs/PROGRESS.md` 追加 5 行
3. 有新决策 → 追加到 `docs/DECISIONS.md`
4. 明天的第一件事写进 PROGRESS 最后一行

> 这 5 分钟同时解决两件事：防止明天接不上、提前排练面试。

---

## 5. D20 演示脚本（先写死，边做边对齐）

1. 打开阅读器 → 衬线正文 + 两个选择卡片
2. 点选择 → SSE 逐字 → 侧栏状态高亮
3. 再点一次同一个选择 → **命中缓存，秒出**（讲：预生成 + 命中率）
4. 回退 → 时间线显示路径 → 回到上一节点
5. 切作者端 → 图谱 → 点节点看 AgentRun 与红色冲突
6. 指标卡：命中率 / P95 / 拦截数
7. 最后：拔掉 API key 再点一次 → 降级为预写文本 + 提示

---

## 6. 当前状态

见 `docs/PROGRESS.md`。
