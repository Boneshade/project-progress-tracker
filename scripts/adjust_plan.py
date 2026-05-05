#!/usr/bin/env python3
"""
adjust_plan.py — 落后时的动态调整算法

Reads master_plan.json and progress_state.json, analyzes the gap,
and generates a new daily schedule with cut/trade-off suggestions.

Usage:
    python adjust_plan.py [--today 2026-05-15] [--output-file adjustment.md]
"""

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.data_io import (
    load_master_plan, load_progress_state, is_initialized
)
from lib.progress_math import (
    parse_date, calculate_remaining_hours, calculate_daily_required
)
from lib.critical_path import topological_sort


def find_parallel_groups(unfinished_tasks: list, plan_tasks: list) -> list:
    """Find sets of tasks that have no dependency conflicts and can be done in parallel.

    Uses levels: tasks at the same topological level can run in parallel.
    Returns a list of lists of task dicts.
    """
    task_map = {t["id"]: t for t in unfinished_tasks}
    task_ids = set(task_map.keys())

    # Calculate dependency depth for each task
    def get_depth(tid, visited=None):
        if visited is None:
            visited = set()
        if tid in visited:
            return 0
        visited.add(tid)
        task = task_map.get(tid)
        if not task:
            return 0
        max_dep_depth = 0
        for dep_id in task.get("dependencies", []):
            max_dep_depth = max(max_dep_depth, get_depth(dep_id, visited.copy()))
        return max_dep_depth + 1

    # Group by depth level
    levels = {}
    for tid in task_ids:
        d = get_depth(tid)
        levels.setdefault(d, []).append(task_map[tid])

    # Return groups that have at least 2 tasks (can be parallelized)
    groups = [tasks for tasks in levels.values() if len(tasks) >= 2]
    return groups


