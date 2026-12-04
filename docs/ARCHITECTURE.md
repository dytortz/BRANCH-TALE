# StoryWeave · 架构说明

> 一句话定位：**不是「AI 写小说网站」，而是「作者审核下的互动叙事状态机 + 多个独立 Agent 围绕共享故事状态协作」。**
> 面试主线：**可控性、一致性、成本控制。**

---

## 1. 请求链路（背下来）

```mermaid
flowchart TD
    A["读者点击选择<br/>POST /api/choose"] --> B{"缓存命中?"}
    B -- 命中 --> R["回放缓存包<br/>meta → token → state_update → conflict → done"]
    B -- 未命中 --> D["load_state<br/>读父快照 / 当前节点"]
    D --> E["retrieve_facts<br/>Chroma top_k=5 + fact_type 过滤"]
    E --> P["PlotAgent"]
    E --> C["CharacterAgent"]
    E --> W["WorldAgent"]
    P --> M["merge_conflicts<br/>按 dedup_key 合并"]
    C --> M
    W --> M
    M --> G{"Gate<br/>最高 severity?"}
    G -- "无 high" --> S["persist<br/>快照 / AgentRun / Conflict"]
    G -- "有 high" --> F["降级<br/>返回 Node.prewritten_content"]
    S --> R
    F --> R
    R --> L["RequestLog<br/>cache_hit / ttft / total_ms"]
```

**关键：五个框里没有「Supervisor」。** 编排层没有 prompt、没有工具、不做决策，只有顺序和 if/else。

---

## 2. 分层与依赖规则

```
routers/        只做参数校验 + 调 service/orchestrator + 渲染
orchestrator/   唯一串联者：load → retrieve → 3 Agents → merge → gate → persist
agents/         纯函数式：收输入包，返回输出包。不碰 DB、不碰 FastAPI
services/       llm / cache / rag / snapshot / metrics / gate，无 Web 依赖
models/         SQLModel + DB
```

三条铁律：

1. **Agent 里不许出现数据库访问。** DB 读取只在 `load_state` / `retrieve_facts` 两个节点里发生。Agent 拿到的已经是序列化好的输入。→ 这条支撑「上下文隔离」的说法。
2. **Gate 是纯函数。** 输入 conflicts + candidates，输出 release/review/degrade。可单测、可表驱动。
3. **routers 不写业务。** 路由里出现 `if 业务条件` 就是分层坏了。

---

## 3. 数据模型

```mermaid
erDiagram
    Story ||--o{ Node : contains
    Story ||--o{ BranchSnapshot : tracks
    Story ||--o{ WorldFact : defines
    Node ||--o{ Choice : offers
    Node ||--o{ AgentRun : logged_by
    AgentRun ||--o{ Conflict : raises
    BranchSnapshot ||--o{ RequestLog : measured_by

    Story {
        string id PK
        string title
        string premise
        int world_version
        int graph_version
    }
    Node {
        string id PK
        string story_id FK
        int chapter
        string title
        text prewritten_content
        string status "draft|published|needs_review"
        string source "author|plot_agent"
    }
    BranchSnapshot {
        string id PK
        string story_id FK
        string branch_id
        string parent_snapshot_id FK
        json path_json
        json character_state_json
        json world_flags_json
        int schema_version
    }
    AgentRun {
        string id PK
        string node_id FK
        string branch_id
        string trace_id
        string agent_name
        json output_json
        string status
        int latency_ms
        int tokens_in
        int tokens_out
        string prompt_version
    }
    Conflict {
        string id PK
        string agent_run_id FK
        string severity "low|mid|high"
        string type
        string dedup_key
        text message
        json evidence_json
        bool resolved
    }
    RequestLog {
        string id PK
        string branch_id
        string trace_id
        bool cache_hit
        bool degraded
        int ttft_ms
        int total_ms
        int total_tokens
        string gate_result
    }
```

**为什么有第 8 张表 RequestLog：** 缓存命中的请求不产生 AgentRun，但指标要算命中率。没有它，分母只能靠进程内计数器，重启即失真。→ 面试可讲「我为什么偏离了原设计的 7 张表」。

---

## 4. 不变量（写进测试）

1. 快照只增不改：任何路径都不允许 UPDATE 已存在的 `BranchSnapshot`。
2. `len(path_json)` == 走过的步数，且末尾元素 == `current_node_id`。
3. 回退产生的新快照 `parent_snapshot_id` 指向目标快照，且 `branch_id` 不同。
4. 同一 `branch_id` 的 `created_at` 严格递增。

> 第 1 条靠「回退 = 派生新快照」保证，第 3 条靠 rollback 的实现结构保证。

