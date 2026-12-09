"""两段匹配不再短路：不在优先列表的大类不得被优先技能模板抢占。

背景（2026-12-09 元素试炼 4选2 实测）：
  `_preferred_skill_slots` 的 Phase1 命中即短路（`if rank >= 999 and full_groups`），
  导致不在 `priority_skills` 里的大类只要被任一优先技能模板蹭到 ≥阈值 就永久误判。
  实测卡位1「冰锥震荡」：枪械 skill-qx-2.png 拿 0.7648 ≥0.65 → 认定枪械，
  而全量表里 skill-bzlt.png 的 0.9862 从未参与比较。
  修复：Phase2 无条件执行，两趟取最高分。

本测试锁住：
  1. Phase2 得分更高时必须覆盖 Phase1 结果（跨族纠正）
  2. Phase1 得分更高时保持 Phase1（优先技能仍享 rank 优势）
  3. Phase2 无命中时不得把 Phase1 结果清零
  4. 真实模板复算：冰筑龙体图标不再被判成枪械
"""
from __future__ import annotations

import ast
import os
import unittest

import cv2

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME_BOT_PATH = os.path.join(ROOT, "game_bot.py")
TPL_DIR = os.path.join(ROOT, "templates")

# 实测截图：元素试炼 4选2，含「冰锥震荡」（冰筑龙体族）
REPRO_IMG = os.path.join(ROOT, "tests", "fixtures", "bzlt_4pick2.png")
ANCHOR = (272, 342)
OFFSETS_4 = [(-195, 151), (-65, 151), (65, 151), (195, 151)]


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
    bot._ocr_engine = object()
    bot._ocr_load_failed = False
    bot.mode = 0
    bot.exclude_element_ammo = False
    bot._skill_ocr_call_count = 0
    name2tpl = {s["name"]: s["template"] for s in game_bot.SKILL_LIST}
    # 方案2 实配：冰筑龙体不在优先列表
    bot.priority_skills = [
        name2tpl[n] for n in ("空投轰炸", "温压弹", "枪械", "装甲车")
    ]
    bot.priority_derivatives = {
        "空投轰炸": ["精准打击", "轰炸扩张", "连续轰炸"],
        "温压弹": ["热能焚身", "温压弹连发", "超爆弹"],
        "枪械": ["连发", "齐射", "子弹弹射"],
        "装甲车": ["急速冲锋", "连续出击", "焦土策略"],
    }
    for k, v in kwargs.items():
        setattr(bot, k, v)
    return bot


class TestPhase2NotShortCircuited(unittest.TestCase):
    """用假打分精确控制两趟结果，验证仲裁逻辑。"""

    def _run(self, prio_scores, full_scores):
        """prio_scores/full_scores: {大类名: 分数}；返回 (ordered, detail)。"""
        import game_bot

        bot = _bot()
        name2tpl = {s["name"]: s["template"] for s in game_bot.SKILL_LIST}
        prio_names = [bot._skill_name_of(t) for t in bot.priority_skills]
        full_names = [s["name"] for s in game_bot.SKILL_LIST]

        def fake_match(img, cx, cy, templates, scale=None, half_w=65,
                       half_h=80, min_tpl_side=0):
            # 用模板组反查大类名，再查表给分
            for name, tpls in name2tpl.items():
                if list(templates) == list(tpls):
                    table = prio_scores if name in prio_names else full_scores
                    return table.get(name, 0.0)
            return 0.0

        bot._match_templates_in_roi = fake_match
        return bot._preferred_skill_slots(
            img=object(),
            client_centers=[(100, 200)],
            return_detail=True,
            use_ocr=False,
        )

    def test_phase2_higher_score_overrides_phase1(self):
        """冰筑龙体 0.98 必须盖过枪械 0.76 —— 这正是线上误判的形状。"""
        ordered, detail = self._run(
            prio_scores={"枪械": 0.76},
            full_scores={"冰筑龙体": 0.98},
        )
        slot, rank, score, display = detail[0]
        self.assertEqual(display, "冰筑龙体",
                         "Phase2 高分必须纠正 Phase1 的蹭分误判")
        self.assertAlmostEqual(score, 0.98)
        # 冰筑龙体不在优先列表 → rank 应落在 SKILL_LIST 段（>= n_prio）
        self.assertGreaterEqual(rank, 4)

    def test_phase1_higher_score_keeps_priority_rank(self):
        """优先技能得分更高时保留 Phase1，rank 仍享优先下标。"""
        ordered, detail = self._run(
            prio_scores={"空投轰炸": 0.95},
            full_scores={"冰筑龙体": 0.90},
        )
        slot, rank, score, display = detail[0]
        self.assertEqual(display, "空投轰炸")
        self.assertEqual(rank, 0, "优先技能仍应拿到 rank=0")

    def test_phase2_all_miss_does_not_clear_phase1(self):
        """Phase2 全 0 时不得把 Phase1 的有效结果抹掉。"""
        ordered, detail = self._run(
            prio_scores={"温压弹": 0.93},
            full_scores={},
        )
        slot, rank, score, display = detail[0]
        self.assertEqual(display, "温压弹")
        self.assertAlmostEqual(score, 0.93)

    def test_phase1_miss_phase2_hit(self):
        """原兜底路径仍要工作：Phase1 全未识别时由 Phase2 决定。"""
        ordered, detail = self._run(
            prio_scores={},
            full_scores={"冰筑龙体": 0.99},
        )
        slot, rank, score, display = detail[0]
        self.assertEqual(display, "冰筑龙体")

    def test_both_miss_stays_unrecognized(self):
        ordered, detail = self._run(prio_scores={}, full_scores={})
        slot, rank, score, display = detail[0]
        self.assertEqual(rank, 999)
        self.assertEqual(display, "未识别")


class TestSourceGuard(unittest.TestCase):
    """防止有人把短路条件改回来。"""

    def test_no_rank999_short_circuit(self):
        src = _method_source("_preferred_skill_slots")
        self.assertNotIn(
            "if rank >= 999 and full_groups", src,
            "Phase2 短路会让不在优先列表的大类被永久误判，禁止恢复",
        )

    def test_phase2_result_compared_with_phase1(self):
        src = _method_source("_preferred_skill_slots")
        self.assertIn("p2_score > score", src,
                      "Phase2 结果必须与 Phase1 比分取高，而不是直接覆盖")


@unittest.skipUnless(os.path.isfile(REPRO_IMG), "缺少复现截图 fixture")
class TestRealTemplatesOnReproFrame(unittest.TestCase):
    """用真实模板跑实测帧，确认冰筑龙体不再被判成枪械。"""

    def test_bzlt_card_not_judged_as_gun(self):
        bot = _bot()
        img = cv2.imread(REPRO_IMG)
        self.assertIsNotNone(img)
        centers = [(ANCHOR[0] + dx, ANCHOR[1] + dy) for dx, dy in OFFSETS_4]
        ordered, detail = bot._preferred_skill_slots(
            img, centers, return_detail=True, use_ocr=False,
        )
        by_slot = {d[0]: d for d in detail}
        # 卡位1 实测是「冰锥震荡」（冰筑龙体族）
        self.assertEqual(
            by_slot[1][3], "冰筑龙体",
            "卡位1 应判为冰筑龙体，实测曾被枪械模板蹭分误判",
        )
        self.assertGreater(by_slot[1][2], 0.9)


if __name__ == "__main__":
    unittest.main()
