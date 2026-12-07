# PROGRESS · 每日流水账

> 规则：**每次会话结束前追加 5 行，只追加不修改。**
> 新对话开场只需要读「最近 3 条」。

---

## 模板

```
### D__ · YYYY-MM-DD
- 做了什么：
- 卡在哪：
- 明天第一件事：
- 有没有偏离计划：是/否（偏了就写为什么）
- 新增的坑：
```

---

## 记录

### D0 · 2026-12-03
- 做了什么：确定 20 天 / 120h 方案；冻结功能边界；产出 PLAN / ARCHITECTURE / PROGRESS / DECISIONS 四份文档。
- 卡在哪：无。环境已清理（Wetokens 套件已卸载，Codex 桌面包已移除）。
- 明天第一件事：D1 —— 建项目骨架、8 张表、WAL、`/healthz`。
- 有没有偏离计划：否。
- 新增的坑：无。
- 
### D1 · 2026-12-04
- 做了什么：8 张表 + WAL + healthz + 快照往返测试
- 卡在哪：sqlmodel main.py 装成 0 字节（重装解决）；sqlmodel 0.0.50 要求 aware datetime
- 明天第一件事：D2 —— 种子数据 + 阅读器静态排版
- 有没有偏离计划：否
- 新增的坑：utcnow() 必须返回带时区的时间，不能 .replace(tzinfo=None)

### D2 · 2026-12-06
- 做了什么：种子数据（3 节点 / 7 选择 / 10 facts / 1 处故意矛盾）；阅读器静态页（正文 + 选择卡，衬线排版 + 断头分支样式）；依赖侦察（chromadb 1.5.9 / langgraph 1.2.25 安装与 smoke test，结论写入 ENVIRONMENT.md）
- 卡在哪：种子插入撞 FOREIGN KEY（ORM flush 不按外键排序）；static 误建成文件；templating.py / routers/reader.py 建了空壳导致 ImportError / AttributeError
- 明天第一件事：D3 —— 假 SSE 闭环 + 事件契约 + reader.js
- 有没有偏离计划：否
- 新增的坑：① 跨表写入要按依赖分阶段 session.flush()；② PowerShell 5.1 的 @'...'@ | python - 会把中文压成 ?；③ Chroma 集合名必须 3~512 字符；④ PyCharm「New → File」建不出文件夹，static 必须用 Directory

### D3 · 2026-12-06
- 做了什么：`/api/choose/{choice_id}` 假 SSE 闭环（meta → token* → state_update → done，带 `Cache-Control: no-cache` / `X-Accel-Buffering: no`；生成器不碰 session，帧数据一律 `json.dumps` 单行）；`static/reader.js` 接管选择卡、逐字渲染、done 后跳转；`tests/test_sse.py` 三例（契约 / 断头 / 404），pytest 15 passed
- 卡在哪：无（测试一次过；收尾前发现 base.html 粘贴错位，见「新增的坑」②）
- 明天第一件事：D4 —— `_stream_text` 换真 LLM（先全文再回放）+ Memory 缓存，命中时 `meta.cached = true`，事件契约一个字段不改
- 有没有偏离计划：否
- 新增的坑：① 测试必须 monkeypatch `stream_delay_ms=0`，否则每字睡 30ms；② 把 footer 和 script 一起贴到 `</head>` 后面，HTML 仍能渲染但页面顶部多一份页脚，pytest 查不出来 —— 改模板后必须亲眼看页面；③ CSS 文件末尾没有换行时，git diff 会把追加的样式块显示成「插在 @media 里」，容易看错，追加前先确认文件末尾有换行

### D4 · 2026-12-06
- 做了什么：真 LLM 接入（httpx 打 DeepSeek 的 OpenAI 兼容 `/chat/completions`，非流式生成 + 按字回放）；`services/prompt|llm|cache|generator` 四件套；Memory 缓存整个回放包，键带 g/p/m 三个版本号，命中 `meta.cached=true` 且秒回放；未配置 key / 调用失败发 `degraded` 事件 + 占位文本且不写缓存；pytest 23 passed
- 卡在哪：本机没有 API key，真生成链路只由测试覆盖（`MockTransport` + monkeypatch），没做真实模型手验；无 key 的降级链路已在浏览器手验
- 明天第一件事：D5 —— 状态侧栏 + 快照写入，把 `state_update` 真正渲染出来；顺手用真 key 补一次 D4 手验
- 有没有偏离计划：否
- 新增的坑：① `from app.services import cache` 拿到的是模块不是实例，缓存要暴露模块级函数；② PyCharm 新建文件忘保存 → 0 字节，pytest 少收集 3 个测试，总数对不上先看文件大小；③ 改 `.env` 后 `--reload` 不生效，必须手动重启 uvicorn；④ 降级结果不能进缓存，否则一次故障会被缓存放大

