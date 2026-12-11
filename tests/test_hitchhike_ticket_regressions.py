"""环球「蹭好友票」：只等好友邀请，进错房就离开。"""
import ast
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _source():
    with open(os.path.join(ROOT, "game_bot.py"), encoding="utf-8") as f:
        return f.read()


def _method_source(method_name):
    source = _source()
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name in ("GameBot", "GameBotGUI"):
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name == method_name:
                    return ast.get_source_segment(source, item)
    return ""


def _bot():
    import game_bot

    bot = game_bot.GameBot.__new__(game_bot.GameBot)
    bot.friend_name = "牛油果"
    bot.hitchhike_mode = False
    bot.mutual_mode = False
    bot._mutual_role = None
    bot._hitchhike_join_ts = 0.0
    bot._hitchhike_leave_streak = 0
    return bot


class TestHitchhikeTicket(unittest.TestCase):
    def test_waiting_invite_hitchhike_without_role(self):
        bot = _bot()
        bot.hitchhike_mode = True
        self.assertTrue(bot._waiting_friend_invite())

    def test_waiting_invite_mutual_needs_accept_role(self):
        bot = _bot()
        bot.mutual_mode = True
        bot._mutual_role = "invite"
        self.assertFalse(bot._waiting_friend_invite())
        bot._mutual_role = "accept"
        self.assertTrue(bot._waiting_friend_invite())

    def test_leave_when_host_not_friend(self):
        bot = _bot()
        self.assertTrue(bot._hitchhike_should_leave([("路人甲", "路人甲")]))
        self.assertFalse(
            bot._hitchhike_should_leave([("牛油果", "牛油果（14738服）")])
        )
        self.assertFalse(bot._hitchhike_should_leave([]))
        # OCR 左右排反时好友仍在画面里，不能离房
        self.assertFalse(
            bot._hitchhike_should_leave([("自己", "自己"), ("牛油果", "牛油果")])
        )

    def test_leave_needs_two_frames_and_skips_join_grace(self):
        bot = _bot()
        strangers = [("路人甲", "路人甲")]
        bot._hitchhike_join_ts = 100.0
        self.assertFalse(bot._hitchhike_try_leave(strangers, now=102.0))
        bot._hitchhike_join_ts = 0.0
        self.assertFalse(bot._hitchhike_try_leave(strangers, now=20.0))
        self.assertTrue(bot._hitchhike_try_leave(strangers, now=21.0))
        self.assertFalse(bot._hitchhike_try_leave([], now=22.0))

    def test_init_sets_hitchhike_flag(self):
        src = _method_source("__init__")
        self.assertIn("hitchhike_mode = rich_mode == 4", src)

    def test_accept_gate_uses_waiting_invite(self):
        src = _method_source("_mutual_try_accept")
        self.assertIn("_waiting_friend_invite", src)
        self.assertNotIn("self._mutual_role != \"accept\"", src)

    def test_main_loop_hitchhike_waits_and_leaves(self):
        src = _method_source("main_loop")
        self.assertIn("hitchhike_mode", src)
        self.assertIn("rich_mode == 4", src)
        self.assertIn("_hitchhike_try_leave", src)
        self.assertNotRegex(
            src,
            r"if self\.rich_mode == 4:.*?find_click_huanqiu_challenge",
        )

    def test_ui_radio_and_friend_required(self):
        src = _source()
        self.assertIn("蹭好友票", src)
        self.assertIn("value=4", src)
        start = _method_source("start_bot")
        self.assertIn("rich_mode == 4", start)
        changed = _method_source("on_rich_mode_changed")
        self.assertIn("rich in (0, 3, 4)", changed)


if __name__ == "__main__":
    unittest.main()
