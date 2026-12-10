"""未识别卡位诊断（方案B）回归。

背景（2026-12-09 元素试炼 4选2）：
  日志出现 `[选技能] 卡1 识别=未识别/高能射线伤害+100%(0.00) rank=999`，
  同帧卡0/卡2 是 0.98/0.99（图标渲染正常、锚点正确），只有卡位1 全模板 0.00。
  `_match_templates_in_roi` 在 best < 0.65 时一律返回 0.0，真实分数分布被阈值
  抹平 → 无法区分「图标没翻开（全模板 0.2~0.4）」与「差一点点到阈值（0.64）」。

诊断契约：
  1. 只在最终决策帧（do_capture=True）触发，翻牌等待帧不跑（不拖慢时序）
  2. 必须绕过 0.65 阈值与 0.92 早停，返回各家族原始最高分
  3. 必须保存该卡位 ROI 截图
  4. 不得改变排序结果 / detail（纯观测）
  5. 默认 SKILL_UNRECOGNIZED_DIAG=False；显式 True 或 match_log 可开
"""
from __future__ import annotations

import os
import shutil
import tempfile
import unittest

import cv2

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TPL_DIR = os.path.join(ROOT, "templates")
REPRO_IMG = os.path.join(ROOT, "tests", "fixtures", "bzlt_4pick2.png")

# 实测帧卡位1「冰锥震荡」中心（锚点 272,342 + 偏移 -65,151）
CARD1_CENTER = (207, 493)


def _bot(shot_dir, **kwargs):
    import game_bot

    bot = game_bot.GameBot.__new__(game_bot.GameBot)
    bot.template_dir = TPL_DIR
    bot.template_cache = {}
    bot.match_log_enabled = False
    bot.skill_capture_enabled = False
    bot.screenshot_dir = shot_dir
    bot._ocr_engine = object()
    bot._ocr_load_failed = False
    bot.mode = 5
    bot.exclude_element_ammo = False
    bot._skill_ocr_call_count = 0
    bot.priority_skills = []
    bot.priority_derivatives = {}
    for k, v in kwargs.items():
        setattr(bot, k, v)
    return bot


