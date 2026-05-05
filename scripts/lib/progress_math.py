"""
progress_math.py — 进度计算公式

Pure computation module: no file I/O, no side effects.
All functions receive data as parameters and return computed values.
"""

from datetime import date, datetime, timedelta
from typing import Optional


def parse_date(date_str: str) -> date:
    """Parse an ISO date string (YYYY-MM-DD) to a date object."""
    return datetime.strptime(date_str, "%Y-%m-%d").date()


def days_between(d1: str, d2: str) -> int:
    """Return (d2 - d1) in days."""
    return (parse_date(d2) - parse_date(d1)).days


def calculate_time_progress(start_date: str, deadline: str, today_str: str) -> float:
    """Calculate how much time has elapsed as a fraction of total.

    Returns a float in [0, 1].
    """
    total = days_between(start_date, deadline)
    if total <= 0:
        return 0.0
    elapsed = days_between(start_date, today_str)
    return max(0.0, min(1.0, elapsed / total))


def _task_duration_days(task: dict, daily_capacity: float) -> int:
    """Estimate how many days a task needs given daily capacity."""
    return max(1, int(round(task["estimated_hours"] / daily_capacity)))


def calculate_planned_progress(tasks: list, today_str: str) -> float:
    """Calculate planned progress based on task schedules and today's date.

    Sum of: for tasks with scheduled_end <= today → full hours
            for tasks in progress → prorated hours
    Divided by total hours.
    """
    total_hours = sum(t["estimated_hours"] for t in tasks)
    if total_hours == 0:
        return 0.0

    today = parse_date(today_str)
    planned_hours = 0.0

    for task in tasks:
        if not task.get("scheduled_start") or not task.get("scheduled_end"):
            continue
        s_start = parse_date(task["scheduled_start"])
        s_end = parse_date(task["scheduled_end"])
        duration = max(1, (s_end - s_start).days + 1)

        if s_end <= today:
            # Task should be complete
            planned_hours += task["estimated_hours"]
        elif s_start <= today < s_end:
            # Task is in progress, prorate by days elapsed
            days_in = (today - s_start).days + 1
            fraction = days_in / duration
            planned_hours += task["estimated_hours"] * fraction
        # else: task hasn't started yet → 0

    return planned_hours / total_hours


def calculate_actual_progress(tasks: list, task_states: dict) -> float:
    """Calculate actual progress based on cumulative task progress.

    Sum of: task.progress * task.estimated_hours / total_hours.
    """
    total_hours = sum(t["estimated_hours"] for t in tasks)
    if total_hours == 0:
        return 0.0

    completed_hours = 0.0
    for task in tasks:
        tid = task["id"]
        state = task_states.get(tid, {"progress": 0.0})
        completed_hours += state.get("progress", 0.0) * task["estimated_hours"]

    return completed_hours / total_hours


def calculate_variance(actual_progress: float, planned_progress: float) -> float:
    """Difference between actual and planned progress."""
    return actual_progress - planned_progress


def schedule_variance_days(variance: float, total_days: int) -> float:
    """Convert progress variance to estimated days ahead/behind."""
    return variance * total_days


def determine_severity(variance: float) -> str:
    """Classify how far behind/on-track the project is.

    Returns one of: "on_track", "slight", "moderate", "severe"
    """
    if variance >= -0.05:
        return "on_track"
    elif variance >= -0.10:
        return "slight"
    elif variance >= -0.20:
        return "moderate"
    else:
        return "severe"


def calculate_remaining_hours(tasks: list, task_states: dict) -> float:
    """Sum of remaining hours across all unfinished tasks."""
    remaining = 0.0
    for task in tasks:
        tid = task["id"]
        state = task_states.get(tid, {"progress": 0.0})
        progress = state.get("progress", 0.0)
        remaining += task["estimated_hours"] * (1.0 - progress)
    return remaining


def calculate_daily_required(remaining_hours: float, remaining_days: int) -> float:
    """Calculate required daily hours to finish on time."""
    if remaining_days <= 0:
        return float("inf")
    return remaining_hours / remaining_days


