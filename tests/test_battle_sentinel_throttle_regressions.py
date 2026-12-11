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


class TestBattleRoiGray(unittest.TestCase):
    """第二轮：战斗门铃/存在性走灰度 ROI；结算 return 必须盖住中部。"""

    def test_roi_gray_helper_exists(self):
        src = _source()
        self.assertIn("def _match_template_roi_gray", src)
        self.assertIn("_BATTLE_ROI", src)

    def test_return_roi_covers_settlement_center(self):
        """上次翻车：return ROI 缩在左下 (0,780)-(320,1010)。中部结算返回必须盖住。"""
        import game_bot

        roi = game_bot.GameBot._BATTLE_ROI["return.png"]
        x1, y1, x2, y2 = roi
        self.assertLessEqual(x1, 80)
        self.assertGreaterEqual(x2, 460)
        self.assertLessEqual(y1, 450)
        self.assertGreaterEqual(y2, 950)
        # 必须覆盖客户区水平中线 x=271
        self.assertLessEqual(x1, 271)
        self.assertGreaterEqual(x2, 271)

    def test_presence_keeps_skill_overlay_templates(self):
        """选技能遮罩盖住 HUD 时仍须判在战：find_battling 不能变成 HUD-only。"""
        src = _method_source("GameBot", "find_battling")
        for name in (
            "choose-skill.png",
            "choose-skill-1.png",
            "open-skills.png",
            "auto-close.png",
        ):
            self.assertIn(name, src)
        self.assertIn("_match_template_roi_gray", src)

    def test_sentinel_uses_roi_gray(self):
        src = _method_source("GameBot", "_battle_ui_sentinel")
        self.assertIn("_match_template_roi_gray", src)
        self.assertIn("return.png", src)

    def test_no_exit_miss_streak(self):
        """本轮不做 miss×N 出环。"""
        src = _source()
        self.assertNotIn("BATTLE_EXIT_MISS_STREAK", src)

    def test_roi_gray_hits_inside_and_misses_outside(self):
        import numpy as np
        import game_bot

        bot = game_bot.GameBot.__new__(game_bot.GameBot)
        bot.game_window = (100, 200, 542, 1010)
        bot.template_cache = {}
        bot.template_dir = os.path.join(ROOT, "templates")
        bot._match_stat_calls = 0
        bot._match_stat_ms = 0.0
        bot.match_log_enabled = False

        # 合成模板，避开 cv2.imread 对中文路径的兼容问题
        tw, th = 40, 20
        tpl = np.zeros((th, tw), dtype=np.uint8)
        tpl[:, :] = 40
        tpl[4:16, 8:32] = 220
        bot.template_cache["gray:return.png"] = tpl

        gray = np.zeros((1010, 542), dtype=np.uint8)
        # 放在结算中部偏下（先前左下 ROI 会漏）
        ox, oy = 200, 600
        gray[oy : oy + th, ox : ox + tw] = tpl

        roi = game_bot.GameBot._BATTLE_ROI["return.png"]
        hit = bot._match_template_roi_gray("return.png", roi, 0.8, gray_img=gray)
        self.assertIsNotNone(hit)
        # 屏幕坐标 = 窗口原点 + ROI/图内偏移
        self.assertEqual(hit[0], 100 + ox + tw // 2)
        self.assertEqual(hit[1], 200 + oy + th // 2)

        # 旧的危险左下 ROI：中部图案应 miss
        bad_roi = (0, 780, 320, 1010)
        miss = bot._match_template_roi_gray("return.png", bad_roi, 0.8, gray_img=gray)
        self.assertIsNone(miss)

    def test_choose_skill_roi_covers_abyss_with_monster_panel(self):
        """深渊选技能上方有「本层怪物」时，标题中心落到 y≈456。

        旧 ROI 下沿 430 裁掉标题 → 门铃不响 → 战斗循环空转不点卡。
        """
        import cv2
        import numpy as np
        import game_bot

        fixture = os.path.join(
            ROOT, "tests", "fixtures", "abyss_choose_skill_monsters.png"
        )
        self.assertTrue(os.path.isfile(fixture), "缺少深渊选技能夹具截图")
        # 中文路径下 cv2.imread 会失败，用 imdecode
        img = cv2.imdecode(np.fromfile(fixture, dtype=np.uint8), cv2.IMREAD_COLOR)
        self.assertIsNotNone(img)

        bot = game_bot.GameBot.__new__(game_bot.GameBot)
        bot.game_window = (0, 0, 542, 1010)
        bot.template_cache = {}
        bot.template_dir = os.path.join(ROOT, "templates")
        bot._match_stat_calls = 0
        bot._match_stat_ms = 0.0
        bot.match_log_enabled = False
        bot.mode = 4
        bot._screenshot_bgr = img
        bot._screenshot_time = 1e18
        bot._screenshot_ttl = 1e9
        # 预载灰度模板，避开绝对中文路径下 cv2.imread 失败
        for name in ("choose-skill.png", "choose-skill-1.png"):
            path = os.path.join(bot.template_dir, name)
            tpl = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
            self.assertIsNotNone(tpl, "缺少模板 %s" % name)
            bot.template_cache["gray:%s" % name] = tpl

        x1, y1, x2, y2 = game_bot.GameBot._BATTLE_ROI["choose-skill.png"]
        self.assertGreaterEqual(
            y2, 500, "choose-skill ROI 下沿须盖住深渊怪物面板下的标题"
        )
        self.assertTrue(
            bot._battle_ui_sentinel(),
            "深渊选技能帧门铃必须命中，否则不会走 find_click_skill",
        )


if __name__ == "__main__":
    unittest.main()
