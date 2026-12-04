"""远征战斗页回归：小怪优先、弹窗分流、占用换目标、首领冷却试探。

覆盖：真实准备页/强化弹窗截图识别、BOSS 与小怪按高度区分、
      弹窗优先于房间判定、OCR 漏读按钮仍不回退导航、
      小怪结算层、关卡占用/未解锁弹窗、无满血小怪时冷却点首领。
"""
import ast
import os
import time
import unittest
from unittest import mock

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PREP = (
    "C:/Users/Administrator/.workbuddy/clipboard-images/"
    "clipboard-2026-11-30T14-39-26-460Z-52b75e5e.jpg"
)
DIALOG = (
    "C:/Users/Administrator/.workbuddy/clipboard-images/"
    "clipboard-2026-11-30T14-39-26-454Z-cd07dda7.png"
)
SETTLE = os.path.join(ROOT, "screenshots", "expedition_minion_success_settle.png")
BUSY = os.path.join(ROOT, "screenshots", "expedition_dialog_busy.png")
LOCKED = os.path.join(ROOT, "screenshots", "expedition_dialog_boss_locked.png")
BOTH_DEAD = os.path.join(ROOT, "screenshots", "expedition_prep_both_defeated.png")


def _imread(path):
    img = cv2.imread(path)
    if img is not None:
        return img
    data = np.fromfile(path, dtype=np.uint8)
    return cv2.imdecode(data, cv2.IMREAD_COLOR)


def _bot():
    import game_bot
    bot = game_bot.GameBot.__new__(game_bot.GameBot)
    bot.game_window = (739, 271)
    bot.match_log_enabled = False
    bot._ocr_engine = None
    bot._ocr_load_failed = False
    bot._branch_log_state = {}
    bot.rich_mode = 1
    bot.EXPEDITION_BOSS_TRY_INTERVAL = 10.0
    bot._expedition_boss_try_ts = 0.0
    bot._expedition_last_minion_x = None
    bot._expedition_avoid_minion_x = None
    bot.clicks = []
    bot.click = lambda x, y, **kw: bot.clicks.append((x, y))
    bot.take_screenshot = lambda **kw: np.zeros((1010, 542, 3), dtype=np.uint8)
    bot.find_click_close = lambda: False
    bot.find_click_home_close = lambda: False
    bot.find_click_start_challenge = lambda: None
    return bot


def _engine():
    from rapidocr_onnxruntime import RapidOCR
    return RapidOCR()


