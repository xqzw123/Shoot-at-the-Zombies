"""循环节流 + 技能两段匹配 / 早停 回归。

背景：main_loop 自身 while 空转、技能识别对每张卡穷举全量 SKILL_LIST，
导致选技能慢、空闲 CPU 高。修复后须保持：
  - 外层循环顶部 sleep(0.1)，continue 路径也节流
  - 战斗内层：门铃命中 sleep(BATTLE_BUSY_SLEEP=0.05)，空闲 BATTLE_IDLE_SLEEP=0.35
  - run_bot 不再套无效外层 sleep
  - _preferred_skill_slots 优先先扫、未识别再扫 SKILL_LIST
  - SKILL_MATCH_EARLY_STOP + 族内模板早停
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


class TestLoopThrottleSource(unittest.TestCase):
    def test_main_loop_has_outer_sleep(self):
        src = _method_source("GameBot", "main_loop")
        self.assertIn("time.sleep(0.1)", src)
        # 节流在次数检查之后、找窗口之前，保证 continue 也会经过
        count_pos = src.index("self.max_battle_count")
        sleep_pos = src.index("time.sleep(0.1)")
        window_pos = src.index("if not self.game_window")
        self.assertLess(count_pos, sleep_pos)
        self.assertLess(sleep_pos, window_pos)

    def test_battle_inner_loop_has_sleep(self):
        src = _method_source("GameBot", "main_loop")
        self.assertIn("BATTLE_BUSY_SLEEP", src)
        self.assertIn("BATTLE_IDLE_SLEEP", src)
        # 紧挨战斗时间日志之后按分支 sleep
        log_pos = src.index("_last_battle_time_log")
        sleep_pos = src.index("time.sleep(battle_sleep)")
        self.assertGreater(sleep_pos, log_pos)

    def test_run_bot_no_misleading_outer_sleep(self):
        src = _method_source("GameBotGUI", "run_bot")
        self.assertIn("self.bot.main_loop()", src)
        self.assertNotIn("time.sleep(0.1)", src)
        self.assertNotIn("while self.bot and self.bot.running:", src)


class TestSkillMatchPerfSource(unittest.TestCase):
    def test_early_stop_constant(self):
        src = _source()
        self.assertIn("SKILL_MATCH_EARLY_STOP = 0.92", src)

    def test_preferred_slots_two_phase(self):
        src = _method_source("GameBot", "_preferred_skill_slots")
        self.assertIn("prio_groups", src)
        self.assertIn("full_groups", src)
        self.assertIn("_best_in_phase", src)
        self.assertIn("SKILL_MATCH_EARLY_STOP", src)
        # Phase1 无命中才扫全量
        self.assertIn("rank >= 999", src)
        self.assertIn("n_prio", src)

    def test_roi_match_early_stops_templates(self):
        src = _method_source("GameBot", "_match_templates_in_roi")
        self.assertIn("SKILL_MATCH_EARLY_STOP", src)
        self.assertIn("best >= early", src)
        self.assertIn("break", src)


if __name__ == "__main__":
    unittest.main()
