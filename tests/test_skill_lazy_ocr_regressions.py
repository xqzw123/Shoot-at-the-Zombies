"""选技能懒 OCR + 翻牌结果复用回归。

目标（指标 3）：
  - 图标已唯一决定优先卡时，最终决策 0 次 OCR
  - 同族需衍生细分 / 排除弹药 / 未识别 时只 OCR 必要卡位
  - 3选1 最终帧复用翻牌 detail，不无条件二次全匹配
"""
from __future__ import annotations

import ast
import os
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME_BOT_PATH = os.path.join(ROOT, "game_bot.py")
TPL_DIR = os.path.join(ROOT, "templates")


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


def _bot(**kwargs):
    import game_bot

    bot = game_bot.GameBot.__new__(game_bot.GameBot)
    bot.template_dir = TPL_DIR
    bot.template_cache = {}
    bot.match_log_enabled = False
    bot.skill_capture_enabled = False
    bot.screenshot_dir = os.path.join(ROOT, "screenshots")
    bot._ocr_engine = object()  # 非空，避免走「引擎不可用」短路
    bot._ocr_load_failed = False
    bot.mode = 0
    bot.exclude_element_ammo = False
    bot._skill_ocr_call_count = 0
    name2tpl = {s["name"]: s["template"] for s in game_bot.SKILL_LIST}
    bot.priority_skills = [
        name2tpl[n] for n in ("空投轰炸", "电极柱", "枪械", "温压弹", "时空裂隙")
    ]
    bot.priority_derivatives = {
        "空投轰炸": ["精准打击", "轰炸扩张", "连续轰炸"],
        "电极柱": ["额外电极", "延长连线", "宽度增加"],
        "枪械": ["连发", "齐射", "子弹弹射"],
        "温压弹": ["热能焚身", "温压弹连发", "超爆弹"],
        "时空裂隙": ["急剧膨胀", "裂隙扩张", "多重裂隙"],
    }
    for k, v in kwargs.items():
        setattr(bot, k, v)
    return bot


def _detail(*rows):
    """rows: (slot, rank, score, name)"""
    return [tuple(r) for r in rows]


class TestSlotsNeedingSkillOcr(unittest.TestCase):
    def test_unique_families_need_no_ocr(self):
        bot = _bot()
        detail = _detail(
            (0, 0, 0.95, "空投轰炸"),
            (1, 1, 0.93, "电极柱"),
            (2, 3, 0.91, "温压弹"),
        )
        self.assertEqual(bot._slots_needing_skill_ocr(detail), frozenset())

    def test_same_family_with_derivatives_needs_those_slots(self):
        bot = _bot()
        detail = _detail(
            (0, 0, 0.95, "空投轰炸"),
            (1, 0, 0.90, "空投轰炸"),
            (2, 1, 0.93, "电极柱"),
        )
        self.assertEqual(bot._slots_needing_skill_ocr(detail), frozenset({0, 1}))

    def test_unrecognized_needs_ocr(self):
        bot = _bot()
        detail = _detail(
            (0, 999, 0.0, "未识别"),
            (1, 1, 0.93, "电极柱"),
            (2, 3, 0.91, "温压弹"),
        )
        self.assertEqual(bot._slots_needing_skill_ocr(detail), frozenset({0}))

    def test_gun_with_exclude_ammo_needs_ocr(self):
        bot = _bot(exclude_element_ammo=True)
        detail = _detail(
            (0, 0, 0.95, "空投轰炸"),
            (1, 2, 0.92, "枪械"),
            (2, 3, 0.91, "温压弹"),
        )
        self.assertEqual(bot._slots_needing_skill_ocr(detail), frozenset({1}))

    def test_gun_without_exclude_unique_no_ocr(self):
        bot = _bot(exclude_element_ammo=False)
        detail = _detail(
            (0, 0, 0.95, "空投轰炸"),
            (1, 2, 0.92, "枪械"),
            (2, 3, 0.91, "温压弹"),
        )
        self.assertEqual(bot._slots_needing_skill_ocr(detail), frozenset())


