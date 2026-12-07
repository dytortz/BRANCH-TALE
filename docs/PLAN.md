# StoryWeave · 20 天执行计划

> **版本**：v4（D10 完成后修订：产品转为「长篇多结局」，剩余 10 天重排，见 §12）
> **修订日期**：2026-12-07
> **预算**：20 天 × 6h = 120h，按 100h 有效建设 + 20h 缓冲排

---

## 0. 当前进度

| 阶段 | 状态 |
|---|---|
| D0 文档与规划 | ✅ |
| D1 数据层（8 表 + WAL + `/healthz` + 测试 + 推送） | ✅ |
| D2 种子数据 + 阅读器静态页 + 依赖侦察 | ✅ |
| D3 假 SSE 闭环 + 事件契约 + reader.js | ✅ |
| D4 真 LLM 调用 + Memory 缓存 | ✅ |
| D5 状态侧栏 + 快照写入 | ✅ |
| D6 回退 + 分支时间线（闸门 1） | ✅ |
| D7 入口页 + 作者端 CRUD + 发布 | ✅ |
| D8 审核状态机 + 多作品 + 口令 + 读者过滤 | ✅ |
| D9 Chroma 接入 + RAG 检索 | ✅ |
| D10 Plot + Character + Gate（AI 起草） | ✅ |
| D11 长篇地基（四表 + 规划器 + `cli plan`） | ✅ |
| D12 章级写作 + 共情审校 + `cli write` | ✅ |
| D13 结局与取舍接线（闸门 1） | ✅ |
| D14 评测集（重复/共情/可达/一致性） | ✅ |
| D15–D20 | 待做（v4 重排，见 §12） |

D1 交付证据：`storyweave.db` 8 张表、`journal_mode=wal`、`pytest 1 passed`、提交 `8790d07` 已推送至 `dytortz/BRANCH-TALE`。

D2 交付证据：seed 3/7/10、`/read/graytower-n1` 200、`pytest 12 passed`、侦察结论见 `ENVIRONMENT.md` §6、提交 `5860e07` 已推送。

D3 交付证据：`/api/choose/{id}` 返回 `text/event-stream`（meta→token*→state_update→done）、`reader.js` 逐字渲染并在 done 后跳转、`pytest 15 passed`、提交 `64f60d3` 已推送。

D4 交付证据：`services/prompt|llm|cache|generator` 四件套、断头选择真生成 + Memory 缓存回放（`meta.cached`）、无 key 走 `degraded` 且不写缓存、`pytest 23 passed`、提交 `8203a18` 已推送；真生成已于 D5 用真实 key 手验（graytower-c3 → 476 token，无降级帧）。

D5 交付证据：`branch_snapshot` 根/步进写入（path 末尾 == 当前节点、parent 链、created_at 严格递增）、阅读器状态侧栏、`done.snapshot_id` 填充、生成分支不写快照、`pytest 32 passed`、提交 `59b0c01` 已推送。

D6 交付证据：回退派生新分支（旧分支保留、`parent` 指向目标、cookie 切换）、`/read/{id}/timeline` 时间线（逐步回退、当前步标记）、跨分支回退 404、`pytest 39 passed`、提交 `baff584` 已推送。**闸门 1 通过**。

D7 交付证据：入口页双卡（读者列已发布作品 / 作者进工作台）、作者端节点与选择 CRUD、发布开关、表单零新依赖（`parse_qs`）、`pytest 48 passed`、提交 `8f935b2` 已推送。

D8 交付证据：作者口令（HMAC token，未设置时仅本机）、审核状态机（draft→needs_review→published，直发 400）、多作品新建/编辑、读者端 published 过滤（草稿 404 + 选择降级）、`pytest 61 passed`、提交 `e67eb12` 已推送。

D9 交付证据：中文 bigram 向量 + Chroma 预计算索引（10 条事实）、`retrieve` 接入生成 prompt（top1 命中 f5、并召回 f7）、`--rebuild` CLI、`pytest 69 passed`、提交 `0a8ced9` 已推送。

D10 交付证据：作者端「AI 起草」竖切（Plot/Character 并行 + 冲突合并 + Gate）、AgentRun/Conflict 落库、草稿节点不暴露给读者、`pytest 81 passed`、提交 `3c77a58` 已推送。

