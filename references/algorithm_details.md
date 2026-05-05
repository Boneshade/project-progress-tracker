# 算法详细说明

本文档提供 project-progress-tracker 中六个核心算法的数学描述和伪代码。

---

## A. 计划进度计算（基于工期加权）

**输入**：任务列表 `tasks`，当前日期 `today`
**输出**：计划进度 `planned_progress ∈ [0, 1]`

```
算法：
  总工时 = Σ task.estimated_hours
  计划完成工时 = 0

  对每个任务 t：
    如果 t.scheduled_end ≤ today：
      计划完成工时 += t.estimated_hours
    否则如果 t.scheduled_start ≤ today < t.scheduled_end：
      已过天数 = (today - t.scheduled_start).days + 1
      总天数 = (t.scheduled_end - t.scheduled_start).days + 1
      比例 = 已过天数 / 总天数
      计划完成工时 += t.estimated_hours * 比例

  planed_progress = 计划完成工时 / 总工时
```

**边界条件**：
- 如果总工时 = 0，返回 0
- today < scheduled_start 的任务贡献为 0
- scheduled_end ≤ today 的任务贡献为全额

---

## B. 实际进度计算

**输入**：任务列表 `tasks`，任务状态映射 `task_states`
**输出**：实际进度 `actual_progress ∈ [0, 1]`

```
算法：
  总工时 = Σ task.estimated_hours
  已完成工时 = 0

  对每个任务 t：
    progress = task_states[t.id].progress  （未记录则默认为 0）
    已完成工时 += progress * t.estimated_hours

  actual_progress = 已完成工时 / 总工时
```

---

## C. 偏差判断

**输入**：实际进度 `actual`，计划进度 `planned`
**输出**：偏差值 `variance`，偏差天数 `variance_days`，严重程度 `severity`

```
算法：
  variance = actual - planned
  variance_days = variance * total_days

  severity：
    variance ≥ -0.05           → "on_track"     进度正常
    -0.10 ≤ variance < -0.05   → "slight"       轻微落后
    -0.20 ≤ variance < -0.10   → "moderate"     明显落后，需要调整
    variance < -0.20           → "severe"       严重落后，必须重排
```

**说明**：
- `variance = 0`：进度恰好匹配计划
- `variance > 0`：领先于计划（提前完成）
- `variance < 0`：落后于计划
- `variance_days` 将比例偏差转换为天数，更直观

---

## D. 关键路径识别（CPM 简化版）

**输入**：任务列表 `tasks`，开始日期 `start_date`，总天数 `total_days`，每日工时 `capacity`
**输出**：标记了 `is_critical_path` 的任务列表

```
算法：

1. 拓扑排序（Kahn 算法）：
   构建依赖图：adj[dep_id].append(task_id)
   计算入度：in_degree[task_id] = len(dependencies)

   队列 = [所有 in_degree == 0 的任务]
   排序结果 = []

   当队列非空：
     tid = 队列.popleft()
     排序结果.append(tid)
     对于 adj[tid] 中的每个 neighbor：
       in_degree[neighbor] -= 1
       如果 in_degree[neighbor] == 0：
         队列.append(neighbor)

   如果 len(排序结果) ≠ len(tasks)：
     报错：存在循环依赖

2. 前向遍历（计算最早时间 ES/EF）：
   对排序结果中的每个 tid：
     估算天数 = ceil(task.estimated_hours / capacity)
     ES_day = max(所有依赖的 EF_day) + 1  （无依赖则为 0）
     EF_day = ES_day + 估算天数 - 1

3. 后向遍历（计算最晚时间 LS/LF）：
   反向遍历排序结果：
     估算天数 = ceil(task.estimated_hours / capacity)
     如果无后续依赖：
       LF_day = total_days - 1
     否则：
       LF_day = min(所有后继任务的 LS_day) - 1
     LS_day = LF_day - 估算天数 + 1

4. 识别关键任务：
   对每个任务：
     如果 ES_day == LS_day：
       标记为关键路径任务 (is_critical_path = true)
```

**关键路径的定义**：ES == LS 的任务，即没有浮动时间（slack = 0），任何延迟都会直接延误整个项目。

---

## E. 动态调整算法

**输入**：当前进度状态 `state`，主计划 `plan`，当前日期 `today`
**输出**：调整建议列表

```
算法：

1. 计算剩余工时：
   剩余总工时 = Σ[未完成任务 t] t.estimated_hours * (1 - progress[t])

2. 计算剩余天数：
   剩余天数 = (deadline - today).days
   如果 剩余天数 ≤ 0，报错"已超过 deadline"

3. 计算每日必需工时：
   每日必需 = 剩余总工时 / 剩余天数

4. 判断是否需要调整：
   如果 每日必需 > daily_capacity_hours：
     a. 标记可砍任务：priority = "low" 且 is_critical_path = false
     b. 找出可并行任务：处于同一拓扑层级的任务
     c. 提示用户必须取舍
   否则：
     按计划继续推进

5. 生成未来 N 天日程：
   对 day_offset ∈ [1, min(3, 剩余天数)]：
     当天已分配 = 0
     对未完成任务按优先级排序：
       如果 当天已分配 < daily_capacity_hours * 1.3：
         分配 = min(剩余工时, 剩余容量, daily_capacity_hours * 0.6)
     输出当天任务清单
```

---

## F. 核心关注点识别

**输入**：主计划 `plan`，任务状态 `task_states`，当前日期 `today`
**输出**：关注点描述列表

```
算法：
  关注点 = []

  对每个任务 t：
    progress = task_states[t.id].progress  （默认 0）

    # 规则 1：关键路径 + 落后
    如果 t.is_critical_path 且 progress < 1.0：
      应达进度 = 按任务排期计算应完成的百分比
      如果 progress < 应达进度 - 0.05：
        关注点.append("关键路径「{t.name}」落后")

    # 规则 2：里程碑依赖（7 天内）
    对每个里程碑 m：
      如果 t.id ∈ m.depends_on 且 progress < 1.0：
        days_to_ms = (m.date - today).days
        如果 0 ≤ days_to_ms ≤ 7：
          关注点.append("里程碑「{m.name}」{days_to_ms}天后到达，依赖「{t.name}」未完成")

    # 规则 3：高依赖度（≥ 2 个任务依赖它）
    被依赖数 = 统计依赖 t.id 的任务数
    如果 被依赖数 ≥ 2 且 progress < 1.0：
      关注点.append("「{t.name}」被{被依赖数}个任务依赖")

    # 规则 4：已延期 ≥ 2 天
    如果 t.scheduled_end < today 且 progress < 1.0：
      days_behind = (today - t.scheduled_end).days
      如果 days_behind ≥ 2：
        关注点.append("「{t.name}」已延期{days_behind}天")
```