class TestPreferredLazyOcr(unittest.TestCase):
    def test_unique_priority_skips_ocr_even_when_need_ocr_true(self):
        """配置开了衍生偏好时 _need_skill_ocr 为真，但图标已唯一则不得 OCR。"""
        bot = _bot()
        calls = {"n": 0}

        def fake_deriv(img, cx, cy, half_w=70, top=-145, bottom=-95):
            calls["n"] += 1
            return "精准打击"

        def fake_name(img, cx, cy):
            calls["n"] += 1
            return "精准打击"

        bot._ocr_card_derivative = fake_deriv
        bot._ocr_card_name = fake_name
        bot._match_templates_in_roi = mock.Mock(
            side_effect=[0.95, 0.93, 0.91]  # 三张一次命中优先列表前几项
        )

        # 用 icon_detail 跳过真实匹配，直接测 OCR 门闩
        icon_detail = _detail(
            (0, 0, 0.95, "空投轰炸"),
            (1, 1, 0.93, "电极柱"),
            (2, 3, 0.91, "温压弹"),
        )
        ordered, detail = bot._preferred_skill_slots(
            img=None,
            client_centers=[(100, 200), (200, 200), (300, 200)],
            return_detail=True,
            use_ocr=True,
            use_derivative_name=True,
            icon_detail=icon_detail,
        )
        self.assertEqual(calls["n"], 0)
        self.assertEqual(ordered[0], 0)
        self.assertEqual(bot._skill_ocr_call_count, 0)

    def test_tie_family_ocrs_only_tied_slots(self):
        bot = _bot()
        ocr_slots = []

        def fake_deriv(img, cx, cy, half_w=70, top=-145, bottom=-95):
            # 用 cx 区分卡位：100/200/300
            slot = {100: 0, 200: 1, 300: 2}[int(cx)]
            ocr_slots.append(slot)
            bot._skill_ocr_call_count += 1
            return "精准打击" if slot == 0 else "轰炸扩张"

        bot._ocr_card_derivative = fake_deriv
        bot._ocr_card_name = lambda *a, **k: ""
        icon_detail = _detail(
            (0, 0, 0.95, "空投轰炸"),
            (1, 0, 0.90, "空投轰炸"),
            (2, 1, 0.93, "电极柱"),
        )
        ordered, detail = bot._preferred_skill_slots(
            img=object(),
            client_centers=[(100, 200), (200, 200), (300, 200)],
            return_detail=True,
            use_ocr=True,
            use_derivative_name=True,
            icon_detail=icon_detail,
        )
        self.assertEqual(sorted(ocr_slots), [0, 1])
        self.assertEqual(ordered[0], 0, "精准打击应排在轰炸扩张前")
        self.assertEqual(bot._skill_ocr_call_count, 2)

    def test_icon_detail_skips_template_match(self):
        bot = _bot()
        bot._match_templates_in_roi = mock.Mock(return_value=0.99)
        icon_detail = _detail(
            (0, 0, 0.95, "空投轰炸"),
            (1, 1, 0.93, "电极柱"),
            (2, 3, 0.91, "温压弹"),
        )
        bot._preferred_skill_slots(
            img=object(),
            client_centers=[(100, 200), (200, 200), (300, 200)],
            use_ocr=False,
            icon_detail=icon_detail,
        )
        bot._match_templates_in_roi.assert_not_called()


class TestPickOneReuseSource(unittest.TestCase):
    def test_pick_one_reuses_flip_detail(self):
        src = _method_source("find_click_skill_pick_one")
        self.assertIn("icon_detail=", src)
        self.assertIn("_slots_needing_skill_ocr", src)

    def test_pick_one_logs_ocr_count(self):
        src = _method_source("find_click_skill_pick_one")
        self.assertIn("ocr=", src)
        self.assertIn("_skill_ocr_call_count", src)

    def test_pick_one_flip_sticky_source(self):
        """翻牌高分卡位粘滞，避免每帧 Phase1+2 重扫。"""
        src = _method_source("find_click_skill_pick_one")
        self.assertIn("sticky", src)
        self.assertIn("sticky_detail", src)
        slots_src = _method_source("_preferred_skill_slots")
        self.assertIn("sticky_detail", slots_src)


