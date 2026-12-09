"""战斗内哨兵 + 降频（指标 2）回归。

无弹窗时只做便宜门铃、sleep 用 IDLE；门铃命中才跑完整动作链、sleep 用 BUSY。
"""
from __future__ import annotations

import ast
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME_BOT_PATH = os.path.join(ROOT, "game_bot.py")


def _source() -> str:
    with open(GAME_BOT_PATH, encoding="utf-8") as fh:
        return fh.read()


def _method_source(class_name: str, method_name: str) -> str:
    tree = ast.parse(_source())
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name == method_name:
                    return ast.get_source_segment(_source(), item)
    raise AssertionError("找不到 %s.%s" % (class_name, method_name))


class TestBattleThrottleConstants(unittest.TestCase):
    def test_idle_and_busy_sleep_constants(self):
        src = _source()
        self.assertIn("BATTLE_IDLE_SLEEP = 0.35", src)
        self.assertIn("BATTLE_BUSY_SLEEP = 0.05", src)


class TestBattleUiSentinel(unittest.TestCase):
    def test_sentinel_method_exists_and_covers_key_ui(self):
        src = _method_source("GameBot", "_battle_ui_sentinel")
        for name in (
            "choose-skill.png",
            "choose-skill-1.png",
            "auto-close.png",
            "reconnection.png",
            "return.png",
        ):
            self.assertIn(name, src)

    def test_element_uses_lower_choose_threshold(self):
        """元素选技能标题阈值 0.55，哨兵不能用 0.8 否则会漏门铃。"""
        src = _method_source("GameBot", "_battle_ui_sentinel")
        self.assertIn("0.55", src)
        self.assertIn("mode", src)


class TestBattleInnerLoopSentinel(unittest.TestCase):
    def test_main_loop_branches_on_sentinel(self):
        src = _method_source("GameBot", "main_loop")
        self.assertIn("_battle_ui_sentinel", src)
        self.assertIn("BATTLE_IDLE_SLEEP", src)
        self.assertIn("BATTLE_BUSY_SLEEP", src)
        # 完整动作链应在 sentinel 命中分支内
        busy_idx = src.index("_battle_ui_sentinel")
        skill_idx = src.index("self.find_click_skill()")
        idle_sleep_idx = src.index("BATTLE_IDLE_SLEEP")
        self.assertGreater(skill_idx, busy_idx)
        self.assertIn("find_click_auto_close", src[busy_idx:idle_sleep_idx + 40])

    def test_idle_skips_full_action_chain(self):
        """哨兵未命中时不应再走选技能/关闭长串（源码结构：else 分支只有 sleep）。"""
        src = _method_source("GameBot", "main_loop")
        # 粗检：存在 if sentinel / else 与两种 sleep
        self.assertRegex(
            src,
            r"_battle_ui_sentinel\(\)[\s\S]*?find_click_skill\(\)[\s\S]*?BATTLE_BUSY_SLEEP"
            r"[\s\S]*?else:[\s\S]*?BATTLE_IDLE_SLEEP",
        )

    def test_patrol_stats_logged(self):
        src = _method_source("GameBot", "_note_battle_patrol")
        self.assertIn("[巡检]", src)
        self.assertIn("full=", src)
        self.assertIn("idle=", src)
        self.assertIn("match_calls=", src)
        self.assertIn("match_ms=", src)
        self.assertIn("ocr_calls=", src)
        self.assertIn("ocr_ms=", src)
        loop_src = _method_source("GameBot", "main_loop")
        self.assertIn("_note_battle_patrol", loop_src)

    def test_match_cost_helpers_exist(self):
        src = _source()
        self.assertIn("def _note_match_cost", src)
        self.assertIn("def _note_ocr_cost", src)
        find_src = _method_source("GameBot", "find_template")
        self.assertIn("_note_match_cost", find_src)


if __name__ == "__main__":
    unittest.main()