### D5 · 2026-12-06
- 做了什么：分支快照（根快照 + 步进追加：path_json 末尾 == 当前节点、parent_snapshot_id 成链、角色状态单调推进、created_at 严格递增）；阅读器右侧「故事状态」侧栏（首屏服务端渲染 + `state_update` 实时更新）；`done.snapshot_id` 填上；快照只在已发布节点写入，生成分支不落库；把角色状态从缓存回放包里剥离，避免跨分支串味；pytest 32 passed；顺手用真 key 验了 D4 真生成（graytower-c3 → 476 token、无 degraded 帧）
- 卡在哪：无（浏览器截图被环境沙箱拦住，改用 HTTP 16 项 + Node 执行 reader.js 11 项验证，全绿）
- 明天第一件事：D6 —— 回退 + 分支时间线（闸门 1）
- 有没有偏离计划：否
- 新增的坑：① 缓存包里带角色状态会跨分支串味，状态必须按请求时的分支算；② `sw_branch` 靠 Cookie，清 Cookie 就是新读者（预期行为，不是 bug）；③ 每个不带 Cookie 的请求都会新开分支，手验会给演示库留下分支数据；④ Windows PowerShell 5.1 读**无 BOM 的 UTF-8 脚本**会按 ANSI 解析，脚本里的中文字符串直接导致语法错误 —— 验证脚本要么全 ASCII，要么存成 UTF-8 with BOM

### D6 · 2026-12-06
- 做了什么：回退（从任意历史快照派生新分支：`parent_snapshot_id` 指向目标、`branch_id` 不同、旧分支原样保留）+ 分支时间线 `/read/{node_id}/timeline`（按 created_at 升序列出每步、当前步标记、逐条「回到这里」）+ 阅读器侧栏「撤回一步 / 分支时间线」入口；回退用 POST + 303，只允许自己分支内的快照（跨分支 404）；pytest 39 passed，**闸门 1 通过**
- 卡在哪：回退派生出的分支沿用 `parent -> 旧分支快照`，阅读器误判「可撤回」，点下去被跨分支校验挡成 404；改成「parent 与当前快照同分支才显示撤回」
- 明天第一件事：D7 —— 入口页（读者/作者两卡）+ 作者端作品/节点/选择 CRUD + 发布
- 有没有偏离计划：否
- 新增的坑：① 回退的 parent 是跨分支的溯源指针，不是撤回目标，`can_undo` 必须校验同分支；② 改完代码要重启 uvicorn（没开 `--reload` 时），否则手验跑的是旧进程；③ 时间线只列当前分支，跨分支全图是 D16 的事

### D7 · 2026-12-06
- 做了什么：入口页 `/` 双卡（读者只列已发布作品、作者显示作品/节点/待审计数并进工作台）；作者端 `/author` 工作台 + 节点列表 + 节点新建/编辑（章节/标题/状态/正文）+ 选择新增/编辑/删除；发布 = 把 status 设为 published；表单用标准库 `parse_qs` 解析（不引入 python-multipart）；pytest 48 passed
- 卡在哪：两次都栽在「粘贴不完整」——`test_author.py` 的更新用例保留了旧断言尾巴，重复 GET 后断言失败（应用本身没问题）
- 明天第一件事：D8 —— 审核状态机 + 多作品 + 作者口令 + 读者端 published 过滤
- 有没有偏离计划：否
- 新增的坑：① `request.form()` 强依赖 python-multipart，不装就只能自己解析 urlencoded；② 作者端保存后必须 303 重定向（PRG），否则刷新会重复提交；③ 删除选择后历史快照里的 `choice_id` 找不到对象，时间线要能降级成「起点」；④ 手验往演示库写测试数据要记得清理（外键与 published 统计都会受影响）