def generate_adjustment(today_str: str) -> str:
    """Generate a full adjustment plan as a markdown string."""
    if not is_initialized():
        return "❌ 项目尚未初始化。请先使用 init_project.py 创建计划。"

    plan = load_master_plan()
    state = load_progress_state()

    if state is None:
        return "❌ 尚无进度数据。请先完成一次每日打卡（log_daily.py）。"

    # Use the last_updated date from state if no explicit date provided
    today_str = today_str or state.get("last_updated", date.today().isoformat())
    today = parse_date(today_str)
    lines = []

    remaining_hours = calculate_remaining_hours(plan["tasks"], state["task_states"])
    remaining_days = max(1, (parse_date(plan["deadline"]) - today).days)
    daily_required = calculate_daily_required(remaining_hours, remaining_days)
    capacity = plan["daily_capacity_hours"]

    m = state["metrics"]

    lines.append(f"🔧 计划调整分析")
    lines.append(f"   当前偏差：{m['schedule_variance_days']:+.1f} 天")
    lines.append(f"   剩余工时：{remaining_hours:.1f} 小时")
    lines.append(f"   剩余天数：{remaining_days} 天")
    lines.append(f"   每日必需工时：{daily_required:.1f} 小时")
    lines.append(f"   每日可用工时：{capacity:.1f} 小时")

    # Identify cuttable tasks
    cuttable = []
    if daily_required > capacity * 1.05:
        lines.append("")
        lines.append(f"🛑 以当前节奏来不及。每日需要 {daily_required:.1f}h，"
                     f"但你只能投入 {capacity}h。必须做出取舍。")
        lines.append("")

        # Find low-priority, non-critical-path tasks to cut
        for task in plan["tasks"]:
            tid = task["id"]
            ts = state["task_states"].get(tid, {"progress": 0.0})
            if ts.get("progress", 0) >= 1.0:
                continue
            if not task.get("is_critical_path") and task.get("priority") == "low":
                cuttable.append(task)

        if cuttable:
            lines.append("🔪 可考虑砍掉的任务（低优先级且非关键路径）：")
            hours_saved = 0
            for task in cuttable:
                ts = state["task_states"].get(task["id"], {"progress": 0.0})
                rem = task["estimated_hours"] * (1 - ts.get("progress", 0))
                lines.append(f"  • {task['name']} — 可节省 {rem:.1f} 小时")
                hours_saved += rem

            new_required = (remaining_hours - hours_saved) / remaining_days
            lines.append(f"  砍掉后可降至每日 {new_required:.1f} 小时")
        else:
            lines.append("  （无低优先级非关键任务可砍，请考虑延长 deadline 或增加每日投入时间）")
    elif daily_required > capacity:
        lines.append("")
        lines.append("⚠️ 进度略微紧张，但可通过提高效率追回。未来一周必须每天投入更多时间。")
    else:
        lines.append("")
        lines.append("✅ 按当前节奏可以按时完成，保持现有计划即可。")

    # Generate 3-day must-do list
    lines.append("")
    lines.append("📅 未来 3 天必做清单：")

    unfinished = [t for t in plan["tasks"]
                  if state["task_states"].get(t["id"], {}).get("progress", 0) < 1.0]

    # Sort for priority: critical path, then by priority, then by dependency count
    def sort_key(t):
        is_critical = t.get("is_critical_path", False)
        priority_order = {"high": 0, "medium": 1, "low": 2}
        pri = priority_order.get(t.get("priority", "medium"), 1)
        dep_count = sum(1 for ot in plan["tasks"] if t["id"] in ot.get("dependencies", []))
        ts = state["task_states"].get(t["id"], {"progress": 0.0})
        # Tasks already started but not done get higher priority
        started = 1 if ts.get("progress", 0) > 0 else 0
        return (not is_critical, pri, -dep_count, -started, -ts.get("progress", 0))

    unfinished.sort(key=sort_key)

    # Allocate hours across 3 days
    for day_offset in range(min(3, remaining_days)):
        day_date = today + timedelta(days=day_offset + 1)
        lines.append("")
        lines.append(f"  **{day_date.isoformat()}（第 {day_offset + 1} 天）：**")

        day_hours = 0
        task_index = 0
        shown = 0
        max_capacity = capacity * 1.3  # allow slight overage for urgency
        while shown < 6 and day_hours < max_capacity and task_index < len(unfinished):
            if shown >= 6:
                break
            task = unfinished[task_index]
            task_index += 1

            ts = state["task_states"].get(task["id"], {"progress": 0.0})
            rem = task["estimated_hours"] * (1 - ts.get("progress", 0))
            if rem <= 0.05:
                continue

            # Allocate: max 60% of daily capacity per task, max remaining hours
            alloc = min(rem, max_capacity - day_hours, capacity * 0.6)
            if alloc <= 0.1:
                continue

            prefix = "[关键] " if task.get("is_critical_path") else ""
            lines.append(f"    {prefix}{task['name']} — {alloc:.1f}小时")
            day_hours += alloc
            shown += 1

        if shown == 0:
            lines.append("    （无待完成任务）")

    # Parallelizable hints
    lines.append("")
    lines.append("⚡ 可并行的任务组合（无依赖冲突）：")
    parallel_groups = find_parallel_groups(unfinished, plan["tasks"])
    if parallel_groups:
        for group in parallel_groups[:3]:
            names = " + ".join(t["name"] for t in group)
            lines.append(f"  • {names}")
    else:
        lines.append("  • 当前无可以并行的任务组合")

    # Final push
    lines.append("")
    lines.append("---")
    lines.append("")
    if daily_required > capacity:
        lines.append("💀 **核心结论：以当前节奏铁定来不及。**")
        if cuttable:
            lines.append("必须砍掉上面列出的低优先级任务，否则无法在 deadline 前交付关键成果。")
        else:
            lines.append("所有任务都是关键路径或高优先级，无法通过砍任务解决。")
            lines.append("要么每天投入更多时间，要么延长 deadline，没有第三条路。")
    else:
        lines.append("✅ 按当前节奏推进即可，但务必每天打卡跟踪偏差。")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="项目计划动态调整")
    parser.add_argument("--today", default=None,
                        help="分析日期 (YYYY-MM-DD)，默认为上次分析日期")
    parser.add_argument("--output-file", help="保存调整计划到文件（默认输出到 stdout）")
    args = parser.parse_args()

    try:
        adjustment = generate_adjustment(args.today)
        if args.output_file:
            output_path = Path(args.output_file)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(adjustment, encoding="utf-8")
            print(f"调整计划已保存至 {args.output_file}")
        else:
            print(adjustment)
    except Exception as e:
        print(f"❌ 生成调整计划失败: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