D11 交付证据：`story_bible` / `chapter` / `ending` / `choice_effect` 四张新表（不动老表）、规划器（JSON 模式 + 重试 + 自动补结局 + ±50% 章数容差）、`cli plan`、`pytest 85 passed`、提交 `074ac9e`。

D12 交付证据：章级 Writer（目标字数 + 过短扩写重试）、共情四维 Critic、Gate、章摘要回填、`cli write`；真实生成 5 章（2219–3851 字，四维 4–5 分）、`pytest 93 passed`、提交 `18f0b8f` / `1a32aca`。

D13 交付证据：《灰塔·长篇》13 章全部写完（44,541 字，30 条 AgentRun、5 条 Conflict），按 D8 状态机发布；读者从第 1 章入口连走 11 步进入结局「灰烬」；`/endings` 列出三个结局；`pytest 98 passed`、提交 `cc964a6` / `0c50fa4`。**闸门 1 通过**。

D14 交付证据：重复率 / 重复句 / 共情四维聚合 / 结局可达 BFS / 一致性 judge + `cli eval`；13 章样书评测：43,779 字、重复率 1.16%、共情 4.92·4.0·3.54·4.77、三结局全可达、judge 报 30 条（1 high 对话循环、10 mid）；`pytest 103 passed`、提交 `1ea4e94`。

---

## 1. D1 复盘

| 项 | 计划 | 实际 |
|---|---|---|
| 耗时 | 6h | 约 5.5h |
| 其中环境 | 0（假设已就绪） | 约 3h |
| 纯编码 | 3h | 约 2h |
| 意外坑 | 0 | 3 个 |

**三个坑**：
1. `sqlmodel/main.py` 安装成 0 字节 → `ImportError` 看着像代码问题，实为文件损坏；`--no-cache-dir` 重装修复。
2. `config.py` 漏写 `=` → `SyntaxError`。
3. `sqlmodel 0.0.50` 拒绝 naive datetime → `utcnow()` 必须返回 aware UTC。

**结论**：编码速度达标，风险在「环境不按预期」。该规律会在 D9（Chroma）与 D12（LangGraph）重演。

---

## 2. D2 复盘

| 项 | 计划 | 实际 |
|---|---|---|
| 耗时 | 6h | 约 4h（侦察 0.5h + 编码 2.5h + 测试/文档 1h） |
| 环境风险 | 高（Chroma / LangGraph 未知） | 已消除：两者一次装成 |
| 意外坑 | 0 | 4 个（都在工程细节，不在算法） |

**四个坑**：
1. ORM flush 不按外键排序 → 跨表写入必须按依赖分阶段 `session.flush()`。
2. PowerShell 5.1 管道按 ASCII 编码，`@'...'@ | python -` 把中文压成 `?`。
3. `static` 误建成文件（New → File）→ 必须用 Directory。
4. 文件建了但内容是空壳 → `ImportError` / `AttributeError`，覆盖完整内容即修复。

**侦察结论**：`chromadb 1.5.9`（存储 / 元数据过滤 / 向量检索 / 中文往返全部通过）；默认 embedding 可用（MiniLM，79.3MB），但**英文模型，中文语义弱**，D9 优先中文 embedding 或 API；`langgraph 1.2.25` 并行 reducer 通过。依赖从 30 涨到 109 个包。

**结论**：环境风险前置有效；真正耗时的不是模型，是「文件 / 编码 / 顺序」这类工程细节。

---

## 3. 四条修订原则

1. **环境风险前置**：不再「用到那天才装」。D2 收尾一次性做依赖侦察。
2. **新库先跑 smoke test，再写业务**：装不上当天处理，别等业务写一半。
3. **重排依赖顺序**：RAG 提前到 Agent 之前（Agent 要用它），Chroma 的安装风险随之前移。
4. **每天收尾变硬性动作**：`git push` + `PROGRESS.md` 5 行。

---

## 4. 环境事实（详见 `docs/ENVIRONMENT.md`）

- Python **3.12.0**（不是 3.11）
- 项目根 `D:\project-zgz\LLM\Branchtale`，venv 在项目内且**不可搬迁**
- `sqlmodel 0.0.50` / `pydantic 2.14.4` / `sqlalchemy 2.1.9` / `fastapi 0.165.1`
- `chromadb 1.5.9` / `onnxruntime 1.32.0` / `langgraph 1.2.25`（D2 侦察已装）
- 依赖总数 109，锁定在 `requirements.txt`
- datetime **必须 aware UTC**
- pip 必须带 `--disable-pip-version-check --timeout 20 -i 清华镜像`