def evaluate_task_status(task: dict, state_entry: dict, today_str: str) -> str:
    """Return a forceful Chinese assessment of a task's status.

    Used by briefing and adjustment scripts.
    """
    progress = state_entry.get("progress", 0.0)
    scheduled_end = task.get("scheduled_end", "")
    today = parse_date(today_str)

    if progress >= 1.0:
        return "已完成"

    if not scheduled_end:
        return "未排期，尽快启动"

    end_date = parse_date(scheduled_end)
    days_left = (end_date - today).days

    if days_left < 0:
        return f"已延期 {abs(days_left)} 天，必须在今天内完成"
    elif days_left == 0:
        return "今天必须完成"
    elif days_left <= 2:
        return f"仅剩 {days_left} 天，必须全力推进"
    elif progress == 0 and days_left <= 3:
        return f"尚未开始但 deadline 在 {days_left} 天后，风险极高，立即启动"
    elif progress == 0:
        return f"尚未开始，{days_left} 天后截止，尽快启动"
    elif progress < 0.5 and days_left <= 3:
        return f"进度仅 {progress*100:.0f}%，{days_left} 天后截止，严重不足"
    else:
        return f"进度 {progress*100:.0f}%，{days_left} 天后截止"


def identify_focus_points(plan: dict, task_states: dict, today_str: str) -> list:
    """Identify tasks that need special attention.

    Rules (from spec §2.3.F):
    1. On critical path AND behind schedule
    2. Blocking a milestone within 7 days
    3. Has >= 2 other tasks depending on it
    4. Already delayed or will be delayed by >= 2 days
    """
    today = parse_date(today_str)
    focus_items = []

    for task in plan.get("tasks", []):
        tid = task["id"]
        state = task_states.get(tid, {"progress": 0.0})
        progress = state.get("progress", 0.0)

        # Rule 1: Critical path + behind
        if task.get("is_critical_path") and progress < 1.0:
            planned_pct = _planned_for_single_task(task, today_str)
            if progress < planned_pct - 0.05:
                focus_items.append(
                    f"关键路径任务「{task['name']}」进度落后（当前 {progress*100:.0f}%，"
                    f"应达 {planned_pct*100:.0f}%），直接影响最终交付"
                )

        # Rule 2: Milestone dependency within 7 days
        for ms in plan.get("milestones", []):
            if tid in ms.get("depends_on", []) and progress < 1.0:
                days_to_ms = (parse_date(ms["date"]) - today).days
                if 0 <= days_to_ms <= 7:
                    focus_items.append(
                        f"🏁 里程碑「{ms['name']}」将在 {days_to_ms} 天后到达，"
                        f"其依赖的「{task['name']}」尚未完成"
                    )

        # Rule 3: High dependency count
        dependent_count = sum(1 for t in plan.get("tasks", []) if tid in t.get("dependencies", []))
        if dependent_count >= 2 and progress < 1.0:
            focus_items.append(
                f"「{task['name']}」被 {dependent_count} 个任务依赖，必须优先完成以解锁后续工作"
            )

        # Rule 4: Already delayed >= 2 days
        if task.get("scheduled_end") and progress < 1.0:
            end_date = parse_date(task["scheduled_end"])
            days_behind = (today - end_date).days
            if days_behind >= 2:
                focus_items.append(f"「{task['name']}」已延期 {days_behind} 天")

    return focus_items


def _planned_for_single_task(task: dict, today_str: str) -> float:
    """Calculate expected progress for a single task based on its schedule."""
    if not task.get("scheduled_start") or not task.get("scheduled_end"):
        return 0.0

    today = parse_date(today_str)
    s_start = parse_date(task["scheduled_start"])
    s_end = parse_date(task["scheduled_end"])

    if today < s_start:
        return 0.0
    if today >= s_end:
        return 1.0

    duration = max(1, (s_end - s_start).days + 1)
    days_in = (today - s_start).days + 1
    return days_in / duration
