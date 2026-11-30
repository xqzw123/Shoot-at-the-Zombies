"""11-30 全模式审计回归：确认各模式仍有页面状态守卫，失配不再静默。

主线已改 OCR 锚点（见 test_mainline_ocr_regressions）；
环球/远征/深渊/元素/征途保留各自守卫，这里用源码断言防止后续重构丢失。
远征逻辑已按用户要求回退到原始版本，不在本文件覆盖范围内。
"""
import os
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _source():
    with open(os.path.join(ROOT, "game_bot.py"), encoding="utf-8") as f:
        return f.read()


def _bot():
    import game_bot
    bot = game_bot.GameBot.__new__(game_bot.GameBot)
    bot._branch_log_state = {}
    bot.match_log_enabled = False
    return bot


class TestModeObservabilityRegressions(unittest.TestCase):

    def test_huanqiu_has_team_state_guard(self):
        src = _source()
        start = src.index("            if self.mode == 0:")
        block = src[start:start + 3000]
        self.assertIn("find_in_huanqiu_team()", block)
        self.assertIn("find_click_huanqiu_challenge()", block)

    def test_abyss_has_pending_battle_guard(self):
        src = _source()
        start = src.index("            if self.mode == 4:")
        block = src[start:start + 1500]
        self.assertIn("self.abyss_pending_battle", block)
        self.assertIn("find_abyss_page()", block)

    def test_element_has_pending_battle_guard(self):
        src = _source()
        self.assertIn("self.element_pending_battle", _source())

    def test_zhentu_has_wait_and_room_guard(self):
        src = _source()
        start = src.index("            if self.mode == 6:")
        block = src[start:start + 5000]
        self.assertIn("self.zhentu_ready_waiting", block)
        self.assertIn("zhentu_verify_room_title()", block)

    def test_expedition_has_no_quick_exit(self):
        """11-30 起取消普通远征秒退；主线秒退保留。"""
        import game_bot
        # 1) 房间处理方法体里不再有秒退分支
        src = _source()
        body = _method_source("GameBot", "handle_expedition_team_state")
        self.assertNotIn("self.quick_exit", body)
        self.assertNotIn("force_click_stop", body)
        # 2) GUI 秒退勾选框仅主线可见
        gui = _method_source("GameBotGUI", "on_mode_changed")
        self.assertIn('if mode == "主线":', gui)
        self.assertNotIn('"普通远征", "主线"', gui)
        # 3) 启动时远征强制关掉 config 残留的 quick_exit
        start_bot = _method_source("GameBotGUI", "start_bot")
        self.assertIn("if mode in (2, 3):", start_bot)
        block = start_bot.split("if mode in (2, 3):", 1)[1].split("friend_invite_enabled", 1)[0]
        self.assertIn("quick_exit = False", block)
        # 4) 主线的战斗超时秒退仍在
        self.assertIn("self.mode == 1", src)
        self.assertIn("and self.quick_exit", src)


def _method_source(cls_name, method):
    import ast
    tree = ast.parse(_source())
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == cls_name:
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name == method:
                    return ast.get_source_segment(_source(), item)
    return ""


if __name__ == "__main__":
    unittest.main()
