"""
critical_path.py — 关键路径识别 (CPM)

Implements a simplified Critical Path Method:
1. Topological sort (Kahn's algorithm)
2. Forward pass (Earliest Start/Finish)
3. Backward pass (Latest Start/Finish)
4. Identify critical tasks (ES == LS)
5. Schedule tasks to dates
"""

import math
from collections import defaultdict, deque
from datetime import date, timedelta
from typing import Optional


def parse_date(date_str: str) -> date:
    """Parse ISO date string to date object."""
    from datetime import datetime
    return datetime.strptime(date_str, "%Y-%m-%d").date()


def topological_sort(tasks: list) -> list:
    """Kahn's algorithm: return task IDs in topological order.

    Raises ValueError if a dependency cycle is detected.
    """
    task_map = {t["id"]: t for t in tasks}
    in_degree = {t["id"]: 0 for t in tasks}
    adj = defaultdict(list)

    for t in tasks:
        for dep_id in t.get("dependencies", []):
            if dep_id not in task_map:
                raise ValueError(f"任务「{t['name']}」依赖了不存在的任务 ID: {dep_id}")
            adj[dep_id].append(t["id"])
            in_degree[t["id"]] += 1

    queue = deque([tid for tid, deg in in_degree.items() if deg == 0])
    sorted_ids = []

    while queue:
        tid = queue.popleft()
        sorted_ids.append(tid)
        for neighbor in adj[tid]:
            in_degree[neighbor] -= 1
            if in_degree[neighbor] == 0:
                queue.append(neighbor)

    if len(sorted_ids) != len(tasks):
        raise ValueError("任务依赖中存在循环，无法计算关键路径。请检查任务依赖关系。")

    return sorted_ids


def _duration_days(estimated_hours: float, daily_capacity: float) -> int:
    """How many calendar days a task needs given daily capacity."""
    return max(1, math.ceil(estimated_hours / daily_capacity))


def forward_pass(tasks: list, sorted_ids: list, start_date_str: str,
                 daily_capacity: float) -> dict:
    """Compute Earliest Start day and Earliest Finish day for each task.

    Returns dict: {task_id: {"es_day": int, "ef_day": int}}
    Days are offsets from start_date (0-indexed).
    """
    task_map = {t["id"]: t for t in tasks}
    ef_dict = {}  # task_id -> ef_day (finish day offset)

    for tid in sorted_ids:
        task = task_map[tid]
        duration = _duration_days(task["estimated_hours"], daily_capacity)

        # ES = max(EF of all dependencies), 0 if no deps
        es_day = 0
        for dep_id in task.get("dependencies", []):
            if dep_id in ef_dict:
                es_day = max(es_day, ef_dict[dep_id] + 1)  # start day after dep finishes

        ef_day = es_day + duration - 1
        ef_dict[tid] = ef_day

    return ef_dict


def backward_pass(tasks: list, sorted_ids: list, ef_dict: dict,
                  total_days: int, daily_capacity: float) -> dict:
    """Compute Latest Finish and Latest Start days.

    Returns dict: {task_id: {"ls_day": int, "lf_day": int}}
    """
    task_map = {t["id"]: t for t in tasks}

    # Build reverse dependency: who depends on me?
    reverse_deps = defaultdict(list)
    for t in tasks:
        for dep_id in t.get("dependencies", []):
            reverse_deps[dep_id].append(t["id"])

    # Start from the actual project finish (max EF of all tasks)
    project_finish = max(ef_dict.values()) if ef_dict else total_days - 1

    lf_dict = {}  # task_id -> lf_day
    ls_dict = {}  # task_id -> ls_day

    for tid in reversed(sorted_ids):
        duration = _duration_days(task_map[tid]["estimated_hours"], daily_capacity)
        dependents = reverse_deps.get(tid, [])

        # LF = min(LS of all dependents), or project_finish if no dependents
        if dependents:
            lf_day = min(ls_dict[d][0] - 1 for d in dependents if d in ls_dict)
        else:
            lf_day = project_finish

        ls_day = lf_day - duration + 1
        ls_dict[tid] = (ls_day, lf_day)
        lf_dict[tid] = lf_day

    return ls_dict


