---
name: project-progress-tracker
description: 项目进度追踪与每日计划调整助手。当用户要规划项目、记录每日工作进展、对比计划与实际进度、获得调整建议、查询 deadline 来不来得及、或者询问明天该做什么时使用。务必在用户提到"项目计划"、"进度"、"每日打卡"、"deadline"、"里程碑"、"赶不上"、"时间不够"、"调整计划"、"明天做什么"、"项目现在怎么样"、"复盘"等任一关键词时主动使用本 skill，即使用户没有明确说"用 skill"。
---

# 项目进度追踪 Skill

> **核心价值**：对比计划与实际 → 发现偏差 → 强制调整 → 聚焦关键。让你每天打卡时就立刻知道自己是否落后、落后多少、明天必须做什么。

---

## 何时使用

| 场景 | 用户触发示例 |
|---|---|
| 初始化项目 | "帮我规划一个 2 个月的网站项目"、"我要做一个毕业论文，6 月答辩" |
| 每日打卡 | "今天我完成了 X，Y 还没做完"、"记录一下今日进度" |
| 进度查询 | "我现在进度怎么样？"、"还来得及吗？" |
| 计划调整 | "我落后了，怎么办？"、"重新安排一下后面的计划" |
| 每日简报 | "明天我该做什么？"、"接下来的重点是什么？" |

---

## 数据存储位置

所有数据存放在 `data/` 目录中：

| 文件 | 说明 |
|---|---|
| `data/master_plan.json` | 项目总规划（任务列表、里程碑、关键路径） |
| `data/daily_logs/{YYYY-MM-DD}.json` | 每日打卡记录 |
| `data/progress_state.json` | 累积进度状态（自动维护，每次打卡后更新） |

---

## 核心脚本

所有脚本位于 `scripts/` 目录下，用 Python 3 执行。

### 1. `init_project.py` — 初始化项目

**用途**：规划新项目，生成 master_plan.json。

**调用方式**：
```bash
python scripts/init_project.py < plan_data.json
# 或
python scripts/init_project.py --plan-file plan_data.json
```

**输入 JSON 格式**：
```json
{
  "project_name": "项目名称",
  "start_date": "2026-05-04",
  "deadline": "2026-07-04",
  "daily_capacity_hours": 4,
  "tasks": [
    {
      "id": "T1",
      "name": "任务名称",
      "estimated_hours": 8,
      "dependencies": [],
      "priority": "high"
    }
  ],
  "milestones": [
    {
      "name": "里程碑名称",
      "date": "2026-06-01",
      "depends_on": ["T1", "T2"]
    }
  ]
}
```

### 2. `log_daily.py` — 每日打卡

**用途**：记录每日工作进展，自动刷新进度状态。

**调用方式**：
```bash
python scripts/log_daily.py \
  --date 2026-05-15 \
  --completed '[{"task_id":"T1","progress_delta":1.0,"hours_spent":3}]' \
  --in-progress '[{"task_id":"T2","progress_delta":0.4,"hours_spent":2}]' \
  --blockers "阻塞事项" \
  --mood ok \
  --notes "备注"
```

**参数说明**：
- `--date`：打卡日期，默认今天
- `--completed`：已完成的任务数组（JSON 字符串），progress_delta 表示本次增加的进度，1.0 = 完成
- `--in-progress`：进行中的任务数组
- `--blockers`：阻塞事项描述
- `--mood`：心情（ok/good/bad/tired/stressed/motivated）
- `--notes`：备注

### 3. `analyze_progress.py` — 进度分析

**用途**：重放所有打卡记录，计算累积进度、偏差和风险。

**调用方式**：
```bash
python scripts/analyze_progress.py [--today 2026-05-15]
```

### 4. `generate_briefing.py` — 生成简报

**用途**：根据当前状态生成完整的项目进度报告。

**调用方式**：
```bash
python scripts/generate_briefing.py [--today 2026-05-15] [--output-file report.md]
```

### 5. `adjust_plan.py` — 计划调整

**用途**：落后时分析差距，生成取舍建议和未来日程。

**调用方式**：
```bash
python scripts/adjust_plan.py [--today 2026-05-15] [--output-file adjustment.md]
```

---

## 工作流程（Claude 执行指南）

### 场景 A：用户首次使用，要规划新项目

1. 询问：项目目标是什么？deadline？每天能投入几小时？
2. 帮用户头脑风暴拆任务，每个任务问：估计多久？依赖哪些任务？
3. 识别里程碑节点（用户说的"评审"、"答辩"、"上线"等）
4. 构造 plan_data.json，调用 `python scripts/init_project.py < plan_data.json`
5. 给用户看完整计划，确认无误
6. 提示：「明天开始记得来打卡，我会帮你盯进度」

### 场景 B：每日打卡

1. 询问：今天完成了什么？哪些进行中？有阻塞吗？
2. 构造参数调用 `python scripts/log_daily.py ...`
3. 读取输出中的 severity 判断：
   - **on_track / slight**：输出每日简报（调用 generate_briefing.py）
   - **moderate**：输出简报 + 调整建议（调用 adjust_plan.py）
   - **severe**：直接输出警告 + 砍任务建议（调用 adjust_plan.py）
4. 按简报模板格式输出（见下方"输出模板"）

### 场景 C：用户问"我现在怎么样"

1. 调用 `python scripts/analyze_progress.py` 刷新状态
2. 如果距上次打卡 > 1 天，提醒用户先打卡
3. 调用 `python scripts/generate_briefing.py` 输出完整进度报告
4. 如果落后，主动调用 `python scripts/adjust_plan.py` 给出调整建议

---

## 输出模板

```
📊 项目进度报告 — {项目名} · 第 {N}/{总} 天

⏰ 时间进度：{x}%
✅ 任务进度：{y}%
{状态emoji} {状态描述}：{偏差天数}

━━━━━━━━━━━━━━━━━━━━━━━━━

🎯 关键路径状态：
  ✓ {任务名}（已完成）
  🔄 {任务名}（{进度}% — {评估}）
  ⏳ {任务名}（未开始 — {评估}）

📌 明日必做（按优先级）：
  1. [关键] {任务名} — {预计耗时}
  2. [关键] {任务名} — {预计耗时}
  3. {任务名} — {预计耗时}

🔥 核心关注点：
  • {关注点 1，要具体到原因和后果}
  • {关注点 2}

💡 调整建议：
  • {可执行的具体建议}

⚠️ 风险预警：
  • {风险}
```

---

## 关键规则（必须遵守）

1. **所有用户可见输出用中文**，代码用英文
2. **数据持久化**：每次操作都要落盘到 `data/` 目录
3. **路径处理**：使用相对路径，从 skill 根目录执行脚本
4. **错误兜底**：用户没初始化就打卡时，主动引导先初始化项目
5. **日期处理**：用 `date.today()`，避免硬编码
6. **输出风格强硬**：不要"建议、可以、或许"，要"必做、否则、铁定"
7. **关键路径任务在所有输出中用 `[关键]` 前缀标识**
8. **图标规范**：🏁 里程碑、✓ 已完成、🔄 进行中、⏳ 未开始、⚠️ 延期/风险

---

## 库模块（供参考）

- `scripts/lib/data_io.py` — JSON 读写工具，路径解析
- `scripts/lib/progress_math.py` — 进度计算公式（纯数学，无 I/O）
- `scripts/lib/critical_path.py` — 关键路径识别（CPM 算法）

---

## 参考文档

- `references/algorithm_details.md` — 六大算法详细说明
- `references/output_style_guide.md` — 输出风格与用词规范
