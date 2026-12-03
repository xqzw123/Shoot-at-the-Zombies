"""远征房间回归：用 OCR 文字锚点替代集体失配的房间模板。

覆盖：多副本（生化实验室/暗黑修道院/法老王墓穴）标题无关识别、
      真实截图房间判定、穷B房主重加不出票、穷B队员只准备、
      土豪房主 OCR 点开始游戏、exit 失配不再整段跳过队伍状态、
      房间内不重复导航、重加失败不重置等待计时、OCR 不可用显式兜底。
"""
import os
import time
import unittest
from unittest import mock

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOT = (
    "C:/Users/Administrator/.workbuddy/clipboard-images/"
    "clipboard-2026-11-30T14-28-40-109Z-a6fea654.jpg"
)

HOST_INFO = {
    "img": np.zeros((1010, 542, 3), dtype=np.uint8),
    "title": ("生化实验室", 138, 137, 0.75),
    "team": ("远征一队", 45, 772, 0.76),
    "start": ("开始游戏", 272, 921, 0.75),
    "hall": ("组队大厅", 504, 936, 0.72),
    "lock": ("房间锁", 504, 891, 0.74),
}
GUEST_INFO = dict(HOST_INFO, start=None)


def _bot(rich_mode=1):
    import game_bot
    bot = game_bot.GameBot.__new__(game_bot.GameBot)
    bot.game_window = (739, 271)
    bot.match_log_enabled = False
    bot._ocr_engine = None
    bot._ocr_load_failed = False
    bot._branch_log_state = {}
    bot.rich_mode = rich_mode
    bot.quick_exit = False
    bot.wait_time = 60
    bot.expedition_in_team_max_time = 0
    bot.clicks = []
    bot.click = lambda x, y, **kw: bot.clicks.append((x, y))
    # 状态机每轮取一帧；测试里用黑帧，真实截图用例自己传 img
    bot.take_screenshot = lambda **kw: np.zeros((1010, 542, 3), dtype=np.uint8)
    return bot


