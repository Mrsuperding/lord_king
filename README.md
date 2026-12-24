# MOBA AI Training Simulator

面向强化学习训练的 2D MOBA 仿真环境（参考王者荣耀核心玩法，不复刻画面与全部机制）。
第一阶段目标：训练韩信打野。

## 环境要求

- Python 3.12（本机 3.14 无 pygame wheel，已用 `py -3.12` 创建 `.venv`）
- 依赖见 `requirements.txt`

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
```

## 运行

```powershell
# 可视化对局（规则 Agent 控制韩信）
.\.venv\Scripts\python.exe main.py --agent rule

# 单元测试
.\.venv\Scripts\python.exe -m pytest tests -q

# 100 局批量模拟（无画面高速）
.\.venv\Scripts\python.exe -c "from training.evaluate import run_episodes; from agents.rule_based_agent import RuleBasedAgent; print(run_episodes(lambda: RuleBasedAgent(), 100, seed=1000))"

# PPO 训练（支持 --resume 断点续训）
.\.venv\Scripts\python.exe training\train_ppo.py --timesteps 100000
```

## 架构

- `engine/` 游戏引擎（与渲染完全解耦，无画面可运行）
- `entities/` 实体（英雄/野怪/小兵/塔/基地）
- `environment/` Gymnasium 接口（observation/action/reward 分离）
- `agents/` 随机/规则/敌方 AI
- `training/` PPO 训练与批量评估
- `visualization/` Pygame 渲染与回放记录
- `config/` JSON 配置（地图/英雄/野怪/规则，与代码分离）

## 关键设计

- **可复现**：固定 seed 时相同动作序列产生完全相同对局（有单测）
- **视野限制**：AI 不可见敌人只暴露 last_seen 位置（有单测）
- **高速模拟**：~3600 steps/sec（无画面）
- **动作空间**：离散 10 动作（等待/四向移动/普攻/三技能/撤退），引擎层支持
  技能目标坐标与 `target_kind` 目标选择，可扩展连续动作
- **奖励独立**：`environment/reward.py` 全参数可配置，与游戏逻辑解耦

## 已实现 / 未实现

已实现：地图（三路/野区/河道/草丛/塔/基地）、韩信（三技能+冷却+蓝耗+成长）、
野怪（刷新/仇恨/增益）、小兵推进、塔攻击、经济经验升级、死亡复活、胜负判定、
视野系统、Gymnasium 接口、随机/规则/敌方 Agent、PPO 训练、回放记录、渲染。

未实现（后续阶段）：装备系统（接口已预留）、多英雄、A* 寻路（当前直线移动）、
弹道飞行（当前即时结算）、连续动作空间、并行环境（SubprocVecEnv）。