---

## 5. 产品形态：双入口（v3 新增）

**一句话**：一个应用、一个数据库、两个入口 —— 读者公开只读，作者口令工作台；AI 只在作者端「起草」时出现。

### 5.1 入口页 `/`

- 两张卡：**我是读者** / **我是作者**
- 读者卡列出已发布作品；作者卡显示作品数、待审数
- 顶部保留一个「读者 ⇄ 作者」切换，方便演示

### 5.2 路由

| 路由 | 谁 | 作用 |
|---|---|---|
| `/` | 公开 | 入口页（两张卡 + 已发布作品） |
| `/read/{node_id}` | 公开 | 读者阅读器（只查 `published`） |
| `/read/{node_id}/timeline` | 公开 | 当前分支时间线（D6） |
| `/api/choose/{choice_id}` | 公开 | SSE：生成 / 回放（D3 先假流） |
| `/author` | 口令 | 作品工作台 |
| `/author/stories/{id}` | 口令 | 节点列表 |
| `/author/nodes/{id}/edit` | 口令 | 节点 / 选择编辑 + 发布 |
| `/author/stories/{id}/graph` | 口令 | 图谱（D16） |
| `/author/runs/{run_id}` | 口令 | Trace（D12） |
| `/author/metrics` | 口令 | 指标卡（D15） |

### 5.3 权限与可见性

1. **读者端所有查询只带 `status == "published"`**，包括选择跳转目标；草稿对读者表现为 404（不暴露存在性）。
2. **作者端统一口令**：`.env` 里 `AUTHOR_PASSWORD=...`；为空时仅 `127.0.0.1` 可访问 `/author/*`。口令只是门闩，不是用户系统（见 D-009）。
3. **写操作全部在 `/author` 下**；读者端不暴露任何写接口。

### 5.4 作者端「AI 起草」

- 入口：节点编辑器里对一个断头选择点「AI 起草这段」。
- 流程：`load_state → retrieve_facts → 三 Agent 并行 → merge → Gate`，结果写回正文框，标注「AI 草稿 · 3 条 AgentRun · 冲突 N 条」。
- 状态：生成结果默认 `draft` / `needs_review`，作者改完手动发布。
- 读者永远看不到草稿；读者点击断头选择时走的是**已发布**的生成结果或预写文本。

### 5.5 为什么不做注册登录

见 D-008 / D-009：用户系统是成本跳变点；读者自由 prompt 生成会变成另一类产品（计费、审核、质量兜底都不可控）。本项目要讲的是「作者审核下的可控生成」，不是「AI 写作平台」。

---

## 6. 剩余 18 天（D3–D20）

| 天 | 任务 | 风险 | 卡住就砍 |
|---|---|---|---|
| D3 | 假 SSE 闭环（`/api/choose/{id}`）+ 事件契约 + `reader.js` | 中（流式解析 / EventSource） | 先用 `fetch` + `ReadableStream`，EventSource 备选 |
| D4 | 真 LLM 调用 + Memory 缓存 | 中（API key / 网络） | 缓存先用假数据打通 |
| D5 | 状态侧栏 + 快照写入（把 D3 的 `state_update` 真正渲染） | 低 | 状态先只做增改，不做高亮动画 |
| D6 | 回退 + 分支时间线（**闸门 1**） | 中 | 回退只做「跳回上一节点」 |
| D7 | **入口页（读者/作者两卡）** + 作者端作品/节点/选择 CRUD + 发布 | 中（新增工作量） | 先只做「单作品 + 节点编辑」，入口页保留 |
| D8 | 审核状态机 + 多作品 + **作者口令** + 读者端 `published` 过滤 | 中 | 砍多作品，保留状态机与口令 |
| D9 | Chroma 接入 + RAG 检索（侦察已完成，风险降为中） | 中 | FTS5 兜底，接口不变 |
| D10 | Plot + Character + Conflict + Gate，**接上作者端「AI 起草」** | 中 | 只做 Character，Plot 延到 D13 |
| D11 | RAG 评测集 + 注入模板调优 | 低 | 评测集缩到 10 条 |
| D12 | 编排层 + 埋点（**闸门 2**） | 高（并行 reducer，已验证） | 只保留 pipeline 版 |
| D13 | WorldAgent（规则优先）+ 对抗校验（故意矛盾在这里被拦下） | 中 | World 退回纯规则 |
| D14 | 缓存三坑 + single-flight + 降级 | 中 | 不做 Redis，只保内存 + 接口 |
| D15 | 指标卡 + 压测 + 缓存对比实验 | 低 | 压测用 20 次请求，不做并发 |
| D16 | 图谱 + 内联编辑（**闸门 3**） | 中 | 退成只读图谱 |
| D17 | 边界态（0 分支 / 断线 / 超长 / 空作品 / 空作者） | 低 | 只做空态与错误态 |
| D18 | 测试补齐 + **缓冲日** | — | 缓冲日用来还债 |
| D19 | 部署（读者公开 + 作者口令）+ README + 架构图 + 仓库转 public | 低 | 无 |
| D20 | 演示录屏 + 白纸复盘 + 简历 | — | 无 |

