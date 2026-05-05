#!/usr/bin/env python3
"""
package_skill.py — 将 skill 目录打包为 .skill 文件（tar.gz 格式）

Usage:
    python3 package_skill.py                    # 打包当前目录
    python3 package_skill.py /path/to/skill     # 打包指定目录
"""

import os
import sys
import tarfile
import shutil
from pathlib import Path


def find_skill_root() -> Path:
    """Find the skill root directory by looking for SKILL.md."""
    script_dir = Path(__file__).resolve().parent
    for path in [script_dir] + list(script_dir.parents):
        if (path / "SKILL.md").exists():
            return path
    return script_dir


def package_skill(skill_dir: Path, output_path: Path = None):
    """Package a skill directory into a .skill tar.gz file."""
    skill_dir = skill_dir.resolve()

    if not (skill_dir / "SKILL.md").exists():
        print(f"❌ 错误：{skill_dir} 中没有找到 SKILL.md 文件")
        sys.exit(1)

    # Read skill name from SKILL.md frontmatter
    skill_name = skill_dir.name
    skill_md = skill_dir / "SKILL.md"
    with open(skill_md, "r", encoding="utf-8") as f:
        content = f.read()
        for line in content.split("\n"):
            if line.strip().startswith("name:"):
                skill_name = line.split(":", 1)[1].strip()
                break

    if output_path is None:
        output_dir = skill_dir.parent
        output_path = output_dir / f"{skill_name}.skill"

    print(f"📦 打包 skill: {skill_name}")
    print(f"   源目录: {skill_dir}")
    print(f"   目标文件: {output_path}")

    # Remove __pycache__ directories before packaging
    for pycache in skill_dir.rglob("__pycache__"):
        shutil.rmtree(pycache, ignore_errors=True)

    # Create tar.gz
    with tarfile.open(output_path, "w:gz") as tar:
        # Add all files, preserving directory structure
        for file_path in sorted(skill_dir.rglob("*")):
            if file_path.is_file():
                arcname = file_path.relative_to(skill_dir.parent)
                tar.add(file_path, arcname=arcname)

    # Print size
    size_mb = output_path.stat().st_size / (1024 * 1024)
    print(f"✅ 打包完成: {output_path} ({size_mb:.2f} MB)")
    print()
    print("📥 安装方式：")
    print(f"   解压: tar -xzf {output_path.name}")
    print(f"   安装: cp -r {skill_name}/ ~/.claude/skills/")
    print(f"   或者: 在 Claude Code 中运行 /plugin install {output_path.resolve()}")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        skill_dir = Path(sys.argv[1])
    else:
        skill_dir = find_skill_root()

    package_skill(skill_dir)