def identify_critical_tasks(tasks: list, ef_dict: dict, ls_dict: dict,
                            daily_capacity: float) -> list:
    """Return list of task IDs where ES == LS (i.e., ES_day == LS_day)."""
    task_map = {t["id"]: t for t in tasks}
    critical_ids = []

    for t in tasks:
        tid = t["id"]
        if tid not in ef_dict or tid not in ls_dict:
            continue

        # ES_day = EF_day - duration + 1
        duration = _duration_days(t["estimated_hours"], daily_capacity)
        es_day = ef_dict[tid] - duration + 1
        ls_day = ls_dict[tid][0]

        if es_day == ls_day:
            critical_ids.append(tid)

    return critical_ids


def schedule_tasks(tasks: list, sorted_ids: list, start_date_str: str,
                   daily_capacity: float, critical_ids: list) -> dict:
    """Assign scheduled_start and scheduled_end dates to each task.

    Critical path tasks get earliest possible slots.
    Non-critical tasks fill remaining capacity.

    Returns dict: {task_id: {"scheduled_start": "YYYY-MM-DD", "scheduled_end": "YYYY-MM-DD"}}
    """
    task_map = {t["id"]: t for t in tasks}
    start_date = parse_date(start_date_str)

    # Track daily load
    daily_load = defaultdict(float)
    schedules = {}

    for tid in sorted_ids:
        task = task_map[tid]
        duration = _duration_days(task["estimated_hours"], daily_capacity)
        daily_hours_allocation = task["estimated_hours"] / duration

        # Calculate earliest possible start day
        earliest_start = 0
        for dep_id in task.get("dependencies", []):
            if dep_id in schedules:
                dep_end = schedules[dep_id]["end_day"]
                earliest_start = max(earliest_start, dep_end + 1)

        # Find a slot
        if tid in critical_ids:
            # Critical tasks: take earliest slot, no capacity check
            start_day = earliest_start
        else:
            # Non-critical: find first available slot after earliest_start
            start_day = _find_slot(daily_load, earliest_start, duration,
                                   daily_hours_allocation, daily_capacity)

        # Mark hours
        for d in range(start_day, start_day + duration):
            daily_load[d] += daily_hours_allocation

        end_day = start_day + duration - 1
        schedules[tid] = {
            "start_day": start_day,
            "end_day": end_day,
            "scheduled_start": (start_date + timedelta(days=start_day)).isoformat(),
            "scheduled_end": (start_date + timedelta(days=end_day)).isoformat(),
        }

    return schedules


def _find_slot(daily_load: dict, earliest: int, duration_days: int,
               hours_per_day: float, capacity: float) -> int:
    """Find the first contiguous slot of 'duration_days' where cumulative load <= capacity."""
    day = earliest
    max_search = earliest + 1000  # safety limit

    while day < max_search:
        can_fit = True
        for d in range(day, day + duration_days):
            if daily_load.get(d, 0) + hours_per_day > capacity * 1.1:  # slight tolerance
                can_fit = False
                break
        if can_fit:
            return day
        day += 1

    # Fallback: just schedule at earliest_start if no gap found
    return earliest


def mark_critical_path(plan: dict) -> dict:
    """Run the full CPM pipeline on a plan.

    Sets is_critical_path on each task, assigns scheduled_start/end.
    Returns the modified plan dict.
    """
    tasks = plan["tasks"]
    start_date = plan["start_date"]
    total_days = plan["total_days"]
    daily_capacity = plan["daily_capacity_hours"]

    if not tasks:
        return plan

    # 1. Topological sort
    sorted_ids = topological_sort(tasks)

    # 2. Forward pass
    ef_dict = forward_pass(tasks, sorted_ids, start_date, daily_capacity)

    # 3. Backward pass
    ls_dict = backward_pass(tasks, sorted_ids, ef_dict, total_days, daily_capacity)

    # 4. Identify critical tasks
    critical_ids = identify_critical_tasks(tasks, ef_dict, ls_dict, daily_capacity)

    # 5. Schedule tasks
    schedules = schedule_tasks(tasks, sorted_ids, start_date, daily_capacity, critical_ids)

    # 6. Update task properties
    for task in tasks:
        tid = task["id"]
        task["is_critical_path"] = tid in critical_ids
        if tid in schedules:
            sched = schedules[tid]
            task["scheduled_start"] = sched["scheduled_start"]
            task["scheduled_end"] = sched["scheduled_end"]

    return plan