### D8 · 2026-12-06
- 做了什么：作者口令（`AUTHOR_PASSWORD` 设置时走 `/author/login` + HMAC Cookie token，未设置时仅本机 IP 可访问；`/author` 整组挂依赖，登录/登出走 public router）；审核状态机（draft→needs_review→published，needs_review 可驳回回 draft，draft 直发 400，编辑页下拉只列允许的状态）；多作品（新建/编辑作品，工作台统计）；读者端只认 published（草稿节点 404、指向草稿的选择降级为「作者还没写这一章」）；pytest 61 passed
- 卡在哪：无（或按实际填）
- 明天第一件事：D9 —— Chroma 接入 + RAG 检索（侦察已完成，风险已降为中）
- 有没有偏离计划：否
- 新增的坑：① 口令为空时「本机」判定依赖 `request.client.host`，TestClient 默认 host 是 `testclient`，测试必须显式传 `client=("127.0.0.1", 50000)`；② 状态机校验必须在服务层，模板只负责「可选项」展示；③ 读者端过滤要做两处（节点 404 + 选择目标降级），只做一处会暴露草稿存在性；④ 手验时若 8000 端口被占，先确认跑的是新代码再验

### D9 · 2026-12-06
- 做了什么：Chroma 接入 + RAG 检索：中文 bigram 哈希向量（256 维，`embedding_function=None` + 预计算）放 `services/embedding.py`；`services/rag.py` 提供 `ensure_index`（幂等）/`retrieve`（纯读、不碰 session）/`--rebuild` CLI；生成分支检索 top_k=5 世界事实拼进 prompt，检索失败按无检索继续；pytest 69 passed；实测索引 10 条、查询「塔火 真名 熄灭」top1=f5（规则），同时召回 f7（时间线）——D13 的对抗靶子天然在上下文里
- 卡在哪：无（或按实际填）
- 明天第一件事：D10 —— Plot + Character + Conflict + Gate，接上作者端「AI 起草」
- 有没有偏离计划：否
- 新增的坑：① Chroma 集合名必须 3~512 字符且首尾为字母数字；② 默认 EF 是英文模型，中文检索质量差，D11 用评测集决定是否换 embedding；③ Chroma 需要可写 `<CHROMA_DIR>`，只读环境报 `attempt to write a readonly database`；④ 检索 query 用「标题 + 选择 + 正文末尾」，别塞整篇正文

### D10 · 2026-12-07
- 做了什么：AI 起草竖切（load_context → Plot/Character 两 Agent 并行 → merge_conflicts → Gate → 生成 draft 节点并挂到断头选择）；作者端「AI 起草」按钮与「AI 草稿 · N 条 AgentRun · 冲突 M 条」横幅；AgentRun/Conflict 落库；Gate 纯函数（release/review/degrade）；pytest 81 passed
- 卡在哪：无（代码一次通过 81 passed）
- 明天第一件事：D11 —— 长篇地基：四张新表 + 规划器 + `cli plan`
- 有没有偏离计划：是 —— 产品转向「单次通关 20 万字、3 结局」，D10 的单节点起草降级为逐章修补工具，主力改为分层规划流水线（PLAN v4 §12）
- 新增的坑：① 起草产物必须是 draft/needs_review，否则读者会看到未审核内容；② 冲突去重靠 `dedup_key`，模型不给自己拼一个；③ Gate 判定必须在落库之前，避免出现半成品节点

### D11 · 2026-12-07
- 做了什么：长篇地基（`story_bible` / `chapter` / `ending` / `choice_effect` 四表 + 规划器 + `cli plan`）；章级写作（`cli write`：Writer 4000 字 + 共情四维 Critic + Gate + 章摘要回填 + 过短扩写重试）；结局接线（`wire_choices`：普通章「继续」、最后共享章按结局生成带代价的选择、`Ending.node_id` 回填）；读者端结局卡片、`/endings`、选择代价展示；作者端章节页 + 「生成本章」；pytest 98 passed
- 卡在哪：真实链路连踩四坑——全局 `max_tokens=700` 截断、模型章数不准、漏写结局、JSON 偶发语法错；分别用「按调用 token」「±50% 容差」「自动补结局」「`response_format` + 重试」解决
- 明天第一件事：D13 —— 把 13 章写完，从入口一路走到结局，验闸门 1
- 有没有偏离计划：否（提前完成 D11/D12，D13 完成大半）
- 新增的坑：① 规划必须强制 JSON 模式并重试；② 接线要按大纲判断「最后一个共享章」，不能按已写章节；③ 结局章写完必须回填 `Ending.node_id`，否则读者永远看不到结局卡；④ 真实写作 4 章约 6–8 分钟、几分钱，批量跑要放后台

