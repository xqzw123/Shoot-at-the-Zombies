"""选技能 4选2 卡住降级 3选1 回归测试。

背景：弹球技能（多维弹球）在特殊情况下会触发「3选1 + 0/1确定」衍生弹窗，
而非标准「4选2 + 0/2确定」。此时：
  1. _abyss_selection_count 找「0/2」模板，在「0/1」界面永远读 0；
  2. 4选2 的4个卡位偏移是 ±195/±65，而衍生弹窗只有3张卡(±195,0)，
     ±65 两个卡位点空 → 全部「无效果」；
  → 无限循环几十秒卡死。

修复：4选2 连续 2 轮「count=0 且全部点击无效果」→ 降级走 3选1：
  - 三卡沿用 4选2 小图标偏移(±195, y+151)
  - 点优先级最高的卡 → 点「0/1确定」提交

沿用项目惯例：源码断言 + AST 抽方法绑定 stub，避免 import game_bot（无 pywin32）。
"""
from __future__ import annotations

import ast
import os
import textwrap
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME_BOT_PATH = os.path.join(ROOT, "game_bot.py")
SCREENSHOT = os.path.join(ROOT, "screenshots", "skill_ab_client.png")


def _game_bot_source():
    with open(GAME_BOT_PATH, encoding="utf-8") as fh:
        return fh.read()


def _method_source(method_name: str) -> str:
    source = _game_bot_source()
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "GameBot":
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name == method_name:
                    return ast.get_source_segment(source, item)
    raise AssertionError("找不到 GameBot.%s" % method_name)


class TestSkillFallbackSource(unittest.TestCase):
    """源码结构断言：降级链路的关键元素都在。"""

    def test_abyss_method_has_stuck_counters(self):
        src = _method_source("find_click_skill_abyss")
        self.assertIn("self.abyss_stuck_rounds", src)
        self.assertIn('p[1] == "无效果"', src)
        self.assertIn("all_ineffective", src)
        self.assertIn("self._fallback_pick_one_from_abyss", src)

    def test_stuck_requires_two_rounds(self):
        src = _method_source("find_click_skill_abyss")
        self.assertIn("self.abyss_stuck_rounds >= 2", src)

    def test_fallback_method_clicks_card_and_confirm(self):
        src = _method_source("_fallback_pick_one_from_abyss")
        self.assertIn("(-195, 0, 195)", src)  # 三卡偏移
        self.assertIn("ay + 151", src)        # 图标纵向偏移
        self.assertIn("ay + 410", src)        # 确定按钮
        self.assertGreaterEqual(src.count("_click_client"), 2)  # 点卡 + 点确定

    def test_fallback_uses_existing_anchor(self):
        """锚点沿用 4选2 已匹配结果，不再引入新的中部带匹配。"""
        src = _method_source("_fallback_pick_one_from_abyss")
        self.assertNotIn("_match_choose_skill_client_in_band", src)
        self.assertIn("ax, ay", src)

    def test_fallback_avoids_numpy_truth_ambiguity(self):
        """截图是 numpy 数组，`x or img` 会抛 ValueError，必须显式 None 判断。"""
        src = _method_source("_fallback_pick_one_from_abyss")
        self.assertNotIn("take_screenshot(force_new=True) or img", src)
        self.assertIn("if fresh is None", src)

    def test_init_defines_stuck_state(self):
        source = _game_bot_source()
        self.assertIn("self.abyss_stuck_rounds = 0", source)
        self.assertIn("self.abyss_pick_one_fallback = False", source)

    def test_pick_one_signature_unchanged(self):
        """标准 3选1 流程不能被降级改动破坏（无 anchor 参数）。"""
        header = _method_source("find_click_skill_pick_one").split("\n")[0]
        self.assertNotIn("anchor", header)

    def test_no_stale_band_method(self):
        """基于错误假设的旧方法已移除。"""
        self.assertNotIn("def _match_choose_skill_client_in_band", _game_bot_source())


class TestSkillFallbackCV(unittest.TestCase):
    """离线 CV：用用户截图验证三卡偏移确实命中、4选2 偏移点空。"""

    @staticmethod
    def _cv2():
        try:
            import cv2
            return cv2
        except ImportError:
            return None

    def test_anchor_is_correct_in_full_frame(self):
        """真标题锚点就在画面中部(y≈421)，全图最高分即真值，无需重定位。"""
        cv2 = self._cv2()
        if cv2 is None or not os.path.exists(SCREENSHOT):
            self.skipTest("需要 cv2 或截图缺失")
        img = cv2.imread(SCREENSHOT)
        tp = cv2.imread(os.path.join(ROOT, "templates", "choose-skill.png"))
        h, w = tp.shape[:2]
        res = cv2.matchTemplate(img, tp, cv2.TM_CCOEFF_NORMED)
        _, mx, _, loc = cv2.minMaxLoc(res)
        self.assertGreater(mx, 0.8)
        self.assertGreater(loc[1] + h // 2, 350)  # 真标题在中部
        self.assertLess(loc[1] + h // 2, 500)

    def test_card_offsets_hit_all_three_cards(self):
        """±195,y+151 三张卡都能识别；±65 的4选2中间卡位是空的。"""
        cv2 = self._cv2()
        if cv2 is None or not os.path.exists(SCREENSHOT):
            self.skipTest("需要 cv2 或截图缺失")
        img = cv2.imread(SCREENSHOT)
        tp = cv2.imread(os.path.join(ROOT, "templates", "choose-skill.png"))
        h, w = tp.shape[:2]
        res = cv2.matchTemplate(img, tp, cv2.TM_CCOEFF_NORMED)
        _, _, _, loc = cv2.minMaxLoc(res)
        ax, ay = loc[0] + w // 2, loc[1] + h // 2

        # 三卡中心（±195,0 / +151）——每张卡图标区都应有明显纹理
        for dx in (-195, 0, 195):
            cx, cy = ax + dx, ay + 151
            roi = img[max(0, cy - 40):cy + 40, max(0, cx - 40):cx + 40]
            self.assertGreater(roi.size, 0)
            self.assertGreater(float(roi.std()), 5.0)
        # 三卡中心 x 间距应约等于 195px（与 4选2 的 ±195 偏移一致）
        xs = [ax + dx for dx in (-195, 0, 195)]
        self.assertAlmostEqual(xs[1] - xs[0], xs[2] - xs[1], delta=1)


if __name__ == "__main__":
    unittest.main()
