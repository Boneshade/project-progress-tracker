#!/usr/bin/env python3
"""
analyze_progress.py — 进度分析，更新 progress_state.json

Reads master_plan.json and all daily logs, computes cumulative progress,
calculates metrics, identifies risks, and writes progress_state.json.

Usage:
    python analyze_progress.py [--today 2026-05-15]
    Or called programmatically: run_analysis(today_str) -> dict
"""

import argparse
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.data_io import (
    load_master_plan, load_all_daily_logs, save_progress_state, is_initialized
)
from lib.progress_math import (
    calculate_time_progress, calculate_planned_progress, calculate_actual_progress,
    calculate_variance, schedule_variance_days, determine_severity,
    calculate_remaining_hours, calculate_daily_required, parse_date, identify_focus_points
)


def run_analysis(today_str: str) -> dict:
    """Core analysis logic. Replays all daily logs to build cumulative task_states,
    computes all metrics, and saves progress_state.json.

    Returns the progress_state dict.
    """
    plan = load_master_plan()
    if plan is None:
        raise RuntimeError("项目未初始化，请先使用 init_project.py 创建计划")

    all_logs = load_all_daily_logs()

    # --- Build cumulative task_states by replaying logs chronologically ---
    task_states = {}
    for task in plan["tasks"]:
        tid = task["id"]
        task_states[tid] = {"progress": 0.0, "actual_hours": 0.0}

    for log_entry in all_logs:
        log_date = log_entry["date"]

        for item in log_entry.get("completed", []):
            tid = item["task_id"]
            if tid not in task_states:
                continue
            task_states[tid]["progress"] = 1.0
            task_states[tid]["completed_at"] = log_date
            task_states[tid]["actual_hours"] = (
                task_states[tid].get("actual_hours", 0) + item.get("hours_spent", 0)
            )
            if "started_at" not in task_states[tid]:
                task_states[tid]["started_at"] = log_date

        for item in log_entry.get("in_progress", []):
            tid = item["task_id"]
            if tid not in task_states:
                continue
            old_progress = task_states[tid]["progress"]
            task_states[tid]["progress"] = min(
                1.0, old_progress + item.get("progress_delta", 0)
            )
            task_states[tid]["actual_hours"] = (
                task_states[tid].get("actual_hours", 0) + item.get("hours_spent", 0)
            )
            if "started_at" not in task_states[tid]:
                task_states[tid]["started_at"] = log_date

    # --- Calculate metrics ---
    time_progress = calculate_time_progress(plan["start_date"], plan["deadline"], today_str)
    planned_progress = calculate_planned_progress(plan["tasks"], today_str)
    actual_progress = calculate_actual_progress(plan["tasks"], task_states)
    variance = calculate_variance(actual_progress, planned_progress)
    variance_days = schedule_variance_days(variance, plan["total_days"])
    severity = determine_severity(variance)

    # --- Identify current critical tasks (on critical path + not done) ---
    current_critical = [
        t["id"] for t in plan["tasks"]
        if t.get("is_critical_path") and task_states[t["id"]]["progress"] < 1.0
    ]

    # --- Identify at-risk milestones ---
    at_risk = []
    today = parse_date(today_str)
    for ms in plan.get("milestones", []):
        ms_date = parse_date(ms["date"])
        for dep_id in ms.get("depends_on", []):
            state = task_states.get(dep_id, {"progress": 0.0})
            if state["progress"] >= 1.0:
                continue

            dep_task = next((t for t in plan["tasks"] if t["id"] == dep_id), None)
            if dep_task is None:
                continue

            remaining_hours = dep_task["estimated_hours"] * (1 - state["progress"])
            days_needed = max(1, int(round(remaining_hours / plan["daily_capacity_hours"])))
            est_completion = today + timedelta(days=days_needed)

            if est_completion > ms_date:
                if ms["id"] not in at_risk:
                    at_risk.append(ms["id"])
                break

    # --- Assemble state ---
    state = {
        "last_updated": today_str,
        "current_day_index": (today - parse_date(plan["start_date"])).days,
        "task_states": task_states,
        "metrics": {
            "time_progress": round(time_progress, 3),
            "planned_progress": round(planned_progress, 3),
            "actual_progress": round(actual_progress, 3),
            "schedule_variance_days": round(variance_days, 1),
            "is_behind": variance < 0,
            "behind_severity": severity
        },
        "current_critical_tasks": current_critical,
        "at_risk_milestones": at_risk
    }

    save_progress_state(state)
    return state


def main():
    parser = argparse.ArgumentParser(description="分析项目进度")
    parser.add_argument("--today", default=date.today().isoformat(),
                        help="分析日期 (YYYY-MM-DD)，默认为今天")
    args = parser.parse_args()

    try:
        if not is_initialized():
            print("❌ 项目尚未初始化，请先用 '帮我规划项目' 创建计划", file=sys.stderr)
            sys.exit(1)

        state = run_analysis(args.today)
        m = state["metrics"]
        print(f"✅ 进度分析完成 (更新于 {state['last_updated']})")
        print(f"   时间进度: {m['time_progress']*100:.1f}% | 任务进度: {m['actual_progress']*100:.1f}%")
        print(f"   偏差: {m['schedule_variance_days']:+.1f} 天 | 状态: {m['behind_severity']}")
        if state["current_critical_tasks"]:
            critical_names = [
                next(t["name"] for t in load_master_plan()["tasks"] if t["id"] == ctid)
                for ctid in state["current_critical_tasks"]
            ]
            print(f"   关键路径待完成: {' → '.join(critical_names)}")
        if state["at_risk_milestones"]:
            print(f"   风险里程碑: {', '.join(state['at_risk_milestones'])}")
    except RuntimeError as e:
        print(f"❌ {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