---

## 7. 每天固定动作（15 分钟）

**早上开场（5 分钟）**

```powershell
cd D:\project-zgz\LLM\Branchtale
git status -sb
.\.venv\Scripts\python.exe -c "import app.models; print('env ok')"
.\.venv\Scripts\python.exe -m pytest -q
```

**晚上收尾（10 分钟）**

```powershell
git add -A
git commit -m "<今天做了什么>"
git push
```

然后向 `docs/PROGRESS.md` 追加 5 行。

> 加这条的原因：D1 的 `.idea` 混进提交、`sqlmodel` 坏包、DNS 抖动，都源于「没有固定检查动作」。15 分钟能省掉以后每次 30 分钟的排查。

---

## 8. 三个闸门

| 闸门 | 时间 | 判据 | 不通过就砍 |
|---|---|---|---|
| 1 | D6 晚 | 点击 → 出字 → 状态变 → 能回退，全绿；且作者端能发布草稿、读者立即可见 | 砍 D13 对抗校验、D16 编辑器 |
| 2 | D12 晚 | 一次请求产出 3 条 AgentRun + 完整 trace；作者端「AI 起草」能拿到草稿 | 砍 WorldAgent 的 LLM 层 |
| 3 | D16 晚 | 测试是否已开始写 | 冻结功能，D17–D18 全给测试 |

---

## 9. 功能边界

**做**：双入口（读者公开只读 / 作者口令工作台）、多作品与切换、作者端作品/节点/选择 CRUD 与发布、审核状态机、作者端 AI 起草、读者阅读进度、三 Agent（Plot/Character 真 LLM，World 规则+LLM）、Agent 对抗校验、Chroma + RAG + 评测集、指标与 trace、压测与缓存对比实验、图谱（只读 + 内联编辑）、部署与文档、25+ 测试。

**不做**：用户系统 / 注册 / 登录 / 多租户、读者自由 prompt 生成、拖拽式编辑器、书签 / 分享 / 评论 / 移动端、自动发布、SSE 断线续传。

---

## 10. 相对 v1 的 7 处变更

1. RAG 提前到 D9（原 D11）——先建检索服务，Agent 才能用
2. D9 / D12 标为高风险，各留半日缓冲（D2 侦察后 D9 风险降为中）
3. D2 加依赖侦察——把 Chroma / LangGraph 的安装风险提前
4. 新增「环境事实卡」——今天的坑变成文档，不再重复
5. 每天固定 `git push`——不再「最后一天统一推」
6. 每行加「卡住就砍」——从整体止损细化到单日止损
7. **双入口**：读者公开只读 / 作者口令工作台；生成只发生在作者端（AI 起草），读者只消费已发布内容

---

## 11. D20 演示脚本（v3：两个视角）

1. **入口页**：两张卡，读者卡列出《灰塔》《雾港》
2. **作者端**：新建《雾港》→ 写第一章 → 加 3 个选择 → 发布
3. **作者端**：对断头选择点「AI 起草」→ 草稿 + 3 条 AgentRun + 1 条 high 冲突被 Gate 降级
4. **作者端**：改两句 → 发布
5. **读者端**：点「上船」→ 2–4 秒校验 → 逐字浮现 → 侧栏状态变化
6. **读者端**：再点同一选择 → 命中缓存，秒出
7. **读者端**：回退 → 时间线显示路径 → 派生新分支
8. **作者端**：打开 Trace → 三个 Agent、latency、tokens、冲突与处置
9. **运维**：拔掉 API key 再点一次 → 降级为预写文本 + 提示
10. **指标卡**：命中率 / P95 / 拦截数 / 降级次数

---

