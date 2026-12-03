# 安装后自动试用设计

日期：2026-12-03

## 目标

安装包安装后，客户**无需找作者签发**即可自动获得 **2 天试用**；试用期内直接进入主界面。若在试用仍有效时导入正式限时许可，则 **剩余试用秒数 + 新许可时长** 累加。

## 非目标

- 不在安装包内嵌通用 `.lic`
- 不另建第二套试用文件/注册表
- 不解决强破解本地状态（与现有客户端授权同等威胁模型）

## 规则（已确认）

| 项 | 选择 |
|----|------|
| 试用时长 | 2 天（`2 * 86400` 秒） |
| 试用期 UX | 完全免激活窗；设置里仍可导入许可 |
| 累加 | 剩余试用 + 许可天数（写入现有 `bonus_seconds`） |
| 防白嫖 | 试用写入现有「文件 + 注册表」双副本；清一边可合并恢复；两边都清则可能再开（接受为极限情况） |
| 永久许可 | 不叠试用 |
| 试用尽后再激活 | 仅按新许可计时 |

## 方案

**本地试用状态 + 现有 `bonus_seconds` 累加。**

### 状态形态

首次 `check_license` / `ensure_license` 发现无状态、且首次开试用要求的时间可信（与首次激活同：`activation_time_is_trusted()`）时写入：

```text
order = "TRIAL"
token = ""
max_seq = 0
is_trial = true
trial_duration_seconds = 172800   # 开试用时固化，避免以后改常量影响在途试用
activated_at / last_seen / high_water / used_seconds / bonus_seconds
revoked = false
```

判定试用：`state.get("is_trial")` 为真，或（兼容）`order == "TRIAL"` 且 `token` 为空。

### 校验

- 试用有效：日历剩余与 `used_seconds` 双重约束，逻辑对齐现有 timed（含 high_water / 回拨）。
- `check_license`：当前「无 token → 尚未激活」改为：无状态则尝试开试用；有试用则走试用校验；有正式 token 仍走原路径。
- `strict_time=True`：试用与 timed 一样要求本轮 NTP 交叉校验通过。

### 激活累加

复用 `activate()` 里已有逻辑：

- 仍有效时导入不同 timed → `stack_bonus = _remaining_seconds(...)`
- 扩展 `_remaining_seconds`：试用态不验 RSA token，按 `trial_duration_seconds` 计算剩余
- 导入后正式 state：`is_trial=false`，清空试用标记；`bonus_seconds = stack_bonus`
- perpetual：`bonus_seconds = 0`

### 文案

- `expiry_text()`：试用中 → `试用中，到期 YYYY-mm-dd HH:MM`
- 正式限时仍为 `到期 …`；永久仍为 `永久授权`

### 涉及文件

- `licensing/license_core.py` — 开试用、校验、剩余秒、文案、ensure 行为
- `licensing/state_store.py` — 净化/合并保留 `is_trial`、`trial_duration_seconds`
- `tests/test_license.py` — 新增试用回归

## 测试要点

1. 无状态 + 可信时间 → 自动开试用且 `check_license` 通过  
2. 试用期内不要求正式 token  
3. 双副本一侧删除后仍视为已开过试用（合并恢复），不能「无状态再开一轮」（在测试里用双源模拟）  
4. 试用剩 1 天时激活 7 天 timed → `bonus_seconds ≈ 1 天`，总可用约 8 天  
5. 试用尽后再激活 → `bonus_seconds == 0`  
6. 试用期内激活 perpetual → 永久，无 bonus  
7. 试用到期 → `check_license` 失败，原因为到期类文案  

## 自我审查

- 无「TBD」占位；累加语义与现有续期一致  
- 与 `bonus_seconds` / `_effective_duration` 无冲突  
- 范围限于授权核心 + 测试，不改签发工具默认天数  
