"""元素试炼：主塔扫荡后转副塔 + 满层不再下滑 回归。

约定（用户确认）：
- 主塔出现「扫荡」不点扫荡，返回塔页打亮副塔
- 副塔：有速通先点 → 关恭喜获得 → 再挑战；次数用完或扫荡则换塔
- 置灰副塔跳过；全部亮塔耗尽则停止
- 不写死 1400，以扫荡为满层信号
"""
from __future__ import annotations

import ast
import os
import textwrap
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME_BOT_PATH = os.path.join(ROOT, "game_bot.py")
TEMPLATES = os.path.join(ROOT, "templates")
FIXTURES = os.path.join(ROOT, "tests", "fixtures")


def _game_bot_source():
    with open(GAME_BOT_PATH, encoding="utf-8") as fh:
        return fh.read()


def _method_source(class_name: str, method_name: str) -> str:
    tree = ast.parse(_game_bot_source())
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name == method_name:
                    return ast.get_source_segment(_game_bot_source(), item)
    raise AssertionError("找不到 %s.%s" % (class_name, method_name))


def _bind_method(method_name: str):
    src = _method_source("GameBot", method_name)
    wrapped = "class _Stub:\n" + textwrap.indent(src, "    ")
    ns = {"time": time, "os": os, "cv2": __import__("cv2"), "np": __import__("numpy")}
    exec(compile(wrapped, GAME_BOT_PATH, "exec"), ns)
    return ns["_Stub"]()


class TestElementSideTowerTemplates(unittest.TestCase):
    def test_sweep_speed_reward_templates_exist(self):
        for name in (
            "element-sweep.png",
            "element-speedclear.png",
            "element-reward-congrats.png",
        ):
            path = os.path.join(TEMPLATES, name)
            self.assertTrue(os.path.isfile(path), "缺少模板 %s" % path)

    def test_templates_match_fixture_screenshots(self):
        import cv2
        import numpy as np

        def _read(path):
            data = np.fromfile(path, dtype=np.uint8)
            return cv2.imdecode(data, cv2.IMREAD_COLOR)

        pairs = (
            ("element-sweep.png", "element_core_sweep.png", 0.85),
            ("element-sweep.png", "element_core_sweep_live.png", 0.85),
            ("element-speedclear.png", "element_side_speedclear.png", 0.9),
            ("element-reward-congrats.png", "element_reward_congrats.png", 0.9),
        )
        for tpl_name, fix_name, thr in pairs:
            tpl = _read(os.path.join(TEMPLATES, tpl_name))
            img = _read(os.path.join(FIXTURES, fix_name))
            self.assertIsNotNone(tpl, tpl_name)
            self.assertIsNotNone(img, fix_name)
            score = cv2.minMaxLoc(cv2.matchTemplate(img, tpl, cv2.TM_CCOEFF_NORMED))[1]
            self.assertGreaterEqual(score, thr, "%s on %s" % (tpl_name, fix_name))


class TestElementSweepStopsScroll(unittest.TestCase):
    def test_find_element_sweep_uses_template(self):
        bot = _bind_method("find_element_sweep")
        with mock.patch.object(bot, "find_template", create=True, return_value=(220, 200)) as ft:
            self.assertTrue(bot.find_element_sweep())
            ft.assert_called_with("element-sweep.png", threshold=0.85)

    def test_mode5_sweep_returns_instead_of_lobby_scroll(self):
        """详情页出现扫荡时必须返回，不得落到 scroll_lobby_down。"""
        src = _method_source("GameBot", "main_loop")
        start = src.index("元素试炼模式")
        end = src.index("点击领取", start)
        block = src[start:end]
        self.assertIn("find_element_sweep", block)
        # 以「记耗尽+返回」的满层分支为准（pending 里也会提到 sweep）
        idx_sweep = block.index("_element_mark_current_tower_done")
        idx_scroll = block.index("scroll_lobby_down")
        self.assertLess(idx_sweep, idx_scroll, "扫荡判定须在历练大厅下滑之前")
        sweep_region = block[idx_sweep : idx_sweep + 400]
        self.assertIn(
            "find_click_element_back",
            sweep_region,
            "扫荡后应点返回离开详情页",
        )

    def test_mode5_detail_back_guards_before_lobby_scroll(self):
        """扫荡模板失配时，详情页深色返回仍须拦截下滑。"""
        src = _method_source("GameBot", "main_loop")
        start = src.index("元素试炼模式")
        end = src.index("点击领取", start)
        block = src[start:end]
        self.assertIn("find_element_detail_back", block)
        self.assertLess(
            block.index("find_element_detail_back"),
            block.index("scroll_lobby_down"),
            "详情页兜底须在大厅下滑之前",
        )