class TestExpeditionBattleRegressions(unittest.TestCase):

    def test_battle_info_uses_text_anchors_not_room_templates(self):
        with open(os.path.join(ROOT, "game_bot.py"), encoding="utf-8") as f:
            source = f.read()
        tree = ast.parse(source)
        method = ""
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef) and node.name == "GameBot":
                for item in node.body:
                    if isinstance(item, ast.FunctionDef) and item.name == "expedition_battle_info":
                        method = ast.get_source_segment(source, item)
        body = method.split('"""', 2)[-1]
        self.assertIn("剩余", body)
        self.assertIn("首领血量", body)
        self.assertIn("怪物强化", body)
        self.assertIn("生化强化", body)
        self.assertIn("怪物已击败", body)
        self.assertIn("挑战中", body)
        self.assertIn("解锁", body)
        for stale in ("expedition-health-100.png", "expedition-team-2.png"):
            self.assertNotIn(stale, body)

    def test_prep_screenshot_detects_boss_and_two_minions(self):
        if not os.path.exists(PREP):
            self.skipTest("缺少 11-30 战斗准备页截图")
        bot = _bot()
        bot._ocr_engine = _engine()
        img = cv2.imread(PREP)
        info = bot.expedition_battle_info(img)
        self.assertIsNotNone(info)
        self.assertEqual(info["phase"], "prep")
        self.assertEqual(len(info["minions"]), 2, "下方两个小怪血条")
        self.assertEqual(len(info["boss"]), 1, "上方 BOSS 血条")
        self.assertLess(info["boss"][0][2], 0.55 * img.shape[0])
        self.assertGreater(info["minions"][0][2], 0.55 * img.shape[0])

    def test_dialog_screenshot_detects_start_challenge(self):
        if not os.path.exists(DIALOG):
            self.skipTest("缺少 11-30 怪物强化弹窗截图")
        bot = _bot()
        bot._ocr_engine = _engine()
        info = bot.expedition_battle_info(cv2.imread(DIALOG))
        self.assertIsNotNone(info)
        self.assertEqual(info["phase"], "dialog")
        self.assertIn("开始挑战", info["start"][0])
        self.assertLess(abs(info["start"][1] - 272), 25)
        self.assertLess(abs(info["start"][2] - 824), 25)

    def test_prep_clicks_minion_not_boss(self):
        bot = _bot()
        info = {
            "phase": "prep",
            "minions": [("100%", 152, 633, 0.8), ("100%", 392, 633, 0.8)],
            "boss": [("100%", 273, 457, 0.9)],
        }
        self.assertTrue(bot.run_expedition_battle_step(info))
        self.assertEqual(bot.clicks, [(739 + 152, 271 + 533)])

    def test_prep_occluded_minions_blind_clicks_left_slot(self):
        """皮肤挡住血条导致 OCR 无 100% 时，仍应盲点左侧小怪槽。"""
        bot = _bot()
        img = np.zeros((1010, 542, 3), dtype=np.uint8)
        info = {
            "phase": "prep",
            "img": img,
            "minions": [],
            "defeated": [],
            "boss": [("100%", 273, 457, 0.9)],
        }
        self.assertTrue(bot.run_expedition_battle_step(info))
        self.assertEqual(len(bot.clicks), 1)
        cx, cy = bot.clicks[0]
        self.assertLess(cx - 739, 542 // 2, "应先点左侧槽")
        self.assertAlmostEqual(cy, 271 + 633 - 100, delta=30)
        self.assertIn("expedition.minion", bot._branch_log_state)

    def test_prep_busy_then_blind_clicks_opposite_slot(self):
        """点到占用后，即便对侧无 OCR 血条，也应改点另一侧槽位。"""
        bot = _bot()
        bot._expedition_last_minion_x = 152
        bot.run_expedition_battle_step(
            {"phase": "dialog_busy", "banner": ("关卡正在挑战中", 272, 526, 0.8)}
        )
        self.assertEqual(bot._expedition_avoid_minion_x, 152)
        bot.clicks.clear()
        img = np.zeros((1010, 542, 3), dtype=np.uint8)
        bot.run_expedition_battle_step({
            "phase": "prep",
            "img": img,
            "minions": [],
            "defeated": [],
            "boss": [("100%", 273, 457, 0.9)],
        })
        self.assertEqual(len(bot.clicks), 1)
        self.assertGreater(bot.clicks[0][0] - 739, 542 // 2, "应改点右侧槽")

    def test_prep_skips_defeated_side_slot(self):
        """一侧已击败时，盲点只打另一侧，不点击败位。"""
        bot = _bot()
        img = np.zeros((1010, 542, 3), dtype=np.uint8)
        bot.run_expedition_battle_step({
            "phase": "prep",
            "img": img,
            "minions": [],
            "defeated": [("已击败", 152, 633, 0.8)],
            "boss": [("100%", 273, 457, 0.9)],
        })
        self.assertEqual(len(bot.clicks), 1)
        self.assertGreater(bot.clicks[0][0] - 739, 542 // 2, "左侧已击败，应点右侧")

    def test_prep_both_defeated_waits_boss_cooldown(self):
        bot = _bot()
        bot._expedition_boss_try_ts = time.time()
        info = {
            "phase": "prep",
            "minions": [],
            "defeated": [("已击败", 152, 633, 0.8), ("已击败", 392, 633, 0.8)],
            "boss": [("100%", 273, 457, 0.9)],
        }
        self.assertTrue(bot.run_expedition_battle_step(info))
        self.assertEqual(bot.clicks, [])
        self.assertIn("expedition.boss.wait", bot._branch_log_state)

    def test_prep_both_defeated_tries_boss_after_cooldown(self):
        bot = _bot()
        bot._expedition_boss_try_ts = 0.0
        info = {
            "phase": "prep",
            "minions": [],
            "defeated": [("已击败", 152, 633, 0.8), ("已击败", 392, 633, 0.8)],
            "boss": [("100%", 273, 457, 0.9)],
        }
        self.assertTrue(bot.run_expedition_battle_step(info))
        self.assertEqual(bot.clicks, [(739 + 273, 271 + 417)])
        self.assertIn("expedition.boss.try", bot._branch_log_state)

    def test_dialog_clicks_start_challenge(self):
        bot = _bot()
        info = {"phase": "dialog", "start": ("开始挑战", 272, 824, 0.77)}
        self.assertTrue(bot.run_expedition_battle_step(info))
        self.assertEqual(bot.clicks, [(739 + 272, 271 + 824)])

    def test_bio_buff_with_timer_is_dialog_not_prep(self):
        """「生化强化」+背景计时/血量不得落入 prep 盲点小怪。"""
        bot = _bot()
        texts = [
            ("剩余挑战时间 21:42", 141, 81, 0.84),
            ("首领血量 100%", 272, 105, 0.85),
            ("生化强化", 200, 320, 0.9),
            ("怪物已击败", 272, 850, 0.9),
        ]
        info = bot.expedition_battle_info(
            np.zeros((1010, 542, 3), dtype=np.uint8), texts
        )
        self.assertIsNotNone(info)
        self.assertEqual(info["phase"], "dialog")
        self.assertIsNone(info.get("start"))
        self.assertIsNotNone(info.get("dead"))

    def test_dead_btn_alone_is_dialog(self):
        """仅有「怪物已击败」也应判弹窗，不能当准备页。"""
        bot = _bot()
        texts = [
            ("剩余挑战时间 21:42", 141, 81, 0.84),
            ("首领血量 100%", 272, 105, 0.85),
            ("怪物已击败", 272, 850, 0.9),
        ]
        info = bot.expedition_battle_info(
            np.zeros((1010, 542, 3), dtype=np.uint8), texts
        )
        self.assertEqual(info["phase"], "dialog")
        self.assertIsNotNone(info.get("dead"))

    def test_dialog_without_start_closes_and_avoids_same_minion(self):
        """已击败弹窗无「开始挑战」时应关 X，并改点另一侧。"""
        bot = _bot()
        bot._expedition_last_minion_x = 152
        info = {
            "phase": "dialog",
            "start": None,
            "buff": ("生化强化", 200, 320, 0.9),
            "dead": ("怪物已击败", 272, 850, 0.9),
        }
        self.assertTrue(bot.run_expedition_battle_step(info))
        self.assertEqual(bot._expedition_avoid_minion_x, 152)
        self.assertIn("expedition.dialog.dead", bot._branch_log_state)
        self.assertTrue(bot.clicks, "应点右上角关闭")
        bot.clicks.clear()
        prep = {
            "phase": "prep",
            "minions": [("100%", 152, 633, 0.8), ("100%", 392, 633, 0.8)],
            "boss": [("100%", 273, 457, 0.9)],
        }
        bot.run_expedition_battle_step(prep)
        self.assertEqual(bot.clicks, [(739 + 392, 271 + 533)])

    def test_battle_step_tag_prefix_for_zhentu(self):
        """征途复用战斗分流时日志前缀应为「征途」。"""
        bot = _bot()
        logged = []
        bot._log_throttled = lambda key, msg, interval=10: logged.append(msg)
        bot._expedition_last_minion_x = 152
        bot.run_expedition_battle_step(
            {"phase": "dialog", "start": None}, tag="征途"
        )
        self.assertTrue(any("[征途]" in m for m in logged), logged)
        self.assertTrue(bot.clicks, "已击败弹窗应关 X")

    def test_dialog_busy_closes_and_avoids_same_minion(self):
        bot = _bot()
        bot._expedition_last_minion_x = 152
        info = {"phase": "dialog_busy", "banner": ("关卡正在挑战中", 272, 526, 0.8)}
        self.assertTrue(bot.run_expedition_battle_step(info))
        self.assertEqual(bot._expedition_avoid_minion_x, 152)
        self.assertIn("expedition.dialog.busy", bot._branch_log_state)
        # 关闭走右上角兜底点击
        self.assertTrue(bot.clicks)
        # 下一轮应点另一侧小怪
        bot.clicks.clear()
        prep = {
            "phase": "prep",
            "minions": [("100%", 152, 633, 0.8), ("100%", 392, 633, 0.8)],
            "boss": [("100%", 273, 457, 0.9)],
        }
        bot.run_expedition_battle_step(prep)
        self.assertEqual(bot.clicks, [(739 + 392, 271 + 533)])

    def test_dialog_locked_closes_and_starts_cooldown(self):
        bot = _bot()
        before = time.time()
        info = {"phase": "dialog_locked", "banner": ("关卡尚未解锁", 273, 526, 0.8)}
        self.assertTrue(bot.run_expedition_battle_step(info))
        self.assertGreaterEqual(bot._expedition_boss_try_ts, before)
        self.assertIn("expedition.dialog.locked", bot._branch_log_state)
        self.assertNotIn("expedition.dialog.start", bot._branch_log_state)

    def test_dialog_preempts_room_and_never_navigates(self):
        bot = _bot()
        battle = {"phase": "dialog", "start": None}
        with mock.patch.object(bot, "expedition_battle_info", return_value=battle), \
             mock.patch.object(bot, "_close_expedition_challenge_dialog", return_value=True) as close, \
             mock.patch.object(bot, "find_template", side_effect=AssertionError("弹窗内不得找房间模板")), \
             mock.patch.object(bot, "find_click_base") as base, \
             mock.patch.object(bot, "find_click_experience") as experience, \
             mock.patch.object(bot, "swipe_up") as swipe, \
             mock.patch.object(bot, "find_click_expedition_challenge") as challenge:
            self.assertTrue(bot.run_expedition_step(2))
        close.assert_called_once()
        for call in (base, experience, swipe, challenge):
            call.assert_not_called()

    def test_battle_page_without_full_health_stays_prep(self):
        """血量掉出 100% 后仍须识别为战斗页，不能被队伍标签兜底判成房间。"""
        bot = _bot()
        bot._expedition_boss_try_ts = time.time()  # 冷却中，避免点首领条
        texts = [
            ("剩余挑战时间29：36", 141, 81, 0.84),
            ("首领血量80%", 272, 105, 0.85),
        ]
        info = bot.expedition_battle_info(
            np.zeros((1010, 542, 3), dtype=np.uint8), texts
        )
        self.assertIsNotNone(info)
        self.assertEqual(info["phase"], "prep")
        self.assertEqual(info["minions"], [])
        bot.run_expedition_battle_step(info)
        # 无满血 OCR 时盲点小怪槽；冷却中仍不得点首领
        self.assertEqual(len(bot.clicks), 1)
        self.assertNotIn("expedition.boss.try", bot._branch_log_state)

    def test_prep_screenshot_never_treated_as_room(self):
        if not os.path.exists(PREP):
            self.skipTest("缺少 11-30 战斗准备页截图")
        bot = _bot()
        bot._ocr_engine = _engine()
        img = cv2.imread(PREP)
        texts = bot._ocr_text_boxes(img, min_score=0.5)
        self.assertIsNone(bot.expedition_page_info(img, texts), "战斗页不得判为组队房间")
        self.assertIsNotNone(bot.expedition_battle_info(img, texts))

    def test_minion_success_settle_not_prep_wait(self):
        """小怪结算层盖住准备页 HUD 时，不得空等小怪血条。"""
        if not os.path.exists(SETTLE):
            self.skipTest("缺少小怪结算截图")
        bot = _bot()
        bot._ocr_engine = _engine()
        img = _imread(SETTLE)
        self.assertIsNotNone(img)
        info = bot.expedition_battle_info(img)
        self.assertIsNotNone(info)
        self.assertEqual(info["phase"], "settlement")
        self.assertTrue(
            info.get("continue") or info.get("title"),
            "应识别「点击空白处继续」或「挑战成功」",
        )
        self.assertTrue(bot.run_expedition_battle_step(info))
        self.assertTrue(bot.clicks, "应点击关闭结算层")
        self.assertIn("expedition.settlement", bot._branch_log_state)
        self.assertNotIn("expedition.prep.wait", bot._branch_log_state)

    def test_settlement_phase_clicks_continue_text(self):
        bot = _bot()
        info = {
            "phase": "settlement",
            "continue": ("点击空白处继续", 272, 720, 0.86),
            "title": ("挑战成功", 273, 426, 0.66),
        }
        self.assertTrue(bot.run_expedition_battle_step(info))
        self.assertEqual(bot.clicks, [(739 + 272, 271 + 720)])

    def test_busy_screenshot_not_clickable_dialog(self):
        if not os.path.exists(BUSY):
            self.skipTest("缺少占用弹窗截图")
        bot = _bot()
        bot._ocr_engine = _engine()
        info = bot.expedition_battle_info(_imread(BUSY))
        self.assertEqual(info["phase"], "dialog_busy")
        bot.run_expedition_battle_step(info)
        self.assertIn("expedition.dialog.busy", bot._branch_log_state)
        self.assertNotIn("expedition.dialog.start", bot._branch_log_state)

    def test_locked_screenshot_not_clickable_dialog(self):
        if not os.path.exists(LOCKED):
            self.skipTest("缺少首领未解锁弹窗截图")
        bot = _bot()
        bot._ocr_engine = _engine()
        info = bot.expedition_battle_info(_imread(LOCKED))
        self.assertEqual(info["phase"], "dialog_locked")
        bot.run_expedition_battle_step(info)
        self.assertIn("expedition.dialog.locked", bot._branch_log_state)
        self.assertNotIn("expedition.dialog.start", bot._branch_log_state)

    def test_both_defeated_screenshot_prep_no_minions(self):
        if not os.path.exists(BOTH_DEAD):
            self.skipTest("缺少双击败准备页截图")
        bot = _bot()
        bot._ocr_engine = _engine()
        info = bot.expedition_battle_info(_imread(BOTH_DEAD))
        self.assertEqual(info["phase"], "prep")
        self.assertEqual(info["minions"], [])
        self.assertGreaterEqual(len(info.get("defeated") or []), 2)
        self.assertTrue(info.get("boss"))


if __name__ == "__main__":
    unittest.main()