class TestExpeditionOcrRegressions(unittest.TestCase):

    def test_mode_branch_uses_ocr_step(self):
        with open(os.path.join(ROOT, "game_bot.py"), encoding="utf-8") as f:
            src = f.read()
        start = src.index("if self.mode in [2, 3]:")
        block = src[start:start + 320]
        self.assertIn("run_expedition_step", block)
        self.assertNotIn("find_expedition_team()", block)
        self.assertNotIn("等待时间剩余", block)

    def test_real_screenshot_recognizes_room(self):
        if not os.path.exists(SHOT):
            self.skipTest("缺少 11-30 远征房间截图")
        img = cv2.imread(SHOT)
        from rapidocr_onnxruntime import RapidOCR
        bot = _bot()
        bot._ocr_engine = RapidOCR()
        info = bot.expedition_page_info(img)
        self.assertIsNotNone(info, "应识别到远征房间结构锚点")
        self.assertIn("远征", info["team"][0])
        self.assertIn("开始游戏", info["start"][0])
        self.assertIn("组队大厅", info["hall"][0])
        self.assertEqual(info["title"][0], "生化实验室")
        self.assertTrue(bot._expedition_is_host(info))
        self.assertLess(abs(info["start"][1] - 272), 25)
        self.assertLess(abs(info["start"][2] - 921), 25)

    def test_all_dungeon_titles_share_same_anchors(self):
        """三个副本标题不同但房间锚点一致：判定不得依赖具体标题。"""
        bot = _bot()
        img = np.zeros((1010, 542, 3), dtype=np.uint8)
        for title in ("生化实验室", "暗黑修道院", "法老王墓穴"):
            boxes = [
                (title, 138, 137, 0.75),
                ("远征二队", 496, 772, 0.76),
                ("开始游戏", 272, 921, 0.75),
            ]
            with mock.patch.object(bot, "_ocr_text_boxes", return_value=boxes):
                info = bot.expedition_page_info(img)
            self.assertIsNotNone(info, f"{title} 应识别为远征房间")
            self.assertEqual(info["title"][0], title)
            self.assertTrue(bot._expedition_is_host(info))

    def test_poor_host_rejoins_instead_of_starting(self):
        bot = _bot(rich_mode=1)
        with mock.patch.object(bot, "expedition_page_info", return_value=HOST_INFO), \
             mock.patch.object(bot, "handle_expedition_team_state", return_value=False), \
             mock.patch.object(bot, "find_expedition_normal", return_value=True), \
             mock.patch.object(bot, "click_expedition_fast_join", return_value=True) as fast, \
             mock.patch.object(bot, "find_template", return_value=None), \
             mock.patch.object(bot, "find_click_expedition_ready", return_value=False), \
             mock.patch.object(bot, "find_click_sure"):
            self.assertTrue(bot.run_expedition_step(2))
        fast.assert_called_once()
        self.assertEqual(bot.clicks, [], "穷B房主绝不能点开始游戏出票")

    def test_poor_guest_only_ready(self):
        bot = _bot(rich_mode=1)
        with mock.patch.object(bot, "expedition_page_info", return_value=GUEST_INFO), \
             mock.patch.object(bot, "_get_ocr_engine", return_value=object()), \
             mock.patch.object(bot, "handle_expedition_team_state", return_value=False), \
             mock.patch.object(bot, "find_expedition_normal", return_value=True), \
             mock.patch.object(bot, "click_expedition_fast_join") as fast, \
             mock.patch.object(bot, "find_click_expedition_ready", return_value=True) as ready, \
             mock.patch.object(bot, "find_click_sure"):
            self.assertTrue(bot.run_expedition_step(2))
        fast.assert_not_called()
        ready.assert_called_once()

    def test_rich_host_clicks_start_by_ocr_position(self):
        bot = _bot(rich_mode=0)
        with mock.patch.object(bot, "expedition_page_info", return_value=HOST_INFO), \
             mock.patch.object(bot, "handle_expedition_team_state", return_value=False), \
             mock.patch.object(bot, "find_expedition_normal", return_value=True), \
             mock.patch.object(bot, "find_expedition_vice_captain", return_value=False), \
             mock.patch.object(bot, "find_base", return_value=None), \
             mock.patch.object(bot, "find_click_expedition_ready", return_value=False), \
             mock.patch.object(bot, "find_click_sure"):
            self.assertTrue(bot.run_expedition_step(2))
        self.assertEqual(bot.clicks, [(739 + 272, 271 + 921)])

    def test_in_room_never_navigates_to_lobby(self):
        bot = _bot(rich_mode=1)
        with mock.patch.object(bot, "expedition_page_info", return_value=HOST_INFO), \
             mock.patch.object(bot, "handle_expedition_team_state", return_value=False), \
             mock.patch.object(bot, "find_expedition_normal", return_value=True), \
             mock.patch.object(bot, "click_expedition_fast_join", return_value=False) as fast, \
             mock.patch.object(bot, "find_template", return_value=None), \
             mock.patch.object(bot, "find_in_huanqiu_team") as huanqiu, \
             mock.patch.object(bot, "find_click_base") as base, \
             mock.patch.object(bot, "find_click_experience") as experience, \
             mock.patch.object(bot, "swipe_up") as swipe, \
             mock.patch.object(bot, "find_click_expedition_challenge") as challenge, \
             mock.patch.object(bot, "find_click_expedition_ready", return_value=False), \
             mock.patch.object(bot, "find_click_sure"):
            bot.run_expedition_step(2)
        for call in (huanqiu, base, experience, swipe, challenge):
            call.assert_not_called()
        self.assertEqual(fast.call_count, 1, "重加失败时同一轮不得再点第二遍")

    def test_missing_exit_no_longer_skips_team_state(self):
        bot = _bot()
        with mock.patch.object(bot, "find_expedition_exit", return_value=None), \
             mock.patch.object(bot, "find_click_expedition_continue") as cont, \
             mock.patch.object(bot, "find_click_close") as close, \
             mock.patch.object(bot, "find_expedition_vice_captain_tag", return_value=False), \
             mock.patch.object(bot, "find_expedition_elite_tag", return_value=None), \
             mock.patch.object(bot, "find_expedition_health_100s", return_value=[]):
            self.assertFalse(bot.handle_expedition_team_state(HOST_INFO))
        cont.assert_called_once()
        close.assert_called_once()

    def test_failed_rejoin_does_not_reset_wait(self):
        bot = _bot()
        bot.expedition_in_team_max_time = 12345
        with mock.patch.object(bot, "find_click_expedition_team_hall", return_value=False), \
             mock.patch.object(bot, "find_click_fast_join_text", return_value=False), \
             mock.patch.object(bot, "click_template", return_value=False), \
             mock.patch.object(bot, "_log_throttled"), \
             mock.patch("time.sleep"):
            self.assertFalse(bot.click_expedition_fast_join(HOST_INFO))
        self.assertEqual(bot.expedition_in_team_max_time, 12345)

    def test_no_text_anchor_falls_back_to_templates(self):
        bot = _bot()
        with mock.patch.object(bot, "expedition_page_info", return_value=None), \
             mock.patch.object(bot, "find_template", side_effect=lambda n: (45, 772) if n == "expedition-team.png" else None), \
             mock.patch.object(bot, "take_screenshot", return_value=np.zeros((1010, 542, 3), dtype=np.uint8)), \
             mock.patch.object(bot, "handle_expedition_team_state", return_value=False), \
             mock.patch.object(bot, "find_expedition_normal", return_value=True), \
             mock.patch.object(bot, "click_expedition_fast_join", return_value=False), \
             mock.patch.object(bot, "find_click_expedition_ready", return_value=False), \
             mock.patch.object(bot, "find_click_sure"):
            self.assertTrue(bot.run_expedition_step(2))
        self.assertIn("expedition.fallback", bot._branch_log_state)

    def test_not_in_room_uses_shared_lobby_navigation(self):
        """12-01 卡在主线页：旧链路进不去历练大厅，必须复用征途的可靠导航。"""
        bot = _bot()
        bot._ocr_load_failed = True  # 黑帧无需真跑 OCR
        bot.running = True
        with mock.patch.object(bot, "expedition_battle_info", return_value=None), \
             mock.patch.object(bot, "expedition_page_info", return_value=None), \
             mock.patch.object(bot, "find_template", return_value=None), \
             mock.patch.object(bot, "find_in_huanqiu_team", return_value=False), \
             mock.patch.object(bot, "zhentu_navigate_to_lobby", return_value=True) as nav, \
             mock.patch.object(bot, "find_click_base") as base, \
             mock.patch.object(bot, "find_click_experience") as experience, \
             mock.patch.object(bot, "find_click_expedition_challenge", return_value=False) as challenge, \
             mock.patch.object(bot, "swipe_up") as swipe, \
             mock.patch("time.sleep"):
            self.assertFalse(bot.run_expedition_step(2))
        nav.assert_called_once_with(tag="远征")
        base.assert_not_called()
        experience.assert_not_called()
        self.assertEqual(challenge.call_count, 4)
        self.assertEqual(swipe.call_count, 4)

    def test_lobby_swipes_before_clicking_challenge(self):
        """大厅顶部是环球挑战；必须先上滑再点，否则会误进环球且看不到滑动。"""
        bot = _bot()
        bot._ocr_load_failed = True
        bot.running = True
        order = []

        def swipe(*_a, **_k):
            order.append("swipe")

        def challenge():
            order.append("challenge")
            return True

        with mock.patch.object(bot, "expedition_battle_info", return_value=None), \
             mock.patch.object(bot, "expedition_page_info", return_value=None), \
             mock.patch.object(bot, "find_template", return_value=None), \
             mock.patch.object(bot, "find_in_huanqiu_team", return_value=False), \
             mock.patch.object(bot, "zhentu_navigate_to_lobby", return_value=True), \
             mock.patch.object(bot, "find_click_expedition_challenge", side_effect=challenge), \
             mock.patch.object(bot, "swipe_up", side_effect=swipe), \
             mock.patch("time.sleep"):
            self.assertFalse(bot.run_expedition_step(2))
        self.assertGreaterEqual(len(order), 2)
        self.assertEqual(order[0], "swipe")
        self.assertEqual(order[1], "challenge")

    def test_misclick_huanqiu_continues_swiping(self):
        """点到环球房间后应退出并继续上滑，不能当成远征入口成功返回。"""
        bot = _bot()
        bot._ocr_load_failed = True
        bot.running = True
        clicks = {"n": 0}

        def challenge():
            clicks["n"] += 1
            return True

        # 进大厅前检查 False；第一次点挑战后 True（误进）；第二次 False（进对）
        huanqiu_checks = iter([False, True, False])

        with mock.patch.object(bot, "expedition_battle_info", return_value=None), \
             mock.patch.object(bot, "expedition_page_info", return_value=None), \
             mock.patch.object(bot, "find_template", return_value=None), \
             mock.patch.object(bot, "find_in_huanqiu_team", side_effect=lambda: next(huanqiu_checks, False)), \
             mock.patch.object(bot, "zhentu_navigate_to_lobby", return_value=True), \
             mock.patch.object(bot, "find_click_expedition_challenge", side_effect=challenge), \
             mock.patch.object(bot, "find_click_dont_battle_return") as leave, \
             mock.patch.object(bot, "swipe_up") as swipe, \
             mock.patch("time.sleep"):
            self.assertFalse(bot.run_expedition_step(2))
        self.assertEqual(clicks["n"], 2)
        leave.assert_called_once()
        self.assertGreaterEqual(swipe.call_count, 2)

    def test_lobby_navigation_failure_does_not_swipe_blindly(self):
        bot = _bot()
        bot._ocr_load_failed = True
        bot.running = True
        with mock.patch.object(bot, "expedition_battle_info", return_value=None), \
             mock.patch.object(bot, "expedition_page_info", return_value=None), \
             mock.patch.object(bot, "find_template", return_value=None), \
             mock.patch.object(bot, "find_in_huanqiu_team", return_value=False), \
             mock.patch.object(bot, "zhentu_navigate_to_lobby", return_value=False), \
             mock.patch.object(bot, "find_click_expedition_challenge") as challenge, \
             mock.patch.object(bot, "swipe_up") as swipe:
            # 导航失败返回 True：本轮已处理，主循环 continue，不盲滑也不乱点继续
            self.assertTrue(bot.run_expedition_step(2))
        challenge.assert_not_called()
        swipe.assert_not_called()

    def test_mainline_misentry_clicks_base_before_nav(self):
        """误入主线卡关页时必须先点基地，不能只打日志。"""
        bot = _bot()
        bot.running = True
        h = 1010
        texts = [
            ("普通", 200, int(0.25 * h), 0.9),
            ("开始游戏", 270, int(0.75 * h), 0.9),
        ]
        with mock.patch.object(bot, "_get_ocr_engine", return_value=object()), \
             mock.patch.object(bot, "_ocr_text_boxes", return_value=texts), \
             mock.patch.object(bot, "expedition_battle_info", return_value=None), \
             mock.patch.object(bot, "expedition_page_info", return_value=None), \
             mock.patch.object(bot, "find_template", return_value=None), \
             mock.patch.object(bot, "find_in_huanqiu_team", return_value=False), \
             mock.patch.object(bot, "find_click_base") as base, \
             mock.patch.object(bot, "zhentu_navigate_to_lobby", return_value=True) as nav, \
             mock.patch.object(bot, "find_click_expedition_challenge", return_value=False), \
             mock.patch.object(bot, "swipe_up"), \
             mock.patch("time.sleep"):
            bot.run_expedition_step(2)
        base.assert_called_once()
        nav.assert_called_once_with(tag="远征")


if __name__ == "__main__":
    unittest.main()
