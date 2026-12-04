"""主线自动下一关回归：结算页分流 + 右箭头推进 + 锁关卡退回。

判据按用户 2026-12-04 提供的四张实测截图：
  成功页 → 底部「奖励总览」/「伤害统计」+ 无「再来一次」；中部「恭喜获得」辅助
  失败页 → 底部「再来一次」（中部「已获得奖励」辅助）
  标题「完美通关」/「挑战失败」和中部文字会被通知遮盖，不能单独依赖。
  卡关页 → 左右箭头切换关卡；下一关未解锁时中间是灰锁、无开始游戏按钮
"""
import os
import time
import unittest
from unittest import mock

import numpy as np

import game_bot

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _bot():
    import game_bot
    bot = game_bot.GameBot.__new__(game_bot.GameBot)
    bot.game_window = (739, 271)
    bot.match_log_enabled = False
    bot._ocr_engine = object()  # 非空，避免走 OCR 缺失兜底
    bot._ocr_load_failed = False
    bot._branch_log_state = {}
    bot.mode = 1
    bot.quick_exit = False
    bot.mainline_auto_next = True
    bot.mainline_pending_advance = False
    bot.mainline_advance_clicked = False
    bot.mainline_advance_since = 0.0
    bot.mainline_advance_title = None
    bot.mainline_difficulty_ready = False
    bot.mainline_last_start_ts = 0.0
    bot.battle_count = 0
    bot.last_battle_count_time = 0.0
    bot.on_battle_count_changed = None
    bot.clicks = []
    bot.click = lambda x, y, **kw: bot.clicks.append((x, y))
    bot.battle_count_add = lambda: setattr(bot, "battle_count", bot.battle_count + 1)
    bot.take_screenshot = lambda **kw: np.zeros((1010, 542, 3), dtype=np.uint8)
    return bot


