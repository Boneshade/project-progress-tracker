#!/usr/bin/env python3
"""
log_daily.py — 每日打卡，写入 daily_logs/ 并刷新 progress_state.json

Usage:
    python log_daily.py --date 2026-05-15 \
        --completed '[{"task_id":"T1","progress_delta":1.0,"hours_spent":3}]' \
        --in-progress '[{"task_id":"T2","progress_delta":0.4,"hours_spent":2}]' \
        --blockers "API 文档不全" --mood ok --notes "下午被会议打断"

    python log_daily.py --log-file today_log.json
    python log_daily.py < today_log.json  (reads from stdin)
"""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from lib.data_io import (
    load_master_plan, save_daily_log, load_progress_state, is_initialized
)
from analyze_progress import run_analysis


VALID_MOODS = {"ok", "good", "bad", "tired", "stressed", "motivated"}


def validate_log_entry(log_entry: dict, plan: dict):
    """Validate log entry against the master plan. Raises ValueError."""
    if "date" not in log_entry or not log_entry["date"]:
        raise ValueError("缺少 date 字段")

    # Ensure lists exist
    log_entry.setdefault("completed", [])
    log_entry.setdefault("in_progress", [])

    valid_ids = {t["id"] for t in plan["tasks"]}

    for item in log_entry.get("completed", []) + log_entry.get("in_progress", []):
        tid = item.get("task_id", "")
        if tid not in valid_ids:
            raise ValueError(f"未知任务 ID: {tid}（不在 master_plan 中）")

        if "progress_delta" not in item:
            item["progress_delta"] = 1.0 if item in log_entry.get("completed", []) else 0.0

        delta = item.get("progress_delta", 0)
        if delta <= 0 or delta > 1.0:
            raise ValueError(f"任务 {tid} 的 progress_delta 必须在 (0, 1] 范围内，当前: {delta}")

        if "hours_spent" not in item:
            item["hours_spent"] = 0
        if item["hours_spent"] < 0:
            raise ValueError(f"任务 {tid} 的 hours_spent 不能为负数")

    if "mood" in log_entry and log_entry["mood"] not in VALID_MOODS:
        # Not a hard error, just set to ok
        log_entry["mood"] = "ok"

    log_entry.setdefault("blockers", "")
    log_entry.setdefault("notes", "")
    log_entry.setdefault("mood", "ok")


def main():
    parser = argparse.ArgumentParser(description="每日项目进度打卡")
    parser.add_argument("--date", default=date.today().isoformat(),
                        help="打卡日期 (YYYY-MM-DD)，默认为今天")
    parser.add_argument("--completed", default="[]",
                        help="已完成任务 JSON 列表")
    parser.add_argument("--in-progress", default="[]",
                        help="进行中任务 JSON 列表")
    parser.add_argument("--blockers", default="", help="阻塞事项")
    parser.add_argument("--mood", default="ok", help="心情 (ok/good/bad/tired/stressed/motivated)")
    parser.add_argument("--notes", default="", help="备注")
    parser.add_argument("--log-file", help="包含完整日志数据的 JSON 文件路径")
    args = parser.parse_args()

    try:
        # Check initialization
        if not is_initialized():
            print("❌ 项目尚未初始化。请先用 '帮我规划项目' 创建计划后再来打卡。", file=sys.stderr)
            sys.exit(1)

        plan = load_master_plan()

        # Parse log entry
        # Prefer CLI args if explicitly provided, otherwise try stdin
        has_cli_data = (
            args.log_file is not None
            or '--completed' in sys.argv
            or '--in-progress' in sys.argv
        )

        if args.log_file:
            with open(args.log_file, "r", encoding="utf-8") as f:
                log_entry = json.load(f)
        elif has_cli_data:
            # Build from CLI args
            log_entry = {
                "date": args.date,
                "completed": json.loads(args.completed),
                "in_progress": json.loads(args.in_progress),
                "blockers": args.blockers,
                "mood": args.mood,
                "notes": args.notes
            }
        elif not sys.stdin.isatty():
            # Read from stdin
            log_entry = json.loads(sys.stdin.read())
        else:
            log_entry = {
                "date": args.date,
                "completed": json.loads(args.completed),
                "in_progress": json.loads(args.in_progress),
                "blockers": args.blockers,
                "mood": args.mood,
                "notes": args.notes
            }

        # Ensure date is set
        if "date" not in log_entry or not log_entry["date"]:
            log_entry["date"] = args.date

        # Validate
        validate_log_entry(log_entry, plan)

        # Save daily log
        save_daily_log(log_entry["date"], log_entry)

        # Run analysis to refresh progress_state
        state = run_analysis(log_entry["date"])

        # Print confirmation
        completed_count = len(log_entry.get("completed", []))
        in_progress_count = len(log_entry.get("in_progress", []))

        severity = state["metrics"]["behind_severity"]
        severity_display = {
            "on_track": "✓ 进度正常，保持节奏",
            "slight": "⚠️ 轻微落后，需加快节奏",
            "moderate": "🔶 明显落后，必须调整计划",
            "severe": "🔴 严重落后，必须重排计划并做出取舍"
        }

        print(f"✅ {log_entry['date']} 打卡完成")
        print(f"   已完成: {completed_count} 项 | 进行中: {in_progress_count} 项")
        print(f"   状态：{severity_display.get(severity, severity)}")
        if log_entry.get("blockers"):
            print(f"   ⚠️ 阻塞：{log_entry['blockers']}")

    except json.JSONDecodeError as e:
        print(f"❌ JSON 解析失败: {e}", file=sys.stderr)
        sys.exit(1)
    except ValueError as e:
        print(f"❌ 数据校验失败: {e}", file=sys.stderr)
        sys.exit(1)
    except RuntimeError as e:
        print(f"❌ {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