### D13 · 2026-12-07
- 做了什么：写完《灰塔·长篇》全部 13 章（44,541 字；30 条 AgentRun、5 条 Conflict）；按 D8 状态机把 13 章从草稿/待审发布；读者从第 1 章入口连走 11 步进入结局「灰烬」；`/endings` 列出三个结局；闸门 1 通过
- 卡在哪：第 9 章共情四维 4/3/2/2 被 Gate 转待审（预期行为，人工放行）；单章平均 3.4k 字，离 20 万字还差约 4 倍量
- 明天第一件事：D14 —— 评测集：章级一致性 / 重复率 / 共情四维 / 结局可达
- 有没有偏离计划：否
- 新增的坑：① 13 章真实生成约 8–10 分钟、几毛钱，批量必须后台；② 发布必须走状态机（草稿 → 待审 → 已发布），直接改库只适合验证；③ 按当前单章长度，20 万字需要约 59 章，或把每章目标提到 5000 字

### D14 · 2026-12-07
- 做了什么：长篇评测（`services/evaluation.py` + `agents/judge.py` + `cli eval`）：跨章 8-gram 重复率、重复句、共情四维聚合（从 AgentRun）、结局可达 BFS、一致性 judge；对 13 章样书跑真实评测：43,779 字、单章均 3,368、重复率 1.16%、共情 4.92/4.0/3.54/4.77、三结局全可达、judge 报 30 条（1 high 对话循环、10 mid）；pytest 103 passed
- 卡在哪：无
- 明天第一件事：D15 —— 批处理 + trace + 成本，夜跑 40 章（闸门 2）
- 有没有偏离计划：否
- 新增的坑：① judge 逐章调用，13 章约 1 分钟，40 章必须放后台；② 重复率 1.16% 看着低，但「重复句」能直接抓到章节级别的对话循环故障；③ 单章均 3.4k 字，20 万字需要约 59 章或把目标提到 5k；④ 评测报告在 `reports/`，已 gitignore

### D15 · 2026-12-07
- 做了什么：生成期循环守卫（句级 + 8-gram 重复检测，命中重写一次、仍坏判失败）；写作计量 `cli stats`（字数 / AgentRun / latency / 估算成本）；用守卫重写第 9 章（7,921→2,648 字，四维 5/5/5/5）；复评 high 级问题 0、重复句 10→5、三结局仍可达；13 章估算成本 ¥0.12、总生成 366s；pytest 109 passed
- 卡在哪：无
- 明天第一件事：D16 —— 事实抽取 + 伏笔台账，压一致性漂移；闸门 2 顺延到 D16 之后
- 有没有偏离计划：是 —— D15/D16 顺序对调，先加生成期保护再夜跑长篇
- 新增的坑：① 重写章节会产生新 node，旧 node 仍 published，必须重新发布新 node，否则结局不可达；② 循环守卫会让「整段复读」的测试样文直接失败，测试样文要真实多样；③ 成本按字符估算，不是账单

### D16 · 2026-12-07
- 做了什么：章后事实抽取 + 伏笔台账（新表 `foreshadow`）：Extractor Agent 产出 facts / foreshadows / paid_keys；事实按 `content_hash` 去重写入 WorldFact 并重建 Chroma；伏笔按 key 去重、open→paid；写作 prompt 注入未回收伏笔；`cli extract` 支持补抽；13 章回填 36 条事实（人物 11 / 物品 14 / 规则 10 / 地点 1）、26 条伏笔（19 open / 7 paid）、13 条 extractor AgentRun；pytest 114 passed
- 卡在哪：无
- 明天第一件事：闸门 2 —— 夜跑一部长篇（≥10 万字），验证事实/伏笔注入后的长程一致性
- 有没有偏离计划：否（D15/D16 对调已记录）
- 新增的坑：① 抽取失败不能阻塞写作（节点已建好，抽取只是增强）；② 伏笔 key 由模型生成，必须按 key 去重；③ 事实写库后要 `force=True` 重建 Chroma，否则检索还是旧集合；④ Extractor 返回非 JSON 时应判失败，而不是当空结果

