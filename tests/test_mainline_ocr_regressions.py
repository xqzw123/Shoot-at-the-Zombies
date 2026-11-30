"""主线卡关页回归：用 OCR 文字锚点替代失配美术模板，杜绝反复点「战斗」TAB。

覆盖：模式分支不再调用旧入口链、真实截图识别普通/精英/开始游戏、
      已选普通不空点、误选精英会点回普通、页内不再点战斗TAB、
      离页才点一次TAB、开始游戏冷却、OCR 不可用显式兜底。
"""
import ast
import os
import time
import unittest
from unittest import mock

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOT = (
    "C:/Users/Administrator/.workbuddy/clipboard-images/"
    "clipboard-2026-11-30T14-11-33-613Z-f88e678f.jpg"
)


def _method_source(method_name):
    with open(os.path.join(ROOT, "game_bot.py"), encoding="utf-8") as f:
        source = f.read()
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "GameBot":
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name == method_name:
                    return ast.get_source_segment(source, item), source
    return "", source


def _bot():
    import game_bot
    bot = game_bot.GameBot.__new__(game_bot.GameBot)
    bot.game_window = (100, 50)
    bot.match_log_enabled = False
    bot._ocr_engine = None
    bot._ocr_load_failed = False
    bot._branch_log_state = {}
    bot.mainline_difficulty_ready = False
    bot.mainline_last_start_ts = 0
    bot.clicks = []
    bot.click = lambda x, y, **kw: bot.clicks.append((x, y))
    return bot


