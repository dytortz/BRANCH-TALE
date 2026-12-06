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