### 闸门 2 · 2026-12-07
- 做了什么：《灰塔·四十章》40 章 / 143,957 字 / 单章均 3,599，全部发布；读者从第 1 章连走 36 步进入「灰烬」，三结局全可达；120 条 AgentRun、1 条 Conflict、0 章失败；22.7 分钟、¥0.41；pytest 115 passed
- 卡在哪：一致性没有随事实/伏笔变好——judge 0 high / 41 mid / 82 low（约 3.1 条/章，与 13 章基线持平）；跨章重复率 4.73%、重复句 10 条
- 明天第一件事：D17 —— 跨章重复守卫 + 结构化状态台账（时间 / 物件 / 人物），再复评
- 有没有偏离计划：是 —— 闸门 2 的「结构 / 成本」达标，「一致性」未达标，D17 先补质量
- 新增的坑：① 单章循环守卫管不了跨章复读，40 章后「他站起来，膝盖响了一声」这类句子会反复出现；② 事实/伏笔解决的是世界规则矛盾，judge 报的多是时间 / 物件 / 动作漂移，需要状态台账；③ 结局页是全局列表，两本书的结局会混在一起，要按作品分组

### D17 · 2026-12-07
- 做了什么：跨章句台账（prompt 展示前 20 条，检查用全书集合，命中重写一次）；`ChapterState` 状态快照（时间 / 地点 / 物件 / 人物 / 未完成动作）由 extractor 产出、writer 硬注入；结局页按作品分组；A/B 重写《灰塔·四十章》第 1–5 章：judge 问题 14→9（2.8→1.8 条/章），5 章跨章复用句全部归零；pytest 120 passed
- 卡在哪：全局重复率仍 5.01%（35 章未重写）；judge 对第 4 章仍报 3 条，说明状态台账解决不了所有漂移（需要更强的「章末状态校验」或整章重写）
- 明天第一件事：D18 —— 决定 20 万字策略：40 章 × 5k 字，或 56 章 × 3.6k；全量重写 40 章（约 50 分钟、¥0.5）前后各评一次
- 有没有偏离计划：是 —— D17 从「缓存/降级」改为质量修复，缓存/降级已在 D10 完成
- 新增的坑：① 禁用清单如果只取 top N，会漏掉低频复用句，检查必须用全量集合；② 重写章节会留下孤儿节点，必须把未挂到章节的 published 节点撤回；③ 状态台账只对「后续章节」生效，历史章节不会自动变好

### D18 · 2026-12-07
- 做了什么：《灰塔·五十六章》56 章、253,137 字、单章均 4,520；168 条 AgentRun、3 条 Conflict、3 章 review 后放行；37 分钟、估算成本 ¥0.67；读者从第 1 章连走 54 步进入「灰烬」，三结局全可达；judge 0 high / 61 mid / 105 low（2.96 条/章）、跨章重复率 4.42%、共情 5.0·4.04·3.46·4.95；pytest 121 passed
- 卡在哪：规划器把结局章插在共享章中间（灰烬 48 之后还有主线），导致 name/keeper 不可达；已用 `save_plan` 强制排序并修复本书，重接线后三结局恢复可达
- 明天第一件事：D19 —— 部署 / 文档 / 演示（把 56 章书做成演示入口，写 README 与演示脚本）
- 有没有偏离计划：是 —— D18 从「缓存/降级」改为「20 万字最终验收」，缓存/降级已在 D10 完成
- 新增的坑：① 模型规划的结构不能信，共享/结局章顺序必须程序化归一；② 修复已发布章节顺序时会撞快照外键，删除顺序必须是快照 → 效果 → 选择；③ 每章 4.5k 字时 56 章刚好 25 万字，20 万字门槛约 45 章即可

### D19 · 2026-12-07
- 做了什么：README（快速开始 / 流水线 / 守卫 / 指标 / 限制）、`docs/DEMO.md`（三分钟演示 + 排障）、`scripts/demo.ps1`、`scripts/walk.py`（实测 54 步到结局）、`scripts/repair_order.py`；桌面结项报告《D10–D19 长篇流水线总结》（10 节、2 表、3 页）；pytest 121 passed
- 卡在哪：无
- 明天第一件事：D20 —— 复盘 20 天计划，写指标看板与瓶颈清单
- 有没有偏离计划：否
- 新增的坑：① `build_report.py` 需要带 python-docx 的运行时，项目 venv 里没有；② Desktop 实际是 `C:\Users\Lenovo\Desktop`，不是 `D:\Users\...`；③ 结项报告要覆盖 D10–D19 全部，不只是最后一天