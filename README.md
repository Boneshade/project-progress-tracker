# project-progress-tracker

项目进度追踪与每日计划调整助手 —— 一个 Claude Skill。

## 安装（给对方用）

### 方式一：一键脚本（最简单）

```bash
# 安装到用户级（所有项目可用）
bash install.sh

# 安装到当前项目（仅该项目可用）
bash install.sh --project

# 卸载
bash install.sh --uninstall
```

### 方式二：Git 仓库（推荐分发方式）

1. 把本项目推送到 GitHub
2. 对方在 Claude Code 中运行：
   ```
   /plugin install https://github.com/你的用户名/project-progress-tracker
   ```

### 方式三：打包成 .skill 文件

```bash
# 打包
python3 package_skill.py

# 生成 project-progress-tracker.skill 文件，发给对方后：
tar -xzf project-progress-tracker.skill
cp -r project-progress-tracker ~/.claude/skills/
```

### 方式四：手动安装

```bash
cp -r project-progress-tracker ~/.claude/skills/
```

## 使用

### 1. 初始化项目

直接对 Claude 说：

> "帮我规划一个 2 个月的网站项目，每天能投入 4 小时"

Claude 会引导你拆分任务、估算工时、设定里程碑，然后调用 `init_project.py` 生成 `data/master_plan.json`。

### 2. 每日打卡

> "今天我完成了数据库设计，前端页面做了一半，后端接口还没开始"

Claude 会调用 `log_daily.py` 记录你的进度，自动跑进度分析，然后输出你的当前状态。

### 3. 查看进度

> "我现在进度怎么样？"

Claude 会输出完整的进度报告：时间进度 vs 任务进度、偏差天数、关键路径状态、风险预警。

### 4. 调整计划

> "我感觉来不及了"

Claude 会调用 `adjust_plan.py`，分析差距，给出取舍建议（该砍哪些任务）和未来 3 天的每日必做清单。

### 5. 明日简报

> "明天我该做什么？"

Claude 会输出按优先级排序的明日必做清单，关键路径任务在前。

## 文件结构

```
project-progress-tracker/
├── SKILL.md                     # Claude Skill 主入口
├── README.md                    # 本文件
├── scripts/
│   ├── init_project.py          # 初始化项目
│   ├── log_daily.py             # 每日打卡
│   ├── analyze_progress.py      # 进度分析
│   ├── generate_briefing.py     # 生成简报
│   ├── adjust_plan.py           # 计划调整
│   └── lib/
│       ├── data_io.py           # JSON 读写工具
│       ├── progress_math.py     # 进度计算公式
│       └── critical_path.py     # 关键路径识别
├── templates/                   # JSON 模板
├── references/                  # 算法说明与风格指南
├── examples/                    # 示例项目
├── evals/                       # 测试用例
└── data/                        # 用户数据（运行时生成）
```

## 示例

`examples/example_project/` 包含一个完整的「30天学完Python」示例，展示了从初始化到 5 天打卡（其中第 3 天故意落后）的全过程。

## 核心算法

1. **计划进度计算** — 基于工期加权的应完成比例
2. **实际进度计算** — 基于打卡记录的已完成比例
3. **偏差判断** — 对比计划与实际，分级预警
4. **关键路径识别** — CPM 简化版（拓扑排序 + 前后向遍历）
5. **动态调整** — 计算每日必需工时，标记可砍任务
6. **核心关注点识别** — 四重规则筛选需要重点关注的任务

详见 `references/algorithm_details.md`。
