# StoryWeave · 20 天执行计划

> **版本**：v2（D1 完成后修订）
> **修订日期**：2026-12-04
> **预算**：20 天 × 6h = 120h，按 100h 有效建设 + 20h 缓冲排

---

## 0. 当前进度

| 阶段 | 状态 |
|---|---|
| D0 文档与规划 | ✅ |
| D1 数据层（8 表 + WAL + `/healthz` + 测试 + 推送） | ✅ |
| D2 种子数据 + 阅读器静态页 + 依赖侦察 | ✅ |
| D3–D20 | 待做 |

D1 交付证据：`storyweave.db` 8 张表、`journal_mode=wal`、`pytest 1 passed`、提交 `8790d07` 已推送至 `dytortz/BRANCH-TALE`。

D2 交付证据：seed 3/7/10、`/read/graytower-n1` 200、`pytest 12 passed`、侦察结论见 `ENVIRONMENT.md` §6。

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

## 2. 四条修订原则

1. **环境风险前置**：不再「用到那天才装」。D2 收尾一次性做依赖侦察。
2. **新库先跑 smoke test，再写业务**：装不上当天处理，别等业务写一半。
3. **重排依赖顺序**：RAG 提前到 Agent 之前（Agent 要用它），Chroma 的安装风险随之前移。
4. **每天收尾变硬性动作**：`git push` + `PROGRESS.md` 5 行。

---

## 3. 环境事实（详见 `docs/ENVIRONMENT.md`）

- Python **3.12.0**（不是 3.11）
- 项目根 `D:\project-zgz\LLM\Branchtale`，venv 在项目内且**不可搬迁**
- `sqlmodel 0.0.50` / `pydantic 2.14.4` / `sqlalchemy 2.1.9` / `fastapi 0.165.1`
- datetime **必须 aware UTC**
- pip 必须带 `--disable-pip-version-check --timeout 20 -i 清华镜像`

---

## 4. 剩余 19 天（D2–D20）

| 天 | 任务 | 风险 | 卡住就砍 |
|---|---|---|---|
| D2 | 种子数据（3 节点 / 7 选择 / 10 facts / 1 处故意矛盾）；阅读器静态页；**依赖侦察 30min** | 低 | 阅读器只做正文 + 选择卡，侧栏 D5 补 |
| D3 | 假 SSE 闭环、事件契约、`reader.js` | 中（EventSource 行为） | 先用 `fetch` 读完整流，再切 EventSource |
| D4 | 真 LLM 调用 + Memory 缓存 | 中（API key / 网络） | 缓存先用假数据打通 |
| D5 | 状态侧栏 + 快照写入 | 低 | 状态先只做增改，不做高亮动画 |
| D6 | 回退 + 分支时间线（**闸门 1**） | 中 | 回退只做「跳回上一节点」，不做任意历史 |
| D7 | 作者端列表 + 表单编辑 | 低 | 只读列表也算过 |
| D8 | 审核状态机 + 多作品 | 低 | 砍多作品，保留状态机 |
| D9 | **Chroma 安装 + RAG 检索** | **高**（onnx / 体积） | Chroma 装不上 → SQLite 关键词检索兜底，接口不变 |
| D10 | Plot + Character + Conflict + Gate | 中 | 只做 Character，Plot 延到 D13 |
| D11 | RAG 评测集 + 注入模板调优 | 低 | 评测集缩到 10 条 |
| D12 | 编排层 + 埋点（**闸门 2**） | **高**（LangGraph 并行 reducer） | 只保留 pipeline 版，LangGraph 后补 |
| D13 | WorldAgent（规则优先）+ 对抗校验 | 中 | World 退回纯规则；砍对抗校验 |
| D14 | 缓存三坑 + single-flight + 降级 | 中 | 不做 Redis，只保内存 + 接口 |
| D15 | 指标卡 + 压测 + 缓存对比实验 | 低 | 压测用 20 次请求，不做并发 |
| D16 | 图谱 + 内联编辑（**闸门 3**） | 中 | 退成只读图谱 |
| D17 | 边界态（0 分支 / 断线 / 超长 / 空作品） | 低 | 只做空态与错误态 |
| D18 | 测试补齐 + **缓冲日** | — | 缓冲日用来还债 |
| D19 | 部署 + README + 架构图 + 仓库转 public | 低 | 无 |
| D20 | 演示录屏 + 白纸复盘 + 简历 | — | 无 |

---

## 5. 每天固定动作（15 分钟）

**早上开场（5 分钟）**

```powershell
cd D:\project-zgz\LLM\Branchtale
git status -sb
python -c "import app.models; print('env ok')"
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

## 6. 三个闸门

| 闸门 | 时间 | 判据 | 不通过就砍 |
|---|---|---|---|
| 1 | D6 晚 | 点击 → 出字 → 状态变 → 能回退，全绿 | 砍 D13 对抗校验、D16 编辑器 |
| 2 | D12 晚 | 一次请求产出 3 条 AgentRun + 完整 trace | 砍 WorldAgent 的 LLM 层 |
| 3 | D16 晚 | 测试是否已开始写 | 冻结功能，D17–D18 全给测试 |

---

## 7. 功能边界（不变）

**做**：多作品与切换、作者/读者模式切换、节点表单编辑与审核状态机、读者阅读进度、三 Agent（Plot/Character 真 LLM，World 规则+LLM）、Agent 对抗校验、Chroma + RAG + 评测集、指标与 trace、压测与缓存对比实验、图谱（只读 + 内联编辑）、部署与文档、25+ 测试。

**不做**：用户系统/登录/多租户、拖拽式编辑器、书签/分享/评论/移动端、自动发布。

---

## 8. 相对 v1 的 6 处变更

1. RAG 提前到 D9（原 D11）——先建检索服务，Agent 才能用
2. D9 / D12 标为高风险，各留半日缓冲
3. D2 加依赖侦察——把 Chroma / LangGraph 的安装风险提前
4. 新增「环境事实卡」——今天的坑变成文档，不再重复
5. 每天固定 `git push`——不再「最后一天统一推」
6. 每行加「卡住就砍」——从整体止损细化到单日止损

---

## 9. D20 演示脚本（先写死，边做边对齐）

1. 阅读器 → 衬线正文 + 两个选择卡片
2. 点选择 → SSE 逐字 → 侧栏状态高亮
3. 再点同一选择 → 命中缓存，秒出
4. 回退 → 时间线显示路径 → 回到上一节点
5. 切作者端 → 图谱 → 点节点看 AgentRun 与红色冲突
6. 指标卡：命中率 / P95 / 拦截数
7. 拔掉 API key 再点一次 → 降级为预写文本 + 提示