class TestElementLitSideTowers(unittest.TestCase):
    def test_lit_slots_on_fixture_exclude_grey(self):
        """塔页截图：只应检出亮副塔（动能/极寒），置灰塔不进列表。"""
        import cv2
        import numpy as np

        bot = _bind_method("list_lit_element_side_towers")
        data = np.fromfile(os.path.join(FIXTURES, "element_tower_select.png"), dtype=np.uint8)
        img = cv2.imdecode(data, cv2.IMREAD_COLOR)
        self.assertIsNotNone(img)
        lit = bot.list_lit_element_side_towers(img)
        self.assertIsInstance(lit, list)
        self.assertGreaterEqual(len(lit), 1, "应至少检出一座亮副塔")
        self.assertLessEqual(len(lit), 3, "置灰塔不应被当成可打")
        # 返回 (index, client_x, client_y)
        for item in lit:
            self.assertEqual(len(item), 3)
            idx, x, y = item
            self.assertIsInstance(idx, int)
            self.assertTrue(80 <= x <= 500)
            self.assertTrue(250 <= y <= 700)

    def test_mode5_tower_page_prefers_side_after_core_done(self):
        src = _method_source("GameBot", "main_loop")
        start = src.index("元素试炼模式")
        end = src.index("点击领取", start)
        block = src[start:end]
        self.assertIn("element_core_done", block)
        self.assertIn("find_click_element_side_tower", block)
        # 核心已完成时不应无条件点核心塔
        self.assertIn("find_click_element_core_tower", block)


class TestElementSpeedclearAndStop(unittest.TestCase):
    def test_speedclear_and_reward_close_methods(self):
        bot_sc = _bind_method("find_click_element_speedclear")
        with mock.patch.object(bot_sc, "find_template", create=True, return_value=(260, 470)) as ft, \
             mock.patch.object(bot_sc, "click", create=True) as click, \
             mock.patch.object(time, "sleep"):
            self.assertTrue(bot_sc.find_click_element_speedclear())
            ft.assert_called_with("element-speedclear.png", threshold=0.85)
            click.assert_called_once()

        bot_rw = _bind_method("find_click_element_reward_close")
        bot_rw.game_window = (100, 50, 544, 1011)
        with mock.patch.object(bot_rw, "find_template", create=True, return_value=(270, 360)) as ft, \
             mock.patch.object(bot_rw, "click", create=True) as click, \
             mock.patch.object(time, "sleep"):
            self.assertTrue(bot_rw.find_click_element_reward_close())
            ft.assert_called_with("element-reward-congrats.png", threshold=0.8)
            # 点空白关闭：客户区中下部
            args = click.call_args[0]
            self.assertEqual(args[0], 100 + 272)

    def test_mode5_stops_when_all_lit_towers_exhausted(self):
        src = _method_source("GameBot", "main_loop")
        start = src.index("元素试炼模式")
        end = src.index("点击领取", start)
        block = src[start:end]
        self.assertIn("find_click_element_side_tower", block)
        self.assertIn("_element_mark_current_tower_done", block)
        self.assertIn("running = False", block)
        self.assertIn("亮副塔已全部打完", block)
        # side_done 集合在选塔方法里过滤已耗尽槽位
        side_src = _method_source("GameBot", "find_click_element_side_tower")
        self.assertIn("element_side_done", side_src)

    def test_mode5_repeated_start_clicks_means_no_chance_stop(self):
        """待战斗中连续点「开始游戏」无效 = 次数用完，应停止而非空转。"""
        src = _method_source("GameBot", "main_loop")
        start = src.index("元素试炼模式")
        end = src.index("点击领取", start)
        block = src[start:end]
        self.assertIn("element_start_click_streak", block)
        idx = block.index("待战斗中点开始游戏")
        region = block[idx : idx + 900]
        self.assertIn("element_start_click_streak", region)
        self.assertIn("running = False", region)
        self.assertIn("连续点开始游戏无效", region)


if __name__ == "__main__":
    unittest.main()
