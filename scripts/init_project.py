#!/usr/bin/env python3
"""
init_project.py — 初始化项目，生成 master_plan.json

Usage:
    python init_project.py --plan-file plan_data.json
    python init_project.py < plan_data.json  (reads from stdin)
"""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

# Add lib to import path
sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.data_io import save_master_plan
from lib.critical_path import mark_critical_path, parse_date


def validate_plan_data(plan: dict):
    """Validate required fields. Raises ValueError with Chinese message on failure."""
    # Required top-level fields
    required_fields = ["project_name", "start_date", "deadline", "tasks", "daily_capacity_hours"]
    for field in required_fields:
        if field not in plan or not plan[field]:
            raise ValueError(f"缺少必填字段: {field}")

    if not isinstance(plan["tasks"], list) or len(plan["tasks"]) == 0:
        raise ValueError("tasks 必须是一个非空列表")

    # Validate dates
    start = parse_date(plan["start_date"])
    end = parse_date(plan["deadline"])
    if end <= start:
        raise ValueError(f"deadline ({plan['deadline']}) 必须晚于开始日期 ({plan['start_date']})")

    if plan["daily_capacity_hours"] <= 0:
        raise ValueError("daily_capacity_hours 必须大于 0")

    # Validate each task
    task_ids = set()
    for i, task in enumerate(plan["tasks"]):
        if "name" not in task or not task["name"]:
            raise ValueError(f"第 {i+1} 个任务缺少 name")
        if "estimated_hours" not in task or task["estimated_hours"] <= 0:
            raise ValueError(f"任务「{task.get('name', '未命名')}」的 estimated_hours 必须大于 0")
        if "priority" not in task:
            task["priority"] = "medium"
        if task["priority"] not in ("high", "medium", "low"):
            raise ValueError(f"任务「{task['name']}」的 priority 必须是 high/medium/low，当前为: {task['priority']}")

        # Auto-assign ID if missing
        if "id" not in task:
            task["id"] = f"T{i+1}"

        if task["id"] in task_ids:
            raise ValueError(f"任务 ID 重复: {task['id']}")
        task_ids.add(task["id"])

        if "dependencies" not in task:
            task["dependencies"] = []
        if "notes" not in task:
            task["notes"] = ""

    # Validate milestone IDs
    if "milestones" not in plan:
        plan["milestones"] = []

    for i, ms in enumerate(plan["milestones"]):
        if "id" not in ms:
            ms["id"] = f"M{i+1}"
        if "name" not in ms or not ms["name"]:
            raise ValueError(f"里程碑 {ms.get('id', '未命名')} 缺少 name")
        if "date" not in ms:
            raise ValueError(f"里程碑「{ms['name']}」缺少 date")
        if "depends_on" not in ms:
            ms["depends_on"] = []

        # Validate dependencies reference real task IDs
        for dep_id in ms["depends_on"]:
            if dep_id not in task_ids:
                raise ValueError(
                    f"里程碑「{ms['name']}」依赖了不存在的任务 ID: {dep_id}"
                )


def print_summary(plan: dict, critical_ids: list):
    """Print a Chinese summary of the project plan."""
    name = plan["project_name"]
    start = plan["start_date"]
    end = plan["deadline"]
    total = plan["total_days"]
    daily = plan["daily_capacity_hours"]
    num_tasks = len(plan["tasks"])
    num_milestones = len(plan.get("milestones", []))

    # Build critical path chain
    critical_tasks = [t for t in plan["tasks"] if t["id"] in critical_ids]
    critical_chain = " → ".join(t["name"] for t in critical_tasks)

    print()
    print(f"✅ 项目「{name}」已初始化")
    print()
    print(f"📅 时间跨度：{start} → {end}，共 {total} 天")
    print(f"⏰ 每日投入：{daily} 小时")
    print(f"📋 任务总数：{num_tasks} 个")
    print(f"🎯 关键路径：{critical_chain}")
    print(f"🏁 里程碑：{num_milestones} 个", end="")
    if num_milestones > 0:
        ms_details = []
        for ms in plan["milestones"]:
            ms_details.append(f"{ms['id']}: {ms['date']} {ms['name']}")
        print("（" + "，".join(ms_details) + "）", end="")
    print()
    print()
    print("计划已保存至 data/master_plan.json。明天开始记得来打卡，我会帮你盯进度。")


def main():
    parser = argparse.ArgumentParser(description="初始化项目进度追踪计划")
    parser.add_argument("--plan-file", help="包含项目计划数据的 JSON 文件路径")
    args = parser.parse_args()

    try:
        if args.plan_file:
            with open(args.plan_file, "r", encoding="utf-8") as f:
                plan_data = json.load(f)
        else:
            plan_data = json.loads(sys.stdin.read())
    except json.JSONDecodeError as e:
        print(f"❌ JSON 解析失败: {e}", file=sys.stderr)
        sys.exit(1)
    except FileNotFoundError:
        print(f"❌ 文件不存在: {args.plan_file}", file=sys.stderr)
        sys.exit(1)

    try:
        validate_plan_data(plan_data)
    except ValueError as e:
        print(f"❌ 数据校验失败: {e}", file=sys.stderr)
        sys.exit(1)

    # Calculate total days
    start = parse_date(plan_data["start_date"])
    end = parse_date(plan_data["deadline"])
    plan_data["total_days"] = (end - start).days + 1
    plan_data["created_at"] = date.today().isoformat()

    # Run CPM: topological sort → critical path → scheduling
    try:
        mark_critical_path(plan_data)
    except ValueError as e:
        print(f"❌ 关键路径计算失败: {e}", file=sys.stderr)
        sys.exit(1)

    # Save
    save_master_plan(plan_data)

    # Output summary
    critical_ids = [t["id"] for t in plan_data["tasks"] if t.get("is_critical_path")]
    print_summary(plan_data, critical_ids)


if __name__ == "__main__":
    main()
