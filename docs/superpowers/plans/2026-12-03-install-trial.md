# 安装后自动试用 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 安装后自动开 2 天试用；试用期内免激活窗；导入限时许可时把剩余试用叠进 `bonus_seconds`。

**Architecture:** 在现有 `state.json` + 注册表双副本上写入 `is_trial` 本地试用态；校验路径对齐 timed；激活复用已有剩余时长 → `bonus_seconds` 累加。

**Tech Stack:** Python、现有 `licensing/license_core.py`、`state_store.py`、`tests/test_license.py`

**Spec:** `docs/superpowers/specs/2026-12-03-install-trial-design.md`

## Global Constraints

- 试用时长固定开局写入 `trial_duration_seconds = 2 * 86400`
- 不修改作者签发工具默认天数
- TDD：先写失败测试再改生产代码
- 提交信息风格：`feat(授权): …` / `test(授权): …`

---

### Task 1: 试用开局与校验

**Files:**
- Modify: `tests/test_license.py`
- Modify: `licensing/license_core.py`
- Modify: `licensing/state_store.py`

- [x] 写失败测试：无状态 `check_license` 自动开试用并通过；`expiry_text` 含「试用中」
- [x] 写失败测试：推进超过 2 天试用到期失败
- [x] 实现 `TRIAL_*` 常量、`_is_trial_state`、`_start_trial`、`_validate_trial`、`_remaining_seconds` 试用分支
- [x] `check_license`：无状态开试用；试用走试用校验；`strict_time` 对试用生效
- [x] `state_store._valid` / 合并保留 `is_trial`、`trial_duration_seconds`
- [x] 跑相关测试通过并提交

### Task 2: 激活累加与文案

**Files:**
- Modify: `tests/test_license.py`
- Modify: `licensing/license_core.py`

- [x] 写失败测试：试用剩 1 天 + 激活 7 天 timed → bonus≈1 天
- [x] 写失败测试：试用尽后激活 → bonus=0
- [x] 写失败测试：试用中激活 perpetual → 永久、无 bonus
- [x] 确认 `activate()` 对试用 remaining 走现有 `stack_bonus`；激活后清 `is_trial`
- [x] `expiry_text` 试用文案
- [x] 全量 `tests/test_license.py` 通过并提交
