"""3选1 卡位点位回归（2026-11-29 元素试炼空转 3 分钟）。

现象：元素/核心试炼里出现「局内升级」的大卡三选一（选择技能标题中心 y≈275、
图标中心 y≈+205），而代码写死小卡点位 ±150/+278（对应标题 y≈195）。

后果（用户日志）：
  [元素] 3选1 翻牌0/3 优先顺序=[0, 1, 2] → 点卡位0(未识别)
  三张图标全部落在卡片描述文字上 → 模板分 0.28~0.42 → rank 全 999
  → 排序退化为默认顺序 → 每轮盲点最左一张，连续 3 分钟。

修复：3选1 全模式统一用带状 ROI（±165/+243，half 95x115，min_tpl_side 60），
一档覆盖 小卡(+278) 与 大卡(+205)；标题栏 OCR ROI 同时放宽到 -145/-95。
"""
from __future__ import annotations

import ast
import os
import unittest

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME_BOT_PATH = os.path.join(ROOT, "game_bot.py")
TPL_DIR = os.path.join(ROOT, "templates")

# 合成图基准（客户区 542x1010，锚点 = 「选择技能」标题中心）
BAND_OFFSETS = [(-165, 243), (0, 243), (165, 243)]
SMALL_CARD_ICON = [(-150, 278), (0, 278), (150, 278)]   # 锚点 y≈195 的那一套
BIG_CARD_ICON = [(-165, 205), (0, 205), (165, 205)]     # 锚点 y≈275 的那一套


def _source() -> str:
    with open(GAME_BOT_PATH, encoding="utf-8") as fh:
        return fh.read()


def _method_source(method_name: str) -> str:
    source = _source()
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "GameBot":
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name == method_name:
                    return ast.get_source_segment(source, item)
    raise AssertionError("找不到 GameBot.%s" % method_name)


def _bot():
    import game_bot
    bot = game_bot.GameBot.__new__(game_bot.GameBot)
    bot.template_dir = TPL_DIR
    bot.template_cache = {}
    bot.match_log_enabled = False
    bot.skill_capture_enabled = False
    bot.screenshot_dir = os.path.join(ROOT, "screenshots")
    bot._ocr_engine = None
    bot._ocr_load_failed = False
    bot.mode = 5
    bot.exclude_element_ammo = False
    name2tpl = {s["name"]: s["template"] for s in game_bot.SKILL_LIST}
    bot.priority_skills = [
        name2tpl[n] for n in ("空投轰炸", "温压弹", "时空裂隙", "跃迁电子", "枪械")
    ]
    bot.priority_derivatives = {}
    return bot