class TestSkillSpikeOpts(unittest.TestCase):
    def test_unrecognized_diag_default_off(self):
        import game_bot

        self.assertIs(game_bot.GameBot.SKILL_UNRECOGNIZED_DIAG, False)

    def test_known_family_skips_effect_ocr_fallback(self):
        """大类已识别、仅为偏好细分：卡顶失败不得再跑效果描述 OCR。"""
        bot = _bot()
        name_calls = []

        def fake_deriv(img, cx, cy, half_w=70, top=-145, bottom=-95):
            bot._skill_ocr_call_count += 1
            return ""

        def fake_name(img, cx, cy, half_w=70, top=35, bottom=105):
            name_calls.append(int(cx))
            bot._skill_ocr_call_count += 1
            return "不该读到"

        bot._ocr_card_derivative = fake_deriv
        bot._ocr_card_name = fake_name
        icon_detail = _detail(
            (0, 0, 0.95, "空投轰炸"),
            (1, 0, 0.90, "空投轰炸"),
            (2, 1, 0.93, "电极柱"),
        )
        ordered, detail = bot._preferred_skill_slots(
            img=object(),
            client_centers=[(100, 200), (200, 200), (300, 200)],
            return_detail=True,
            use_ocr=True,
            use_derivative_name=True,
            icon_detail=icon_detail,
        )
        self.assertEqual(name_calls, [], "已知大类不得回退效果描述 OCR")
        self.assertEqual(bot._skill_ocr_call_count, 2)
        self.assertEqual(sorted(ordered[:2]), [0, 1])

    def test_unrecognized_still_allows_effect_ocr_fallback(self):
        bot = _bot()
        name_calls = []

        def fake_deriv(img, cx, cy, half_w=70, top=-145, bottom=-95):
            bot._skill_ocr_call_count += 1
            return ""

        def fake_name(img, cx, cy, half_w=70, top=35, bottom=105):
            name_calls.append(1)
            bot._skill_ocr_call_count += 1
            return "急剧膨胀"

        bot._ocr_card_derivative = fake_deriv
        bot._ocr_card_name = fake_name
        icon_detail = _detail(
            (0, 999, 0.0, "未识别"),
            (1, 1, 0.93, "电极柱"),
            (2, 3, 0.91, "温压弹"),
        )
        ordered, detail = bot._preferred_skill_slots(
            img=object(),
            client_centers=[(100, 200), (200, 200), (300, 200)],
            return_detail=True,
            use_ocr=True,
            use_derivative_name=True,
            icon_detail=icon_detail,
        )
        self.assertEqual(name_calls, [1])
        self.assertEqual(detail[0][1] < 999 or "时空裂隙" in detail[0][3], True)

    def test_sticky_detail_skips_rematch_for_high_score_slots(self):
        bot = _bot()
        match_slots = []

        def fake_match(img, cx, cy, templates, threshold=0.65, scale=None,
                       half_w=65, half_h=80, min_tpl_side=0):
            match_slots.append(int(cx))
            return 0.95

        bot._match_templates_in_roi = fake_match
        sticky = _detail((0, 0, 0.96, "空投轰炸"))
        bot._preferred_skill_slots(
            img=object(),
            client_centers=[(100, 200), (200, 200), (300, 200)],
            use_ocr=False,
            sticky_detail=sticky,
        )
        # 卡位0 中心 100 不应再进匹配
        self.assertNotIn(100, match_slots)
        self.assertIn(200, match_slots)
        self.assertIn(300, match_slots)


if __name__ == "__main__":
    unittest.main()
