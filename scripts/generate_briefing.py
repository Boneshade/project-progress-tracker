#!/usr/bin/env python3
"""
generate_briefing.py — 生成每日简报

Reads master_plan.json and progress_state.json, produces a markdown report
following the §2.4 template from the spec.

Usage:
    python generate_briefing.py [--today 2026-05-15] [--output-file report.md]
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
    parse_date, identify_focus_points, evaluate_task_status,
    calculate_remaining_hours, calculate_daily_required
)


def build_tomorrow_list(plan: dict, state: dict, today_str: str) -> list:
    """Generate prioritized task list for tomorrow."""
    tomorrow = (parse_date(today_str) + timedelta(days=1)).isoformat()
    remaining_days = max(1, (parse_date(plan["deadline"]) - parse_date(tomorrow)).days + 1)

    items = []
    task_states = state["task_states"]

    for task in plan["tasks"]:
        tid = task["id"]
        ts = task_states.get(tid, {"progress": 0.0})
        progress = ts.get("progress", 0.0)
        if progress >= 1.0:
            continue

        remaining_hours = task["estimated_hours"] * (1 - progress)
        hours_tomorrow = min(remaining_hours, remaining_hours / remaining_days * 1.2)
        hours_tomorrow = round(hours_tomorrow, 1)

        if hours_tomorrow <= 0.1:
            continue

        items.append({
            "id": tid,
            "name": task["name"],
            "is_critical": task.get("is_critical_path", False),
            "priority": task.get("priority", "medium"),
            "estimated_hours_today": hours_tomorrow,
            "remaining_hours": remaining_hours,
            "dependencies": task.get("dependencies", [])
        })

    # Sort: critical first, then priority, then remaining hours descending
    priority_order = {"high": 0, "medium": 1, "low": 2}
    items.sort(key=lambda x: (
        not x["is_critical"],
        priority_order.get(x["priority"], 1),
        -x["remaining_hours"]
    ))
    return items


def generate_suggestions(plan: dict, state: dict, today_str: str) -> list:
    """Generate actionable suggestions based on current state."""
    m = state["metrics"]
    suggestions = []

    severity = m["behind_severity"]
    if severity == "severe":
        remaining_hours = calculate_remaining_hours(plan["tasks"], state["task_states"])
        remaining_days = max(1, (parse_date(plan["deadline"]) - parse_date(today_str)).days)
        daily_required = calculate_daily_required(remaining_hours, remaining_days)
        suggestions.append(
            f"每日必需工时 {daily_required:.1f}h，远超你的可用时间 {plan['daily_capacity_hours']}h。"
            f"必须立刻砍掉低优先级任务或延长 deadline，否则铁定无法交付"
        )

        # Find cuttable tasks
        cuttable = [t for t in plan["tasks"]
                    if state["task_states"].get(t["id"], {}).get("progress", 0) < 1.0
                    and not t.get("is_critical_path")
                    and t.get("priority") == "low"]
        if cuttable:
            names = "、".join(t["name"] for t in cuttable[:3])
            suggestions.append(f"建议砍掉: {names}")
    elif severity == "moderate":
        suggestions.append(
            "进度已经落后，未来一周必须每天投入计划工时的 1.2 倍以上才能追回来"
        )
        suggestions.append(
            "将低优先级的非关键路径任务推到后期，集中火力攻克关键路径"
        )

    # Check for tasks that haven't started but should have
    today = parse_date(today_str)
    for task in plan["tasks"]:
        ts = state["task_states"].get(task["id"], {"progress": 0.0})
        if ts.get("progress", 0) == 0 and task.get("scheduled_start"):
            s_start = parse_date(task["scheduled_start"])
            if (today - s_start).days >= 3:
                suggestions.append(
                    f"「{task['name']}」原定 {task['scheduled_start']} 开始，已延迟 "
                    f"{(today - s_start).days} 天，必须立即启动"
                )

    if not suggestions:
        suggestions.append("保持当前节奏，按计划推进即可")

    return suggestions


def generate_risk_warnings(plan: dict, state: dict, today_str: str) -> list:
    """Generate risk warnings."""
    risks = []
    today = parse_date(today_str)

    for ms in plan.get("milestones", []):
        ms_date = parse_date(ms["date"])
        days_to_ms = (ms_date - today).days
        if days_to_ms < 0:
            continue

        at_risk_deps = []
        for dep_id in ms.get("depends_on", []):
            ts = state["task_states"].get(dep_id, {"progress": 0.0})
            if ts.get("progress", 0) < 1.0:
                dep_task = next((t for t in plan["tasks"] if t["id"] == dep_id), None)
                if dep_task:
                    remaining = dep_task["estimated_hours"] * (1 - ts.get("progress", 0))
                    days_needed = max(1, int(round(remaining / plan["daily_capacity_hours"])))
                    est_done = today + timedelta(days=days_needed)
                    if est_done > ms_date:
                        at_risk_deps.append(dep_task["name"])
        if at_risk_deps:
            deps_str = "、".join(at_risk_deps)
            risks.append(
                f"🏁 里程碑「{ms['name']}」在 {days_to_ms} 天后（{ms['date']}），"
                f"依赖的任务「{deps_str}」预计无法按时完成"
            )

    # Check critical path tasks at risk
    for task in plan["tasks"]:
        if not task.get("is_critical_path"):
            continue
        ts = state["task_states"].get(task["id"], {"progress": 0.0})
        if ts.get("progress", 0) >= 1.0:
            continue
        status = evaluate_task_status(task, ts, today_str)
        if "延期" in status or "严重不足" in status:
            risks.append(f"关键路径「{task['name']}」: {status}")

    return risks


def generate_briefing(today_str: str) -> str:
    """Generate a full progress briefing as a markdown string.

    Returns the briefing text.
    """
    if not is_initialized():
        return "❌ 项目尚未初始化。请先使用 init_project.py 创建计划。"

    plan = load_master_plan()
    state = load_progress_state()

    if state is None:
        return "❌ 尚无进度数据。请先完成一次每日打卡（log_daily.py）。"

    # Use the last_updated date from state if no explicit date provided
    today_str = today_str or state.get("last_updated", date.today().isoformat())

    lines = []
    m = state["metrics"]
    total_days = plan["total_days"]
    day_index = state["current_day_index"]

    # --- Header ---
    lines.append(f"📊 项目进度报告 — {plan['project_name']} · 第 {day_index + 1}/{total_days} 天")
    lines.append("")
    lines.append(f"⏰ 时间进度：{m['time_progress']*100:.1f}%")
    lines.append(f"✅ 任务进度：{m['actual_progress']*100:.1f}%")

    severity_emoji = {"on_track": "✅", "slight": "⚠️", "moderate": "🔶", "severe": "🔴"}
    severity_desc = {
        "on_track": "进度正常",
        "slight": "轻微落后",
        "moderate": "明显落后，必须调整",
        "severe": "严重落后，必须重排"
    }
    variance_days = m["schedule_variance_days"]
    emoji = severity_emoji.get(m["behind_severity"], "⚠️")
    desc = severity_desc.get(m["behind_severity"], "未知")
    if variance_days >= 0:
        status_line = f"{emoji} {desc}：领先 {abs(variance_days):.1f} 天"
    else:
        status_line = f"{emoji} {desc}：落后 {abs(variance_days):.1f} 天"
    lines.append(status_line)
    lines.append("")
    lines.append("━━━━━━━━━━━━━━━━━━━━━━━━━")
    lines.append("")

    # --- Critical Path Status ---
    lines.append("🎯 关键路径状态：")
    has_critical = False
    for task in plan["tasks"]:
        if not task.get("is_critical_path"):
            continue
        has_critical = True
        ts = state["task_states"].get(task["id"], {"progress": 0.0})
        progress = ts.get("progress", 0.0)
        if progress >= 1.0:
            lines.append(f"  ✓ {task['name']}（已完成）")
        elif progress > 0:
            assessment = evaluate_task_status(task, ts, today_str)
            lines.append(f"  🔄 {task['name']}（{progress*100:.0f}% — {assessment}）")
        else:
            assessment = evaluate_task_status(task, ts, today_str)
            lines.append(f"  ⏳ {task['name']}（未开始 — {assessment}）")
    if not has_critical:
        lines.append("  （无关键路径任务或全部已完成）")

    lines.append("")

    # --- Tomorrow's Must-Do ---
    lines.append("📌 明日必做（按优先级）：")
    must_do = build_tomorrow_list(plan, state, today_str)
    if must_do:
        shown = 0
        for item in must_do:
            if shown >= 5:
                break
            prefix = "[关键] " if item["is_critical"] else ""
            lines.append(f"  {shown + 1}. {prefix}{item['name']} — {item['estimated_hours_today']}小时")
            shown += 1
    else:
        lines.append("  🎉 所有任务已完成！")

    lines.append("")

    # --- Focus Points ---
    lines.append("🔥 核心关注点：")
    focus_items = identify_focus_points(plan, state["task_states"], today_str)
    if focus_items:
        for item in focus_items:
            lines.append(f"  • {item}")
    else:
        lines.append("  • 目前无特殊关注点，继续保持当前节奏")

    lines.append("")

    # --- Suggestions ---
    lines.append("💡 调整建议：")
    suggestions = generate_suggestions(plan, state, today_str)
    for s in suggestions[:4]:
        lines.append(f"  • {s}")

    lines.append("")

    # --- Risk Warnings ---
    lines.append("⚠️ 风险预警：")
    risks = generate_risk_warnings(plan, state, today_str)
    if risks:
        for r in risks[:5]:
            lines.append(f"  • {r}")
    else:
        lines.append("  • 目前无重大风险")

    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="生成项目进度简报")
    parser.add_argument("--today", default=None,
                        help="简报日期 (YYYY-MM-DD)，默认为上次分析日期")
    parser.add_argument("--output-file", help="保存简报到文件（默认输出到 stdout）")
    args = parser.parse_args()

    try:
        briefing = generate_briefing(args.today)
        if args.output_file:
            output_path = Path(args.output_file)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(briefing, encoding="utf-8")
            print(f"简报已保存至 {args.output_file}")
        else:
            print(briefing)
    except Exception as e:
        print(f"❌ 生成简报失败: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