def _canvas_with_icons(anchor_y: int, offsets, icons):
    """在客户区画布上按给定偏移贴三张真实技能图标，返回 (img, 锚点)。"""
    import cv2

    rng = np.random.default_rng(20261129)
    img = rng.integers(90, 130, size=(1010, 542, 3), dtype=np.uint8)
    ax = 280
    for (dx, dy), name in zip(offsets, icons):
        icon = cv2.imread(os.path.join(TPL_DIR, name))
        if icon is None:
            raise unittest.SkipTest("缺少模板 %s" % name)
        h, w = icon.shape[:2]
        cx, cy = ax + dx, anchor_y + dy
        img[cy - h // 2: cy - h // 2 + h, cx - w // 2: cx - w // 2 + w] = icon
    return img, (ax, anchor_y)


class TestPickOneLayoutSource(unittest.TestCase):
    """源码断言：点位只留一套带状，旧的 ±150/+278 不得复活。"""

    def test_band_offsets_unchanged(self):
        src = _method_source("_card_offsets_3_band_icon")
        self.assertIn("(-165, 243)", src)

    def test_legacy_small_card_offsets_removed(self):
        source = _source()
        self.assertNotIn("def _card_offsets_3_icon", source)
        self.assertNotIn("(-150, 278)", source)

    def test_pick_one_uses_band_roi(self):
        src = _method_source("find_click_skill_pick_one")
        self.assertIn("self._card_offsets_3_band_icon()", src)
        self.assertIn("roi_half = (95, 115)", src)
        self.assertIn("min_tpl_side = 60", src)
        self.assertNotIn("band_roi", src, "点位不再按模式分叉")

    def test_element_gate_leaves_room_for_big_card(self):
        """大卡 3选1 锚点 y≈275，4选2 y≈342，分界必须留出这段余量。"""
        src = _method_source("find_click_skill_element")
        self.assertIn("ay >= 310", src)
        self.assertNotIn("ay > 280", src)
        self.assertNotIn("band_roi", src)

    def test_element_gate_falls_back_to_4of2_badge(self):
        """不要拿「x/2」按钮当判据：弹球衍生弹窗是「0/1确定」，0/2 模板也能到 0.84。"""
        src = _method_source("find_click_skill_element")
        self.assertNotIn("_abyss_badge", src)
        self.assertIn("0.84", src, "把 0/1 弹窗的实测分写进注释，避免后人再踩")

    def test_derivative_ocr_roi_covers_title_edges(self):
        header = _method_source("_ocr_card_derivative").split("\n")[0]
        self.assertIn("top=-145", header)
        self.assertIn("bottom=-95", header)

    def test_debug_shot_only_when_ocr_also_fails(self):
        """大图衍生卡打不到图标模板，但 OCR 能读标题，不该每轮刷诊断截图。"""
        src = _method_source("find_click_skill_pick_one")
        self.assertLess(
            src.index("use_derivative_name=True"),
            src.index("_save_skill_debug"),
            "诊断截图必须放在带 OCR 的最终决策之后",
        )


class TestBandCoversBothLayouts(unittest.TestCase):
    """离线 CV：同一套带状点位，小卡/大卡两种布局都要三张全中。"""

    def _slots(self, anchor_y, offsets):
        try:
            import cv2  # noqa: F401
        except ImportError:
            self.skipTest("需要 cv2")
        import game_bot

        bot = _bot()
        img, (ax, ay) = _canvas_with_icons(
            anchor_y, offsets, ["skill-wyd.png", "skill-kt.png", "skill-sx.png"]
        )
        centers = [(ax + dx, ay + dy) for dx, dy in BAND_OFFSETS]
        ordered, detail = game_bot.GameBot._preferred_skill_slots(
            bot, img, centers, scale=bot.SKILL_TPL_SCALE_PICK_ONE,
            return_detail=True, roi_half=(95, 115), min_tpl_side=60,
            use_ocr=False, do_capture=False,
        )
        return ordered, detail

    def _assert_all_three(self, anchor_y, icon_offsets):
        ordered, detail = self._slots(anchor_y, icon_offsets)
        ranks = [d[1] for d in detail]
        self.assertTrue(all(r < 999 for r in ranks), f"三张应全识别，实际 rank={ranks}")
        names = [d[3] for d in detail]
        self.assertIn("温压弹", names[0])
        self.assertIn("空投轰炸", names[1])
        # 空投轰炸是最高优先 → 排序第一必须是卡位 1
        self.assertEqual(ordered[0], 1, f"应优先空投轰炸，实际顺序 {ordered}")

    def test_small_card_layout(self):
        """锚点 y≈195（元素专属三选一/翻牌前）：图标 +278。"""
        self._assert_all_three(195, SMALL_CARD_ICON)

    def test_big_card_layout(self):
        """锚点 y≈275（局内升级三选一/翻牌后）：图标 +205。"""
        self._assert_all_three(275, BIG_CARD_ICON)


class TestElementGateBadge(unittest.TestCase):
    """反面证据：3选1 卡面下方没有「x/2」那排字，别再用它做布局判据。"""

    def test_3pick_screens_have_no_2badge(self):
        """3选1 诊断截图上「0/2」模板分始终很低，说明它不能当 4选2 判据。"""
        shot_dir = os.path.join(ROOT, "screenshots")
        if not os.path.isdir(shot_dir):
            self.skipTest("缺少截图目录")
        names = [n for n in sorted(os.listdir(shot_dir.encode())) if b"unrecognized" in n]
        if not names:
            self.skipTest("缺少 3选1 诊断截图")
        import cv2
        import game_bot

        bot = _bot()
        for name in names:
            path = os.path.join(shot_dir.encode(), name)
            img = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                continue
            anchor = bot._match_choose_skill_client(img, threshold=0.55)
            if not anchor:
                continue
            # 3选1 屏上不该有 4选2 的确定按钮 → 按「张数」读永远是 0
            self.assertEqual(
                bot._abyss_selection_count(img, anchor[0], anchor[1]), 0,
                f"{name!r} 不应读出 4选2 张数",
            )


if __name__ == "__main__":
    unittest.main()
