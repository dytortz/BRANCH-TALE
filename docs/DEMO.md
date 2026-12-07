# 演示脚本（本地）

## 1. 起服务

```powershell
cd D:\project-zgz\LLM\Branchtale
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

等 3 秒，访问 `http://127.0.0.1:8000/healthz` 应返回 200。

## 2. 三分钟演示路线

| 步骤 | 地址 | 说明 |
|---|---|---|
| 1 | `http://127.0.0.1:8000/` | 入口页：故事、已发布章节数、统计 |
| 2 | `http://127.0.0.1:8000/read/<第1章节点>` | 读者端：正文、选择、侧栏状态、撤回 |
| 3 | 连点「继续」 | 第 1 章 → 最后共享章（约 50 步） |
| 4 | 最后一次选择 | 三个带「代价：」的结局选项 |
| 5 | 任一结局 | 结局卡：结局名、余味、失去/保住 |
| 6 | `http://127.0.0.1:8000/endings` | 按作品分组的结局清单，「已抵达」标记 |
| 7 | `http://127.0.0.1:8000/author` | 作者端：作品、章节、AI 起草、发布状态机 |

演示书（《灰塔·五十六章》）第 1 章节点 id 可用：

```powershell
.\.venv\Scripts\python.exe -c "import sqlite3; c=sqlite3.connect('storyweave.db'); print(c.execute(\"select node_id from chapter where story_id='92ed4c4d2d5c41f9be16c8fd2e0d08e1' and number=1\").fetchone()[0])"
```

## 3. 自动化验收（可选）

```powershell
# 从入口一路走到结局，打印步数与结局名
python -m app.cli eval --story 92ed4c4d2d5c41f9be16c8fd2e0d08e1 --out reports/demo.md
```

读者端 walk 脚本：

```powershell
.\.venv\Scripts\python.exe scripts\walk.py 92ed4c4d2d5c41f9be16c8fd2e0d08e1
```

## 4. 常见问题

- **端口被占**：`Get-NetTCPConnection -LocalPort 8000` 找到进程，或换 `--port 8001`；
- **读者端 404**：节点未发布；到作者端「章节 / 生成」走发布状态机；
- **结局不可达**：检查 `chapter` 表是否「共享章在前、结局章在后」；`save_plan` 已强制排序，历史数据可用 `scripts/repair_order.py` 修复；
- **生成很慢/失败**：`llm_timeout_s` 调大；长章建议 `--words 4200`，别一次超过 8192 token。
