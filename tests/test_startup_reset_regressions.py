"""启动通用归位回归：任意界面启动 → 一路返回到基地主页。

覆盖：双模板+左下角位置约束识别、归位循环、房间确认框处理、
      调用位置（模式循环前）、ESC 中断、误匹配防护。
"""
import ast
import os
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _method_source(method_name):
    with open(os.path.join(ROOT, "game_bot.py"), encoding="utf-8") as f:
        source = f.read()
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "GameBot":
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name == method_name:
                    return ast.get_source_segment(source, item)
    return ""


def _bind_method(method_name):
    import game_bot
    bot = game_bot.GameBot.__new__(game_bot.GameBot)
    bot.template_dir = os.path.join(ROOT, "templates")
    bot.template_cache = {}
    bot.game_window = None
    bot.running = True
    return bot, getattr(bot, method_name)


class TestStartupResetRegressions(unittest.TestCase):

    def test_two_templates_for_both_backgrounds(self):
        """双模板必须同时存在：深色底+橙黄底，覆盖不同页面渲染。"""
        self.assertTrue(os.path.exists(os.path.join(ROOT, "templates", "back-universal.png")))
        self.assertTrue(os.path.exists(os.path.join(ROOT, "templates", "back-universal-dark.png")))
        src = _method_source("find_back_button")
        self.assertIn("back-universal.png", src)
        self.assertIn("back-universal-dark.png", src)

    def test_position_guard_excludes_false_positives(self):
        """必须限制左下角(x<110,y>880)，否则选技能/基地页误匹配会被当返回。"""
        src = _method_source("find_back_button")
        self.assertIn("cx < 110", src)
        self.assertIn("cy > 880", src)
        self.assertIn("score >= 0.8", src)

    def test_real_shots_recognize_back_on_three_pages(self):
        """三张启动页截图左下角返回按钮都必须被识别。"""
        import cv2
        _, fn = _bind_method("find_back_button")
        shots = [
            "C:/Users/Administrator/.workbuddy/clipboard-images/clipboard-2026-11-29T14-55-32-046Z-c48dcfb2.jpg",  # 核心试炼
            "C:/Users/Administrator/.workbuddy/clipboard-images/clipboard-2026-11-29T14-55-32-051Z-ef4e0859.jpg",  # 历练大厅
            "C:/Users/Administrator/.workbuddy/clipboard-images/clipboard-2026-11-29T14-55-32-054Z-db481490.jpg",  # 元素塔
        ]
        for p in shots:
            img = cv2.imread(p)
            if img is None:
                self.skipTest("缺少启动页截图 %s" % p)
            self.assertIsNotNone(fn(img), "应识别到返回按钮: %s" % os.path.basename(p))

    def test_base_and_skill_popup_have_no_back(self):
        """基地主页(归位终点)与选技能弹窗不得被误判为有返回按钮。"""
        import cv2
        _, fn = _bind_method("find_back_button")
        base = cv2.imread("C:/Users/Administrator/.workbuddy/clipboard-images/clipboard-2026-11-29T12-01-36-825Z-7dd7f73f.jpg")
        if base is not None:
            self.assertIsNone(fn(base), "基地主页是归位终点，不应有返回")
        skill = cv2.imread(os.path.join(ROOT, "screenshots", "skill_ab_client.png"))
        if skill is not None:
            self.assertIsNone(fn(skill), "选技能弹窗不应误判为返回")

    def test_reset_loops_until_no_back(self):
        """归位循环：连续有返回→点，直到无返回→停。"""
        bot, fn = _bind_method("reset_to_home_on_start")
        bot.take_screenshot = mock.Mock(return_value=object())
        # 前2次有返回，第3次无返回
        bot.find_back_button = mock.Mock(side_effect=[(10, 20), (10, 20), None])
        bot.find_template = mock.Mock(return_value=None)
        bot.click = mock.Mock()
        bot._wait_render = mock.Mock()
        self.assertTrue(fn())
        self.assertEqual(bot.click.call_count, 2)
        self.assertEqual(bot.find_back_button.call_count, 3)

    def test_reset_stops_when_running_false(self):
        """ESC 停止后归位立即退出，不再继续点击。"""
        bot, fn = _bind_method("reset_to_home_on_start")
        bot.running = False
        bot.take_screenshot = mock.Mock(return_value=object())
        bot.click = mock.Mock()
        self.assertFalse(fn())
        bot.click.assert_not_called()

    def test_reset_handles_leave_team_confirm(self):
        """房间页返回会弹确认框：必须点「确定」继续退出，否则卡死。"""
        bot, fn = _bind_method("reset_to_home_on_start")
        bot.take_screenshot = mock.Mock(return_value=object())
        # 第一次弹确认框→点确定；之后无返回→结束
        bot.find_template = mock.Mock(side_effect=[object(), None])
        bot.click_template = mock.Mock(return_value=True)
        bot.find_back_button = mock.Mock(return_value=None)
        bot._wait_render = mock.Mock()
        self.assertTrue(fn())
        bot.click_template.assert_called_once_with("zhentu-leave-sure.png")

    def test_reset_called_before_mode_loop(self):
        """归位必须在主循环 while 之前调用一次，且征途要求回真基地主页。"""
        src = _method_source("main_loop")
        reset_pos = src.find("self.reset_to_home_on_start(")
        while_pos = src.find("while self.running")
        self.assertGreater(reset_pos, 0)
        self.assertLess(reset_pos, while_pos, "归位应在主循环之前")
        self.assertEqual(src.count("self.reset_to_home_on_start("), 1)
        self.assertIn("require_base_home=(self.mode == 6)", src)

    def test_reset_has_step_cap(self):
        """归位必须有最大次数上限，防止死循环点同一个返回箭头。"""
        src = _method_source("reset_to_home_on_start")
        self.assertIn("max_steps", src)
        self.assertIn("range(max_steps)", src)

    def test_zhentu_home_page_clicks_base_tab(self):
        """征途从主线卡关首页启动：无返回但首页判据命中 → 先点底部基地TAB。"""
        bot, fn = _bind_method("reset_to_home_on_start")
        bot.game_window = (1001, 211, 542, 1010)
        bot.take_screenshot = mock.Mock(return_value=object())
        bot.find_back_button = mock.Mock(return_value=None)
        # find_template 返回绝对屏幕坐标；基地TAB客户区(345,965) → 绝对(1346,1176)
        found = {
            "battle-1.png": (1274, 1174),
            "start-game-button.png": (1273, 1036),
            "base.png": (1346, 1176),
        }
        bot.find_template = mock.Mock(
            side_effect=lambda name, threshold=0.8: found.get(name))
        bot.click = mock.Mock()
        bot._wait_render = mock.Mock()
        self.assertTrue(fn(require_base_home=True))
        bot.click.assert_called_once_with(1346, 1176)
        # 点完基地后重新检视一帧，再按原逻辑收尾
        self.assertEqual(bot.find_back_button.call_count, 2)

    def test_real_base_page_does_not_click_base_tab(self):
        """真正基地主页不命中首页判据 → 不额外点基地TAB。"""
        bot, fn = _bind_method("reset_to_home_on_start")
        bot.game_window = (1001, 211, 542, 1010)
        bot.take_screenshot = mock.Mock(return_value=object())
        bot.find_back_button = mock.Mock(return_value=None)
        bot.find_template = mock.Mock(return_value=None)
        bot.click = mock.Mock()
        self.assertTrue(fn(require_base_home=True))
        bot.click.assert_not_called()

    def test_other_modes_keep_original_reset(self):
        """非征途模式不传 require_base_home → 首页也不会多点一次基地TAB。"""
        src = _method_source("reset_to_home_on_start")
        self.assertIn("require_base_home=False", src)
        self.assertIn("if require_base_home and not base_tab_clicked", src)


if __name__ == "__main__":
    unittest.main()