class TestMainlineOcrRegressions(unittest.TestCase):

    def test_mode1_branch_no_old_entry_chain(self):
        """mode=1 不得再走 find_click_start_button + find_click_card 死循环链。"""
        with open(os.path.join(ROOT, "game_bot.py"), encoding="utf-8") as f:
            main_loop = f.read()
        marker = "if self.mode == 1:"
        start = main_loop.index(marker)
        block = main_loop[start:start + 160]
        self.assertIn("run_mainline_step()", block)
        self.assertNotIn("find_click_start_button()", block)
        self.assertNotIn("find_click_card()", block)

    def test_page_info_uses_text_anchors_not_stale_templates(self):
        src, _ = _method_source("mainline_page_info")
        src = src.split('"""', 2)[-1]  # 只看可执行代码，说明性 docstring 允许提到旧模板
        for anchor in ("普通", "精英", "开始游戏"):
            self.assertIn(anchor, src)
        for stale in ("card-normal-1.png", "card-normal.png", "card-start.png"):
            self.assertNotIn(stale, src)

    def test_real_screenshot_detects_difficulty_and_start(self):
        if not os.path.exists(SHOT):
            self.skipTest("缺少 11-30 主线截图")
        img = cv2.imread(SHOT)
        bot = _bot()
        info = bot.mainline_page_info(img)
        self.assertIsNotNone(info, "应识别到卡关页结构锚点")
        diff = {t[0] for t in info["difficulty"]}
        self.assertTrue({"普通", "精英"}.issubset(diff), diff)
        self.assertIn("开始游戏", info["start"][0])
        self.assertLess(abs(info["start"][1] - 271), 25)
        self.assertLess(abs(info["start"][2] - 828), 25)

    def test_green_selected_normal_is_not_clicked(self):
        if not os.path.exists(SHOT):
            self.skipTest("缺少 11-30 主线截图")
        img = cv2.imread(SHOT)
        bot = _bot()
        info = bot.mainline_page_info(img)
        scores = {
            t[0]: bot._tab_green_score(img, t[1], t[2])
            for t in info["difficulty"]
        }
        self.assertGreater(scores["普通"], scores["精英"] + 20, scores)
        bot._mainline_ensure_normal(info)
        self.assertEqual(bot.clicks, [], "已选普通时不应重复点标签")

    def test_elite_selected_clicks_normal_by_ocr_position(self):
        if not os.path.exists(SHOT):
            self.skipTest("缺少 11-30 主线截图")
        img = cv2.imread(SHOT)
        bot = _bot()
        info = bot.mainline_page_info(img)
        # 合成「精英被选中」：把两个标签区域的底色互换（只影响颜色判据，不影响 OCR 坐标）。
        fake = img.copy()
        normal = next(x for x in info["difficulty"] if x[0] == "普通")
        elite = next(x for x in info["difficulty"] if x[0] == "精英")
        nx, ny, ex, ey = int(normal[1]), int(normal[2]), int(elite[1]), int(elite[2])
        normal_patch = img[ny - 14:ny + 14, nx - 45:nx + 45].copy()
        elite_patch = img[ey - 14:ey + 14, ex - 45:ex + 45].copy()
        fake[ny - 14:ny + 14, nx - 45:nx + 45] = elite_patch   # 普通变棕底
        fake[ey - 14:ey + 14, ex - 45:ex + 45] = normal_patch  # 精英变绿底
        fake_info = dict(info)
        fake_info["img"] = fake
        bot._mainline_ensure_normal(fake_info)
        self.assertEqual(len(bot.clicks), 1, "精英选中时应点一次普通")
        self.assertLess(abs(bot.clicks[0][0] - (100 + 215)), 25)
        self.assertLess(abs(bot.clicks[0][1] - (50 + 262)), 25)

    def test_on_page_clicks_start_only_never_battle_tab(self):
        bot = _bot()
        img = np.zeros((1010, 542, 3), dtype=np.uint8)
        img[248:276, 170:260] = (50, 160, 160)  # 普通标签绿底：已选中，不应再点
        info = {
            "img": img,
            "difficulty": [("普通", 215, 262, 0.7), ("精英", 350, 262, 0.7)],
            "start": ("开始游戏", 271, 828, 0.65),
        }
        with mock.patch.object(bot, "mainline_page_info", return_value=info), \
             mock.patch.object(bot, "find_template", side_effect=AssertionError("页内不应找战斗TAB")):
            bot.run_mainline_step()
        self.assertEqual(len(bot.clicks), 1)
        self.assertEqual(bot.clicks[0], (371, 878))

    def test_off_page_clicks_battle_tab_once(self):
        bot = _bot()
        with mock.patch.object(bot, "mainline_page_info", return_value=None), \
             mock.patch.object(bot, "_get_ocr_engine", return_value=object()), \
             mock.patch.object(bot, "find_template", side_effect=lambda name, th: (240, 924) if name == "battle-1.png" else None):
            bot.run_mainline_step()
            bot.run_mainline_step()
        self.assertEqual(bot.clicks, [(240, 924), (240, 924)], "每轮只在不在页面时点一次TAB")

    def test_start_cooldown_prevents_double_click(self):
        bot = _bot()
        info = {
            "img": np.zeros((1010, 542, 3), dtype=np.uint8),
            "difficulty": [("普通", 215, 262, 0.7)],
            "start": ("开始游戏", 271, 828, 0.65),
        }
        with mock.patch.object(bot, "mainline_page_info", return_value=info):
            bot.run_mainline_step()
            bot.run_mainline_step()
        self.assertEqual(len(bot.clicks), 1, "3 秒冷却内不得重复点开始游戏")

    def test_ocr_unavailable_uses_explicit_fallback(self):
        bot = _bot()
        with mock.patch.object(bot, "mainline_page_info", return_value=None), \
             mock.patch.object(bot, "_get_ocr_engine", return_value=None), \
             mock.patch.object(bot, "find_click_card") as legacy:
            bot.run_mainline_step()
        legacy.assert_called_once_with()
        self.assertIn("mainline.noocr", bot._branch_log_state)

    def test_find_text_returns_client_coords(self):
        if not os.path.exists(SHOT):
            self.skipTest("缺少 11-30 主线截图")
        img = cv2.imread(SHOT)
        bot = _bot()
        from rapidocr_onnxruntime import RapidOCR
        bot._ocr_engine = RapidOCR()
        bot._ocr_load_failed = False
        pos = bot.find_text("开始游戏", img=img, min_score=0.5)
        self.assertIsNotNone(pos)
        self.assertLess(abs(pos[0] - 271), 25)
        self.assertLess(abs(pos[1] - 828), 25)


if __name__ == "__main__":
    unittest.main()