class TestUnrecognizedDiagTrigger(unittest.TestCase):
    """触发条件：只在最终决策帧、且确实未识别时。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="skilldiag-")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _run(self, do_capture, diag_flag=True):
        bot = _bot(self.tmp, SKILL_UNRECOGNIZED_DIAG=diag_flag)
        calls = []
        real = bot._diag_unrecognized_slot

        def spy(*args, **kwargs):
            calls.append(args[1] if len(args) > 1 else kwargs.get("slot"))
            return real(*args, **kwargs)

        bot._diag_unrecognized_slot = spy
        # 主匹配恒 0 → 必然 rank=999
        bot._match_templates_in_roi = lambda *a, **k: 0.0
        bot._preferred_skill_slots(
            img=object(), client_centers=[(100, 200)],
            return_detail=True, use_ocr=False, do_capture=do_capture,
        )
        return calls

    def test_triggered_on_final_decision_frame(self):
        self.assertEqual(self._run(do_capture=True), [0])

    def test_not_triggered_on_flip_wait_frame(self):
        """翻牌等待帧不得跑诊断，否则每帧多花上百 ms 拖慢时序。"""
        self.assertEqual(self._run(do_capture=False), [])

    def test_disabled_by_flag(self):
        self.assertEqual(self._run(do_capture=True, diag_flag=False), [])

    def test_default_class_flag_is_false(self):
        import game_bot

        self.assertIs(game_bot.GameBot.SKILL_UNRECOGNIZED_DIAG, False)

    def test_match_log_enables_diag_when_flag_off(self):
        bot = _bot(self.tmp, SKILL_UNRECOGNIZED_DIAG=False, match_log_enabled=True)
        calls = []
        bot._diag_unrecognized_slot = lambda *a, **k: calls.append(a[1] if len(a) > 1 else 0)
        bot._match_templates_in_roi = lambda *a, **k: 0.0
        bot._preferred_skill_slots(
            img=object(), client_centers=[(100, 200)],
            return_detail=True, use_ocr=False, do_capture=True,
        )
        self.assertEqual(calls, [0])

    def test_not_triggered_when_recognized(self):
        bot = _bot(self.tmp)
        calls = []
        bot._diag_unrecognized_slot = lambda *a, **k: calls.append(1)
        bot._match_templates_in_roi = lambda *a, **k: 0.95
        ordered, detail = bot._preferred_skill_slots(
            img=object(), client_centers=[(100, 200)],
            return_detail=True, use_ocr=False, do_capture=True,
        )
        self.assertEqual(calls, [], "已识别的卡位不该触发诊断")
        self.assertLess(detail[0][1], 999)

    def test_diag_does_not_change_decision(self):
        """诊断是纯观测：detail / 排序必须与关闭诊断时完全一致。"""
        def run(flag):
            bot = _bot(self.tmp, SKILL_UNRECOGNIZED_DIAG=flag)
            bot._match_templates_in_roi = lambda *a, **k: 0.0
            return bot._preferred_skill_slots(
                img=object(), client_centers=[(100, 200), (300, 200)],
                return_detail=True, use_ocr=False, do_capture=True,
            )

        self.assertEqual(run(True), run(False))


@unittest.skipUnless(os.path.isfile(REPRO_IMG), "缺少复现截图 fixture")
class TestUnrecognizedDiagRawScores(unittest.TestCase):
    """原始分必须绕过阈值：实测帧卡位1 上冰筑龙体 0.98 必须能被诊断看到。"""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="skilldiag-")
        self.img = cv2.imread(REPRO_IMG)
        self.assertIsNotNone(self.img)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_raw_scores_bypass_threshold(self):
        """主匹配被阈值压成 0.00，但诊断必须看到真实高分。"""
        bot = _bot(self.tmp)
        bot._match_templates_in_roi = lambda *a, **k: 0.0
        rows = bot._diag_unrecognized_slot(
            self.img, 1, CARD1_CENTER[0], CARD1_CENTER[1])
        self.assertIsNotNone(rows)
        self.assertEqual(len(rows), 20, "应覆盖全部 SKILL_LIST 家族")
        best, name, tpl = rows[0]
        self.assertEqual(name, "冰筑龙体",
                         "诊断必须看到被 0.65 阈值掩盖的真实最高分")
        self.assertGreater(best, 0.9)
        self.assertTrue(tpl.endswith(".png"))

    def test_rows_sorted_desc(self):
        bot = _bot(self.tmp)
        rows = bot._diag_unrecognized_slot(
            self.img, 1, CARD1_CENTER[0], CARD1_CENTER[1])
        scores = [r[0] for r in rows]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_saves_roi_png(self):
        bot = _bot(self.tmp)
        bot._diag_unrecognized_slot(
            self.img, 1, CARD1_CENTER[0], CARD1_CENTER[1])
        files = [f for f in os.listdir(self.tmp) if f.startswith("skill-unrecognized-slot1-")]
        self.assertEqual(len(files), 1)
        saved = cv2.imread(os.path.join(self.tmp, files[0]))
        self.assertIsNotNone(saved)
        # ROI = 中心 ±95/±115
        self.assertEqual(saved.shape[:2], (230, 190))

    def test_blank_roi_scores_near_zero(self):
        """纯色 ROI（模拟图标完全没翻开）原始分应接近 0 —— 证明诊断不做阈值截断。"""
        blank = self.img.copy()
        blank[:] = (12, 12, 12)
        bot = _bot(self.tmp)
        rows = bot._diag_unrecognized_slot(blank, 1, CARD1_CENTER[0], CARD1_CENTER[1])
        self.assertIsNotNone(rows)
        self.assertLess(rows[0][0], 0.65,
                        "诊断若套了阈值，纯色 ROI 会返回 0.0 而非真实分布")

    def test_bad_img_does_not_raise(self):
        bot = _bot(self.tmp)
        self.assertIsNone(bot._diag_unrecognized_slot(object(), 0, 10, 10))


if __name__ == "__main__":
    unittest.main()