---

## 5. 六条必须能讲的取舍（每条 30 秒）

### 5.1 为什么是黑板模型，不是 Supervisor Agent？

三个 Agent 互不调用，只读写共享 `StoryGraphState`；编排层是确定性 DAG。

- **上下文隔离**：每个 Agent 只拿到自己需要的那部分状态，prompt 不会被别的 Agent 的输出污染。
- **状态一致性**：唯一真相在 state 里，不存在「A 以为 B 做了什么」。
- **调试代价**：出了问题能定位到「哪个 Agent、哪个输入、哪条输出」，而不是「这条链路上哪一层想歪了」。

**代价也认**：没有动态路由能力，做不了「Plot 觉得需要再问一次 Character」这种交互。我的场景不需要。

### 5.2 为什么回退是「派生新快照」而不是 undo？

快照是不可变事件。回退 = 读取历史快照 + 复制出新的 `branch_id`，旧快照永不修改。

- 时间旅行不污染历史，作者端时间线才有东西可画。
- 「undo」意味着原地改状态，一旦用户连点两次回退，你会失去中间态。

### 5.3 为什么先校验、后流式？（牺牲 TTFT）

LLM 非流式生成全文 → 三 Agent 校验 → Gate → 通过后把文本按 20–40ms/字回放成 token 事件。

- 读者等 3 秒能接受，**读到一半被撤回不能接受**。
- 缓存命中、降级、正常生成三种情况复用同一条 SSE 输出路径，前端只写一套逻辑。
- 真要降 TTFT，正确做法是**预生成高频分支**，不是削弱 Gate。

### 5.4 为什么 WorldAgent 先做规则版？

按「可枚举 vs 需语义理解」切分：时间线单调、位置可达、力量等级不越界 —— 都是代码判断。

- 零成本、零延迟、可单测。
- 简历上写「规则校验 + 可选 LLM」，不写「三 Agent 全 LLM」。

### 5.5 为什么 DB 用同步 + 线程池，不用 async engine？

MVP 的读写是毫秒级，异步 ORM 的样板与坑（session 生命周期、greenlet）会吃掉两天。async 生成器里只在 DB 短调用处用 `anyio.to_thread.run_sync` 包一层。

**边界要认**：一旦有真实并发写入，SQLite 就不够了，那时换 Postgres。

### 5.6 为什么缓存整个「回放包」，而不是纯文本？

缓存值是 `{text, character_updates, conflicts, degraded}`。只存文本的话，命中时发不出 `state_update`，前端状态会静默错位 —— 这是最难查的一类 bug。

---

## 6. SSE 事件契约

| event | data | 时机 | 前端动作 |
|---|---|---|---|
| `meta` | `{branch_id, node_id, cached, degraded}` | 连接建立立刻 | 渲染骨架 |
| `token` | `{"t":"文"}` | 回放中 | 追加正文 |
| `state_update` | `{characters, deltas}` | 文本末尾 | 更新侧栏 + 高亮 |
| `conflict` | `{severity, type, message, evidence}` | done 前 | 读者弱提示 / 作者入列表 |
| `degraded` | `{reason}` | 降级时 | toast |
| `done` | `{snapshot_id}` | 结束 | `source.close()` |
| `error` | `{code, message}` | 异常 | 重试按钮 |

四个必须做对的细节：

1. 每帧 `data:` 后**必须是 JSON**（正文换行会破坏帧格式）。
2. 响应头：`Cache-Control: no-cache`、`X-Accel-Buffering: no`。
3. 每 15s 一行 `: ping` 注释帧。
4. 前端在 `done`/`error` 里必须 `close()`，否则浏览器无限重连。

---

## 7. 缓存

**键**：`story:node:choice:graph_ver:prompt_ver:model_ver`（后三个来自 `config.py`，改 prompt 自动失效）

| 问题 | 手段 | 一句话答法 |
|---|---|---|
| 穿透 | 空值缓存（短 TTL，60s） | 确定无结果也记住，别让同一 request 反复打 LLM |
| 击穿 | single-flight（key→Lock 字典 + double-check） | 同 key 并发只放一个请求进去 |
| 雪崩 | TTL ±10% 随机抖动 | 别让预生成的一批同时过期 |

---

## 8. 已知限制（主动写在 README，别等被问）

- 不做 SSE 断线续传（`Last-Event-ID`）—— 方案已知：按 branch 存已发 chunk，重连带游标续发。
- WorldAgent 以规则为主，LLM 层为可选增强。
- 单进程、SQLite，不支持多实例并发写。
- 单作者工作台，不做多租户。
