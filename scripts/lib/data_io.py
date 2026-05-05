"""
data_io.py — JSON 读写工具

Provides all file I/O operations for the project progress tracker.
All paths are resolved relative to this file's location for portability.
"""

import json
import os
from pathlib import Path
from typing import Optional

# --- Path resolution ---
_PROJECT_ROOT = Path(__file__).resolve().parents[2]
_DATA_DIR = _PROJECT_ROOT / "data"
_TEMPLATES_DIR = _PROJECT_ROOT / "templates"
_DAILY_LOGS_DIR = _DATA_DIR / "daily_logs"
_EXAMPLES_DIR = _PROJECT_ROOT / "examples"


def ensure_data_dir() -> Path:
    """Create data/ and data/daily_logs/ if they don't exist. Return data dir path."""
    _DATA_DIR.mkdir(parents=True, exist_ok=True)
    _DAILY_LOGS_DIR.mkdir(parents=True, exist_ok=True)
    return _DATA_DIR


def load_json(filepath: Path) -> Optional[dict]:
    """Load a JSON file. Return None if file doesn't exist."""
    if not filepath.exists():
        return None
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)


def save_json(filepath: Path, data: dict):
    """Save data as JSON with indentation. Create parent dirs as needed."""
    filepath.parent.mkdir(parents=True, exist_ok=True)
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


# --- Master Plan ---

def load_master_plan() -> Optional[dict]:
    """Load data/master_plan.json."""
    return load_json(_DATA_DIR / "master_plan.json")


def save_master_plan(plan: dict):
    """Save data/master_plan.json."""
    ensure_data_dir()
    save_json(_DATA_DIR / "master_plan.json", plan)


# --- Daily Logs ---

def load_daily_log(date_str: str) -> Optional[dict]:
    """Load data/daily_logs/{date_str}.json."""
    return load_json(_DAILY_LOGS_DIR / f"{date_str}.json")


def save_daily_log(date_str: str, log_data: dict):
    """Save a daily log. Overwrites if exists."""
    ensure_data_dir()
    save_json(_DAILY_LOGS_DIR / f"{date_str}.json", log_data)


def load_all_daily_logs() -> list:
    """Load all daily logs sorted by date ascending. Returns empty list if none."""
    ensure_data_dir()
    logs = []
    if _DAILY_LOGS_DIR.exists():
        for fpath in sorted(_DAILY_LOGS_DIR.glob("*.json")):
            data = load_json(fpath)
            if data:
                logs.append(data)
    return logs


# --- Progress State ---

def load_progress_state() -> Optional[dict]:
    """Load data/progress_state.json."""
    return load_json(_DATA_DIR / "progress_state.json")


def save_progress_state(state: dict):
    """Save data/progress_state.json."""
    ensure_data_dir()
    save_json(_DATA_DIR / "progress_state.json", state)


# --- Utilities ---

def is_initialized() -> bool:
    """Check if data/master_plan.json exists."""
    return (_DATA_DIR / "master_plan.json").exists()


def load_template(name: str) -> Optional[dict]:
    """Load templates/{name}."""
    return load_json(_TEMPLATES_DIR / name)