class TestMainlineAutoNext(unittest.TestCase):

    def test_settlement_uses_congrats_and_reward_not_titles(self):
        """成功/失败判据必须是「恭喜获得」「已获得奖励」，不能用易被遮盖的标题。"""
        import game_bot
        img = np.zeros((1010, 542, 3), dtype=np.uint8)
        with mock.patch.object(game_bot.GameBot, "_ocr_text_boxes", return_value=[
            ("完美通关", 271, 131, 0.70),   # 会被通知遮盖，仅干扰项
            ("恭喜获得", 274, 216, 0.79),
        ]):
            bot = _bot()
            info = bot.mainline_settlement_info(img=img, texts=None)
            self.assertEqual(info["kind"], "success")
        with mock.patch.object(game_bot.GameBot, "_ocr_text_boxes", return_value=[
            ("挑战失败", 273, 132, 0.70),
            ("已获得奖励", 276, 216, 0.75),
        ]):
            info = bot.mainline_settlement_info(img=img, texts=None)
            self.assertEqual(info["kind"], "fail")

    def test_settlement_survives_notification_covering_middle(self):
        """通知遮住中部「恭喜获得」时，靠底部「奖励总览」仍能判成功；
        失败页靠底部「再来一次」判失败。这是 12-04 线上失效的根因回归。"""
        import game_bot
        img = np.zeros((1010, 542, 3), dtype=np.uint8)
        bot = _bot()
        # 成功页：中部被通知遮住，只剩底部锚点
        texts = [("奖励总览", 97, 758, 0.79), ("伤害统计", 271, 758, 0.75), ("返回", 379, 851, 0.66)]
        info = bot.mainline_settlement_info(img=img, texts=texts)
        self.assertIsNotNone(info)
        self.assertEqual(info["kind"], "success")
        # 失败页：底部「再来一次」区分
        texts.append(("再来一次", 163, 851, 0.79))
        info = bot.mainline_settlement_info(img=img, texts=texts)
        self.assertEqual(info["kind"], "fail")

    def test_settlement_falls_back_to_return_template(self):
        """OCR 全被通知遮住时：return.png 模板兜底识别结算页，避免被通用返回点掉。
        实测 return.png 结算页 0.92、卡关页 0.34。12-04 第二次线上失效回归。"""
        bot = _bot()
        img = np.zeros((1010, 542, 3), dtype=np.uint8)
        # OCR 读不到任何结算文字
        with mock.patch.object(game_bot.GameBot, "mainline_settlement_info", return_value=None), \
             mock.patch.object(game_bot.GameBot, "take_screenshot", return_value=img), \
             mock.patch.object(game_bot.GameBot, "find_template", side_effect=lambda n, t=0.8: (300, 851) if n == "return.png" else None), \
             mock.patch.object(game_bot.GameBot, "_ocr_text_boxes", return_value=[("返回", 379, 851, 0.66)]), \
             mock.patch.object(game_bot.GameBot, "run_mainline_settlement_step", return_value=True) as step:
            self.assertTrue(bot._mainline_try_settlement())
        self.assertEqual(step.call_args[0][0]["kind"], "success")
        # return.png 不匹配时不能兜底（卡关页 0.34 < 0.88）
        with mock.patch.object(game_bot.GameBot, "mainline_settlement_info", return_value=None), \
             mock.patch.object(game_bot.GameBot, "take_screenshot", return_value=img), \
             mock.patch.object(game_bot.GameBot, "find_template", return_value=None), \
             mock.patch.object(game_bot.GameBot, "run_mainline_settlement_step", return_value=True) as step:
            self.assertFalse(bot._mainline_try_settlement())
        step.assert_not_called()

    def test_settlement_fallback_distinguishes_fail_by_retry_template(self):
        """兜底里 OCR 漏读「再来一次」时，模板命中仍判失败，避免误进下一关。"""
        bot = _bot()
        img = np.zeros((1010, 542, 3), dtype=np.uint8)
        def find_template(name, threshold=0.8):
            if name == "return.png":
                return (300, 851)
            if name == "mainline-retry.png":
                return (163, 851)
            return None
        with mock.patch.object(game_bot.GameBot, "mainline_settlement_info", return_value=None), \
             mock.patch.object(game_bot.GameBot, "take_screenshot", return_value=img), \
             mock.patch.object(game_bot.GameBot, "find_template", side_effect=find_template), \
             mock.patch.object(game_bot.GameBot, "_ocr_text_boxes", return_value=[]), \
             mock.patch.object(game_bot.GameBot, "run_mainline_settlement_step", return_value=True) as step:
            self.assertTrue(bot._mainline_try_settlement())
        self.assertEqual(step.call_args[0][0]["kind"], "fail")

    def test_settlement_requires_y_band(self):
        """标题栏出现的「恭喜获得」不应被误判为结算页。"""
        import game_bot
        img = np.zeros((1010, 542, 3), dtype=np.uint8)
        with mock.patch.object(game_bot.GameBot, "_ocr_text_boxes", return_value=[
            ("恭喜获得", 274, 50, 0.79),
        ]):
            bot = _bot()
            self.assertIsNone(bot.mainline_settlement_info(img=img, texts=None))

    def test_success_settlement_points_return_and_marks_advance(self):
        bot = _bot()
        info = {
            "kind": "success",
            "texts": [("返回", 379, 851, 0.66)],
        }
        with mock.patch.object(bot, "_client_xy", side_effect=lambda x, y: (739 + x, 271 + y)):
            self.assertTrue(bot.run_mainline_settlement_step(info))
        self.assertTrue(bot.mainline_pending_advance)
        self.assertFalse(bot.mainline_advance_clicked)
        self.assertEqual(bot.battle_count, 1)

    def test_fail_settlement_replays_current_level(self):
        bot = _bot()
        bot.mainline_pending_advance = True
        info = {
            "kind": "fail",
            "texts": [("再来一次", 163, 851, 0.79)],
        }
        with mock.patch.object(bot, "_client_xy", side_effect=lambda x, y: (739 + x, 271 + y)):
            self.assertTrue(bot.run_mainline_settlement_step(info))
        self.assertFalse(bot.mainline_pending_advance)
        self.assertEqual(bot.battle_count, 1)

    def test_intercept_happens_before_generic_actions(self):
        """源码顺序：主线结算拦截必须在通用领取/返回之前，否则返回被先点掉。"""
        with open(os.path.join(ROOT, "game_bot.py"), encoding="utf-8") as f:
            src = f.read()
        # 外层拦截：早于 find_click_receive()
        outer = src.index("self._mainline_try_settlement()")
        receive = src.index("self.find_click_receive()", outer)
        self.assertLess(outer, receive)
        # 内层拦截：必须在 find_battling() 之前，否则结算页不被判为战斗中
        # 时直接 break，拦截走不到，最终落回外层被通用返回点掉。
        while_pos = src.index("while True and self.running:")
        inner = src.index("self._mainline_try_settlement()", while_pos)
        battling = src.index("battling = self.find_battling()", while_pos)
        self.assertLess(inner, battling)

    def test_locked_next_level_steps_back_and_clears_pending(self):
        """下一关是锁页：点左箭头退回，清 pending，不再尝试右箭头。"""
        bot = _bot()
        bot.mainline_pending_advance = True
        info = {"img": np.zeros((1010, 542, 3), dtype=np.uint8), "difficulty": [("普通", 215, 218, 0.66)], "start": ("开始游戏", 271, 782, 0.8)}
        with mock.patch.object(game_bot.GameBot, "mainline_page_info", return_value=info), \
             mock.patch.object(game_bot.GameBot, "find_template", return_value=(1000, 700)), \
             mock.patch.object(game_bot.GameBot, "click_template", return_value=True) as click:
            self.assertTrue(bot.run_mainline_step())
        click.assert_any_call("mainline-prev-arrow.png", sleep_after=0.4)
        self.assertFalse(bot.mainline_pending_advance)

    def test_advance_without_original_title_uses_short_wait(self):
        """原关卡标题被通知遮住读不到时：1.5 秒短等待即放行，不等 8 秒超时。"""
        bot = _bot()
        bot.mainline_pending_advance = True
        bot.mainline_advance_clicked = True
        bot.mainline_advance_title = None
        info = {"img": np.zeros((1010, 542, 3), dtype=np.uint8), "difficulty": [("普通", 215, 218, 0.66)], "start": ("开始游戏", 271, 782, 0.8)}
        # 尚未到 1.5s：保持等待
        bot.mainline_advance_since = time.time()
        with mock.patch.object(game_bot.GameBot, "mainline_page_info", return_value=info), \
             mock.patch.object(game_bot.GameBot, "find_template", return_value=None), \
             mock.patch.object(game_bot.GameBot, "_mainline_level_title", return_value=None):
            self.assertTrue(bot.run_mainline_step())
        self.assertTrue(bot.mainline_pending_advance)
        # 超过 1.5s：放行，走开始游戏
        bot.mainline_advance_since = time.time() - 2
        with mock.patch.object(game_bot.GameBot, "mainline_page_info", return_value=info), \
             mock.patch.object(game_bot.GameBot, "find_template", return_value=None), \
             mock.patch.object(game_bot.GameBot, "_mainline_level_title", return_value=None):
            self.assertTrue(bot.run_mainline_step())
        self.assertFalse(bot.mainline_pending_advance)
        self.assertFalse(bot.mainline_advance_clicked)

    def test_advance_confirmed_by_title_change(self):
        """点右箭头后只有关卡标题变化才放行，否则保持等待。"""
        bot = _bot()
        bot.mainline_pending_advance = True
        bot.mainline_advance_clicked = True
        bot.mainline_advance_title = "101.物流大厅"
        info = {"img": np.zeros((1010, 542, 3), dtype=np.uint8), "difficulty": [("普通", 215, 218, 0.66)], "start": ("开始游戏", 271, 782, 0.8)}
        with mock.patch.object(game_bot.GameBot, "mainline_page_info", return_value=info), \
             mock.patch.object(game_bot.GameBot, "find_template", return_value=None), \
             mock.patch.object(game_bot.GameBot, "_mainline_level_title", return_value="102.中转站"):
            self.assertTrue(bot.run_mainline_step())
        self.assertFalse(bot.mainline_pending_advance)
        self.assertFalse(bot.mainline_advance_clicked)

    def test_advance_timeout_falls_back_to_current_level(self):
        """右箭头点击无效：8 秒超时后清状态，保持当前关继续打。"""
        bot = _bot()
        bot.mainline_pending_advance = True
        bot.mainline_advance_clicked = True
        bot.mainline_advance_title = "101.物流大厅"
        bot.mainline_advance_since = time.time() - 20
        info = {"img": np.zeros((1010, 542, 3), dtype=np.uint8), "difficulty": [("普通", 215, 218, 0.66)], "start": ("开始游戏", 271, 782, 0.8)}
        with mock.patch.object(game_bot.GameBot, "mainline_page_info", return_value=info), \
             mock.patch.object(game_bot.GameBot, "find_template", return_value=None), \
             mock.patch.object(game_bot.GameBot, "_mainline_level_title", return_value="101.物流大厅"):
            self.assertTrue(bot.run_mainline_step())
        self.assertFalse(bot.mainline_pending_advance)

    def test_auto_next_disabled_leaves_original_flow(self):
        """未勾选时完全走原有逻辑，不推进下一关。"""
        bot = _bot()
        bot.mainline_auto_next = False
        bot.mainline_pending_advance = True
        info = {"img": np.zeros((1010, 542, 3), dtype=np.uint8), "difficulty": [("普通", 215, 218, 0.66)], "start": ("开始游戏", 271, 782, 0.8)}
        with mock.patch.object(game_bot.GameBot, "mainline_page_info", return_value=info), \
             mock.patch.object(game_bot.GameBot, "_client_xy", side_effect=lambda x, y: (739 + x, 271 + y)):
            self.assertTrue(bot.run_mainline_step())
        self.assertTrue(bot.mainline_pending_advance)  # 状态未被推进逻辑消费
        self.assertTrue(any(x == 739 + 271 for x, _ in bot.clicks))  # 点了开始游戏


    def test_return_intercepts_settlement_on_same_frame(self):
        """通用返回命中时必须用同一帧判结算页并接管。

        回归 2026-12-05 线上失效：拦截点用 force_new 另截一帧，与
        find_click_return() 之间隔着 find_click_skill()（force_new 刷帧 +
        OCR 耗时），结算页在这期间弹出 → 拦截看帧 A（战斗画面）漏判，
        通用返回看帧 B（结算页）点掉，成功意图丢失。诊断日志已证实
        "关键词齐全但拦截未触发"。这里断言判定用的是缓存帧（同一帧）。
        """
        img = np.zeros((1010, 542, 3), dtype=np.uint8)
        settle = {"img": img, "texts": [], "kind": "success", "anchor": None}
        with mock.patch.object(game_bot.GameBot, "find_template", return_value=(300, 851)), \
             mock.patch.object(game_bot.GameBot, "mainline_settlement_info", return_value=settle) as info, \
             mock.patch.object(game_bot.GameBot, "run_mainline_settlement_step", return_value=True) as step, \
             mock.patch.object(game_bot.GameBot, "_ocr_text_boxes", return_value=[]):
            bot = _bot()
            bot.current_battle_time = 0
            bot._mutual_on_battle_finished = lambda: None
            bot.take_screenshot = lambda **kw: img
            bot.find_click_return()
        step.assert_called_once()
        self.assertEqual(bot.clicks, [])  # 通用返回不得再点掉结算页
        self.assertIs(info.call_args.kwargs.get("img"), img)  # 必须传同一帧

    def test_return_falls_back_when_settlement_text_missing(self):
        """同帧 OCR 读不到结算关键词时不接管，保持原有通用返回行为。"""
        img = np.zeros((1010, 542, 3), dtype=np.uint8)
        with mock.patch.object(game_bot.GameBot, "find_template", return_value=(300, 851)), \
             mock.patch.object(game_bot.GameBot, "mainline_settlement_info", return_value=None), \
             mock.patch.object(game_bot.GameBot, "run_mainline_settlement_step") as step, \
             mock.patch.object(game_bot.GameBot, "_ocr_text_boxes", return_value=[]):
            bot = _bot()
            bot.current_battle_time = 0
            bot._mutual_on_battle_finished = lambda: None
            bot.take_screenshot = lambda **kw: img
            bot.find_click_return()
        step.assert_not_called()
        self.assertEqual(bot.clicks, [(300, 851)])

    def test_return_not_intercepted_in_other_mode(self):
        """非主线模式不介入结算判定，行为完全不变。"""
        img = np.zeros((1010, 542, 3), dtype=np.uint8)
        with mock.patch.object(game_bot.GameBot, "find_template", return_value=(300, 851)), \
             mock.patch.object(game_bot.GameBot, "mainline_settlement_info") as info, \
             mock.patch.object(game_bot.GameBot, "run_mainline_settlement_step") as step, \
             mock.patch.object(game_bot.GameBot, "_ocr_text_boxes", return_value=[]):
            bot = _bot()
            bot.mode = 2
            bot.current_battle_time = 0
            bot._mutual_on_battle_finished = lambda: None
            bot.take_screenshot = lambda **kw: img
            bot.find_click_return()
        info.assert_not_called()
        step.assert_not_called()
        self.assertEqual(bot.clicks, [(300, 851)])


if __name__ == "__main__":
    unittest.main()
