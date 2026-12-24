# MOBA AI Training Simulator (lord_king)

面向强化学习训练的 2D MOBA 仿真环境（参考王者荣耀核心玩法，不复刻画面与全部机制）。
第一阶段目标：训练韩信打野。

## 环境要求

- Python 3.12（3.13/3.14 无 pygame wheel）
- 依赖见 `requirements.txt`

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
```

## 使用方法

```powershell
# 1. 可视化对局（规则 Agent 控制韩信，弹窗渲染）
.\.venv\Scripts\python.exe main.py --agent rule
.\.venv\Scripts\python.exe main.py --agent random --episodes 3

# 2. 单元测试（17 个：地图/战斗/环境/可复现性/视野）
.\.venv\Scripts\python.exe -m pytest tests -q

# 3. 批量模拟（无画面高速，~3600 steps/sec）
.\.venv\Scripts\python.exe -c "from training.evaluate import run_episodes; from agents.rule_based_agent import RuleBasedAgent; import json; print(json.dumps(run_episodes(lambda: RuleBasedAgent(), 100, seed=1000), indent=2, default=str))"

# 4. PPO 训练（支持断点续训）
.\.venv\Scripts\python.exe training\train_ppo.py --timesteps 100000
.\.venv\Scripts\python.exe training\train_ppo.py --timesteps 100000 --resume models\ppo_moba.zip

# 5. Gymnasium 标准接口自定义使用
from environment.moba_env import MobaEnv
from agents.enemy_agent import EnemyAgent
env = MobaEnv(enemy_agent=EnemyAgent())
obs, info = env.reset(seed=42)
obs, reward, terminated, truncated, info = env.step(5)  # 普攻
```

## 架构

- `engine/` 游戏引擎（与渲染完全解耦，无画面可运行）
- `entities/` 实体（英雄/野怪/小兵/塔/基地）
- `environment/` Gymnasium 接口（observation 87 维向量 + 结构化 dict、离散 10 动作、独立可配置 reward）
- `agents/` 随机/规则/敌方 AI
- `training/` PPO 训练与批量评估
- `visualization/` Pygame 渲染与 JSON 回放记录
- `config/` JSON 配置（地图/英雄/野怪/规则，与代码分离）

## 关键设计

- **可复现**：固定 seed 时相同动作序列产生完全相同对局（有单测）
- **视野限制**：AI 不可见敌人只暴露 last_seen 位置（有单测）
- **高速模拟**：~3600 steps/sec（无画面）
- **动作空间**：离散 10 动作（等待/四向移动/普攻/三技能/撤退），引擎层支持
  技能目标坐标与 `target_kind` 目标选择，可扩展连续动作
- **奖励独立**：`environment/reward.py` 全参数可配置，与游戏逻辑解耦

## 数值参考（依据王者荣耀真实数据校准）

地图坐标为 100×100 抽象格，1 格 ≈ 100 游戏距离单位。

| 项目 | 真实值 | 本模拟器 |
|---|---|---|
| 防御塔射程 | 880（2019 年由 830 上调） | 8.8 格 |
| 一/二塔血量 | 6000（2016 年由 7000 下调） | 6000 |
| 一/二塔攻击 | 470，每 30s +3，上限 540 | 470（成长待实现） |
| 高地塔攻击 | 630，攻速 1s/发 | 未单独实现 |
| 水晶血量 | 10000（2016 年由 9000 上调） | 10000 |
| 水晶攻击 | 580，1.6s/发 | 580（配置已加） |
| 普通野怪 | 首刷 30s，重生 70s（S28 由 75 改） | 重生 70s |
| 红蓝 BUFF | 首刷 30s，重生 90s，持续 70s | 重生 90s，持续 70s |
| 暴君/主宰 | 首刷 2min（S30 改 4min），重生 3-4min | 重生 240s |
| 塔攻击机制 | 优先小兵；连续攻击伤害递增至 300% | 优先小兵（递增待实现） |

数据来源：王者荣耀官方公告（pvp.qq.com 历年防御塔调整）、百度百科、17173/游侠等攻略站。

## 已实现 / 未实现

已实现：地图（三路/野区/河道/草丛/塔/基地）、韩信（三技能+冷却+蓝耗+成长）、
野怪（刷新/仇恨/增益）、小兵推进、塔攻击、经济经验升级、死亡复活、胜负判定、
视野系统、Gymnasium 接口、随机/规则/敌方 Agent、PPO 训练、回放记录、渲染。

未实现（后续阶段）：装备系统（接口已预留）、多英雄、A* 寻路（当前直线移动）、
弹道飞行（当前即时结算）、连续动作空间、并行环境（SubprocVecEnv）、
塔攻击成长/连续攻击递增、高地塔单独数值。
