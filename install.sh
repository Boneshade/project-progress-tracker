#!/usr/bin/env bash
# install.sh — 一键安装 project-progress-tracker skill
#
# 用法:
#   bash install.sh                  # 安装到用户级 (~/.claude/skills/)
#   bash install.sh --project        # 安装到当前项目 (./.claude/skills/)
#   bash install.sh --path /custom   # 安装到自定义路径
#
# 卸载:
#   bash install.sh --uninstall      # 从用户级卸载

set -euo pipefail

SKILL_NAME="project-progress-tracker"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INSTALL_MODE="user"      # user | project | custom
CUSTOM_PATH=""
ACTION="install"

# --- 解析参数 ---
for arg in "$@"; do
    case $arg in
        --project)
            INSTALL_MODE="project"
            ;;
        --path)
            # next arg is path
            INSTALL_MODE="custom"
            ;;
        --uninstall)
            ACTION="uninstall"
            ;;
        *)
            if [ "$INSTALL_MODE" = "custom" ] && [ -z "$CUSTOM_PATH" ]; then
                CUSTOM_PATH="$arg"
            fi
            ;;
    esac
done

# --- 决定安装路径 ---
case $INSTALL_MODE in
    user)
        TARGET_DIR="${HOME}/.claude/skills/${SKILL_NAME}"
        ;;
    project)
        if ! git rev-parse --git-dir &>/dev/null; then
            echo "❌ 当前目录不是 Git 项目根目录。请切换到项目根目录再试。"
            exit 1
        fi
        TARGET_DIR="$(git rev-parse --show-toplevel)/.claude/skills/${SKILL_NAME}"
        ;;
    custom)
        if [ -z "$CUSTOM_PATH" ]; then
            echo "❌ --path 需要一个路径参数"
            exit 1
        fi
        TARGET_DIR="${CUSTOM_PATH}/${SKILL_NAME}"
        ;;
esac

# --- 卸载 ---
if [ "$ACTION" = "uninstall" ]; then
    if [ -d "$TARGET_DIR" ]; then
        rm -rf "$TARGET_DIR"
        echo "✅ 已卸载: ${TARGET_DIR}"
    else
        echo "⚠️  未找到已安装的 skill: ${TARGET_DIR}"
    fi
    exit 0
fi

# --- 安装 ---
# 检查源目录
if [ ! -f "${SCRIPT_DIR}/SKILL.md" ]; then
    echo "❌ 错误：当前目录不是 skill 根目录（找不到 SKILL.md）"
    exit 1
fi

# 创建目标目录
mkdir -p "$(dirname "$TARGET_DIR")"

# 如果已存在，先删除再复制
if [ -d "$TARGET_DIR" ]; then
    echo "⚠️  检测到已有安装，正在覆盖..."
    rm -rf "$TARGET_DIR"
fi

# 复制 skill 目录（排除 install.sh 和 package_skill.py 和 data/ 目录中的运行时数据）
echo "📋 正在安装 ${SKILL_NAME} 到 ${TARGET_DIR}..."
rsync -a --exclude='install.sh' \
         --exclude='package_skill.py' \
         --exclude='data/*.json' \
         --exclude='__pycache__' \
         --exclude='*.pyc' \
         "${SCRIPT_DIR}/" "${TARGET_DIR}/"

# 确保 data 目录和 .gitkeep 存在
mkdir -p "${TARGET_DIR}/data/daily_logs"
touch "${TARGET_DIR}/data/.gitkeep"
touch "${TARGET_DIR}/data/daily_logs/.gitkeep"

echo ""
echo "✅ 安装完成！"
echo ""
echo "📂 安装位置: ${TARGET_DIR}"
echo ""
echo "🚀 现在对 Claude 说以下任一句即可使用："
echo "   - '帮我规划一个项目'"
echo "   - '今天我完成了X'（每日打卡）"
echo "   - '我现在进度怎么样'"
echo "   - '我感觉来不及了'"
echo "   - '明天我该做什么'"
echo ""
echo "🗑️  卸载命令: bash ${TARGET_DIR}/install.sh --uninstall"
