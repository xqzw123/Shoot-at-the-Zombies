"""穷B战后回房：不再固定空等 30 秒。

场景：
- 刚打完还在原房间 → 不等待
- 刚抢进队 / 启动时已在房间 → 仍等房主
- 抢进队会清掉战后离房标记
- 离开确认框还在时保留标记
"""
import ast
import os
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _source():
    with open(os.path.join(ROOT, "game_bot.py"), encoding="utf-8") as f:
        return f.read()


def _method_source(method_name):
    source = _source()
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "GameBot":
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name == method_name:
                    return ast.get_source_segment(source, item)
    return ""


def _bot():
    import game_bot

    bot = game_bot.GameBot.__new__(game_bot.GameBot)
    bot.running = True
    bot._huanqiu_leave_after_clear = False
    bot._huanqiu_leave_seen_room = False
    bot._templates = {}
    bot.find_template = lambda name, threshold=0.8: bot._templates.get(name)
    bot.find_battling = lambda: False
    bot._wait_render = lambda seconds, step=0.1: None
    return bot


class TestHuanqiuPoorWaitRegressions(unittest.TestCase):
    def test_no_unconditional_sleep_30_in_poor_branch(self):
        src = _method_source("main_loop")
        self.assertNotIn("time.sleep(30)", src)
        self.assertIn("_huanqiu_poor_after_recruit", src)
        self.assertIn("joined = self.find_click_recruitment() is True", src)

    def test_recruitment_returns_bool(self):
        src = _method_source("find_click_recruitment")
        self.assertIn("return True", src)
        self.assertIn("return False", src)

    def test_return_sets_leave_flag_for_poor(self):
        src = _method_source("find_click_return")
        self.assertIn("_huanqiu_leave_after_clear = True", src)
        self.assertIn("rich_mode == 1", src)

    def test_post_clear_in_room_skips_wait(self):
        bot = _bot()
        bot._huanqiu_leave_after_clear = True
        bot._wait_huanqiu_host = mock.Mock(side_effect=AssertionError("should not wait"))
        waited, did_wait = bot._huanqiu_poor_after_recruit(False, True)
        self.assertEqual(waited, 0.0)
        self.assertFalse(did_wait)
        self.assertTrue(bot._huanqiu_leave_after_clear)
        self.assertTrue(bot._huanqiu_leave_seen_room)

    def test_joined_waits_and_clears_flag(self):
        bot = _bot()
        bot._huanqiu_leave_after_clear = True
        bot._huanqiu_leave_seen_room = True
        bot._wait_huanqiu_host = mock.Mock(return_value=1.2)
        waited, did_wait = bot._huanqiu_poor_after_recruit(True, True)
        self.assertEqual(waited, 1.2)
        self.assertTrue(did_wait)
        self.assertFalse(bot._huanqiu_leave_after_clear)
        self.assertFalse(bot._huanqiu_leave_seen_room)
        bot._wait_huanqiu_host.assert_called_once()

    def test_startup_in_room_still_waits(self):
        bot = _bot()
        bot._wait_huanqiu_host = mock.Mock(return_value=0.8)
        waited, did_wait = bot._huanqiu_poor_after_recruit(False, True)
        self.assertEqual(waited, 0.8)
        self.assertTrue(did_wait)

    def test_sure_dialog_keeps_leave_flag(self):
        bot = _bot()
        bot._huanqiu_leave_after_clear = True
        bot._huanqiu_leave_seen_room = True
        bot._templates["sure.png"] = (1, 1)
        bot._wait_huanqiu_host = mock.Mock(side_effect=AssertionError("should not wait"))
        waited, did_wait = bot._huanqiu_poor_after_recruit(False, False)
        self.assertEqual(waited, 0.0)
        self.assertFalse(did_wait)
        self.assertTrue(bot._huanqiu_leave_after_clear)
        self.assertTrue(bot._huanqiu_leave_seen_room)

    def test_left_room_clears_flag_without_sure(self):
        bot = _bot()
        bot._huanqiu_leave_after_clear = True
        bot._huanqiu_leave_seen_room = True
        waited, did_wait = bot._huanqiu_poor_after_recruit(False, False)
        self.assertEqual(waited, 0.0)
        self.assertFalse(did_wait)
        self.assertFalse(bot._huanqiu_leave_after_clear)
        self.assertFalse(bot._huanqiu_leave_seen_room)


if __name__ == "__main__":
    unittest.main()