## 12. v4 修订：长篇多结局路线（2026-12-07）

> **触发**：产品目标从「短篇互动演示」改为「单次通关 20 万字、3 个结局、AI 草稿 + 作者按章精修」。
> **演示口径**：现场只演示**结构与样章**，整本由后台/夜跑生成。
> **口径**：单次通关 ≥ 20 万字；3 个结局共享主干，分叉后各 2–4 万字，总草稿 26–30 万字。

### 12.1 已完成（D0–D10，能力不变）

数据层 → SSE → 真生成/缓存 → 快照/侧栏 → 回退/时间线 → 双入口/CRUD → 审核状态机/口令/读者过滤 → RAG → AI 起草竖切。

### 12.2 剩余 10 天（D11–D20）

| 天 | 任务 | 关键产出 | 风险 | 卡住就砍 |
|---|---|---|---|---|
| D11 | 长篇地基：`story_bible` / `chapter` / `ending` / `choice_effect` 四张表 + 规划器 + `cli plan` | 主题 + 3 结局 → 40 章大纲入库 | 低 | 章节数先 12 章 |
| D12 | 章级写作 + 共情审校（四维）+ `cli write` + 滚动摘要 | 2 章样章（4000–6000 字/章）+ 评分 | 中（重复/质量） | 每章 2500 字 |
| D13 | 结局与取舍接线：结局页、`/endings`、选择代价展示、分支挂接 | 读者能从入口走通一条线到一个结局 | 中 | 只做 1 个结局可达 |
| D14 | 评测集：章级一致性 / 重复率 / 共情四维 / 结局可达 | 20 条样本 + 评测报告 | 低 | 样本 10 条 |
| D15 | 批处理 + trace + 成本：夜跑 40 章（**闸门 2**） | ≥10 万字草稿、AgentRun/RequestLog 完整 | 中 | 只跑 10 章 |
| D16 | 事实抽取 + 伏笔台账 + WorldAgent 对抗校验 | 章后事实入库、伏笔回收检查、f5/f7 对抗样本被拦 | 中 | World 只做规则 |
| D17 | 缓存三坑 + 降级 | TTL/负缓存/single-flight/抖动 + degraded UI | 低 | 只做 TTL + single-flight |
| D18 | 指标 + 压测 + 缓冲 | 指标卡、20 次压测、缓存对比；还债 | 低 | 压测 10 次 |
| D19 | 图谱 + 边界态（**闸门 3**） | 只读图谱 + 内联编辑；空态/断线/超长 | 中 | 图谱只读 |
| D20 | 部署 + 文档 + 演示 + 复盘 | Caddy/口令部署、README、架构图、录屏、白纸复盘 | 低 | 复盘压到半天 |

### 12.3 三个闸门（v4）

| 闸门 | 时间 | 判据 | 不通过就砍 |
|---|---|---|---|
| 1 | D13 末 | 读者从入口走到一个结局，沿途看到取舍，且能回退 | 砍多结局，只留一条线 |
| 2 | D15 末 | 夜跑产出 ≥10 万字草稿，trace 与成本可查 | 砍篇幅，演示 5 万字 |
| 3 | D19 末 | 图谱能看全部分支与结局 | 图谱降级为只读列表 |

### 12.4 与 v3 的差异

1. D10 的「单节点 AI 起草」保留为**逐章修补工具**；主力改为「分层规划 → 章级写作 → 共情审校 → 作者审批」。
2. 新增四张表（不动老表、无需 ALTER）：`story_bible` / `chapter` / `ending` / `choice_effect`。
3. 评测（D14）提到夜跑（D15）之前：先确认质量，再花几小时生成。
4. 原 D17 边界态并入 D19；原 D18 缓冲并入 D18 当天；原 D19/D20 合并压缩，给长篇让路。
5. 读者侧自由生成（D4 的断头生成）在 v4 中降级为「作者起草时才用」，读者只走已发布内容。

### 12.5 每日固定动作（不变）

早上：`git status` + `pytest -q`；晚上：commit + push + PROGRESS 5 行。

### 12.6 当前立即要做的

1. 把 D10.5a 的四份代码落进仓库（`app/agents/planner.py`、`app/services/longform.py`、`app/cli.py`、`tests/test_planner.py` + `models.py` 四张表）；
2. `pytest -q` 应到 85；
3. 用 `brief.json` 跑一次 `cli plan --dry-run`，先看大纲质量再入库。
