# 环境事实卡

> 本文件记录**实测确认**的环境状态。调试前先看这里，别凭记忆猜。
> 最后更新：2026-12-04（D1 完成时）

---

## 1. 基础环境

| 项 | 值 |
|---|---|
| 操作系统 | Windows 11（DESKTOP-JD2HE5C） |
| Python | **3.12.0**（`C:\Program Files\Python312\python.exe`） |
| 注意 | 机器上还有 3.7；**没有 3.11**，不要写 `py -3.11` |
| 项目根 | `D:\project-zgz\LLM\Branchtale` |
| 虚拟环境 | `<项目根>\.venv` —— **不可搬迁**，移动项目需删除后重建 |
| IDE | PyCharm；`.idea/` 与 `*.iml` 已加入 `.gitignore` |

---

## 2. 依赖版本（实测）

| 包 | 版本 |
|---|---|
| fastapi | 0.165.1 |
| uvicorn | 0.55.0 |
| sqlmodel | **0.0.50** |
| sqlalchemy | 2.1.9 |
| pydantic | 2.14.4 |
| pydantic-settings | 2.16.4 |
| jinja2 | 3.1.6 |
| pytest | 9.2.0 |

---

## 3. 三条硬规则

### 3.1 datetime 必须带时区

`sqlmodel 0.0.50` 的 `UTCDateTime` 在写入时检查 `utcoffset()`，naive 会抛：

```
ValueError: Datetime values must have timezone information.
```

**正确写法**（`app/models.py`）：

```python
def utcnow() -> datetime:
    return datetime.now(timezone.utc)
```

**不要**再写 `.replace(tzinfo=None)`。

读取时，若数据库没有时区（SQLite 就是），sqlmodel 会自动补回 UTC。

### 3.2 pip 必须带三个参数

```powershell
python -m pip install --disable-pip-version-check --timeout 20 -i https://pypi.tuna.tsinghua.edu.cn/simple <包名>
```

- `--disable-pip-version-check`：否则装完会去 PyPI 查新版本，网络差时**卡死在这一步**
- `--timeout 20`：避免无限等
- `-i 清华镜像`：直连 PyPI 极慢

**怀疑包损坏时**（比如某个 `.py` 文件是 0 字节）：

```powershell
python -m pip install --no-cache-dir --force-reinstall <包名>
```

`--no-cache-dir` 必加，否则会从缓存里拿回同一个坏包。

### 3.3 SQLite 三条 PRAGMA

`app/db.py` 的 `connect` 事件里必须执行：

```sql
PRAGMA journal_mode=WAL;
PRAGMA busy_timeout=5000;
PRAGMA foreign_keys=ON;
```

验证：

```powershell
python -c "import sqlite3; c=sqlite3.connect('storyweave.db'); print(c.execute('pragma journal_mode').fetchone()[0], c.execute('pragma foreign_keys').fetchone()[0])"
```

期望输出 `wal 1`。

---

## 4. Git

| 项 | 值 |
|---|---|
| GitHub 账号 | `dytortz` |
| 仓库 | `git@github.com:dytortz/BRANCH-TALE.git`（私有） |
| 默认分支 | `main` |
| SSH 配置 | `~/.ssh/config` 将 `github.com` 指向 `ssh.github.com:443` |
| 身份 | `xiangwo678` / `xiangwo678@qq.com` |

**验证 SSH 是否通**：

```powershell
ssh -T git@github.com
```

正常输出 `Hi dytortz! You've successfully authenticated...`（退出码 1 是正常的）。

**若报 `Could not resolve hostname ssh.github.com`**：属于 DNS 抖动，等 30 秒重试一次即可，不要改配置。

---

## 5. 常见故障速查

| 现象 | 原因 | 处理 |
|---|---|---|
| `ImportError: cannot import name 'X' from 'pkg'` | 包文件损坏/截断 | 查该文件大小是否为 0，`--no-cache-dir` 重装 |
| `SyntaxError: invalid syntax` 指向某行 | 少等号 / 少括号 | 照 Traceback 行号改 |
| `No suitable Python runtime found` | `py -3.11` 但没装 3.11 | 改用 `py -3.12` |
| `Your connection to the server was closed unexpectedly` | 网络抖动 | 重试 |
| `pytest` 找不到 `app` | 用了 `pytest` 而非 `python -m pytest` | 换命令 |
| `database is locked` | 多个 uvicorn 抢同一个库 | 关掉多余运行窗口 |
| `fk: 0` | PRAGMA 监听未生效 | 检查 `@event.listens_for(engine, "connect")` |
| `FOREIGN KEY constraint failed`，SQL 是 `INSERT INTO choice` | ORM flush 不按外键依赖排序（无 relationship），Choice 字母序在 Node/Story 前 | 父表插入后 `session.flush()` |
| `ImportError: cannot import name X from app.xxx` | 文件建了但内容没粘/粘的是简版 | 在文件里 Ctrl+F 搜该名字，没有就补上 |

---

## 6. D2 依赖侦察结果（2026-12-06）

| 项 | 结果 | 备注 |
|---|---|---|
| chromadb | ✅ 1.5.9 | 清华镜像一次装成，无本地编译；onnxruntime 1.32.0 |
| 版本漂移 | opentelemetry-api 1.45.3 → 1.46.1；新增 numpy 2.5.5 / tokenizers / grpcio / typer / rich / requests / httpx 0.29.0 | `pip check` 干净，D1 测试仍绿 |
| 依赖规模 | 30 → 109 个包 | D19 部署体积要计入 |
| chroma 存储 + 元数据过滤 + 向量检索 | ✅ | `embedding_function=None` + 预计算向量；中文往返由断言验证 |
| chroma 默认 embedding | ✅ 可用 | all-MiniLM-L6-v2，79.3MB，24s 下载完；缓存在 %USERPROFILE%\.cache\chroma\onnx_models |
| 默认 EF 质量风险 | ⚠️ | 英文模型，中文语义弱；D9 优先中文 embedding 或 embedding API，D11 评测集对比 |
| langgraph | ✅ 1.2.25 | 附带 langchain-core 1.9.1 |
| langgraph 并行 reducer | ✅ | `Annotated[list, operator.add]` 三路扇出合并正常 |