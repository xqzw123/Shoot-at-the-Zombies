"""多人组队邀请回归：两条邀请的真实截图（542x1010）。

背景：此前「多人间隙」的 35px 配对容差、20px 按钮聚类都是拟定的，
未按真实两条邀请校准。本测试用真实截图锁定实测间距并验证按行配对：
  接受按钮中心 247/354、拒绝 294/401 -> 行距 107px
  同行昵称与接受按钮 y 差 4.5px（242.5 vs 247、349.5 vs 354）
"""
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOT = os.path.join(ROOT, "screenshots", "invite_two_rows.png")

# 真实截图实测基准（542x1010）
EXPECT_ACCEPT = [(408, 247), (408, 354)]
ROW_GAP = 107
SAME_ROW_DELTA = 4.5


def _img():
    import cv2
    return cv2.imread(SHOT)


def _bot():
    import game_bot
    bot = game_bot.GameBot.__new__(game_bot.GameBot)
    bot.template_dir = os.path.join(ROOT, "templates")
    bot.template_cache = {}
    bot.game_window = None
    bot.match_log_enabled = False
    bot._ocr_engine = None
    bot._ocr_load_failed = False
    return bot


@unittest.skipUnless(os.path.exists(SHOT), "缺少两条邀请截图")
class TestInviteMultiRows(unittest.TestCase):

    def test_find_all_accept_buttons(self):
        """两条邀请必须找出两个接受按钮，而不是只取最高分一个。"""
        import game_bot
        bot = _bot()
        img = _img()
        if img is None:
            self.skipTest("截图读取失败")
        buttons = game_bot.GameBot._find_accept_buttons(bot, img)
        self.assertEqual(len(buttons), 2, "应识别到 2 个接受按钮")
        for exp in EXPECT_ACCEPT:
            self.assertTrue(
                any(abs(b[0] - exp[0]) <= 3 and abs(b[1] - exp[1]) <= 3 for b in buttons),
                "缺少按钮 %s，实际 %s" % (exp, buttons),
            )

    def test_measured_row_gap(self):
        """实测行距 107px：作为配对容差推导的依据，必须被测试固定。"""
        import game_bot
        bot = _bot()
        buttons = game_bot.GameBot._find_accept_buttons(bot, _img())
        ys = sorted(b[1] for b in buttons)
        self.assertEqual(len(ys), 2)
        self.assertEqual(ys[1] - ys[0], ROW_GAP, "行距与实测基准不符，容差推导需复核")

    def test_tolerance_derived_from_row_gap(self):
        """容差按行距 1/3 推导：100/3=33，不能跨行（<107/2=53）。"""
        import game_bot
        bot = _bot()
        buttons = game_bot.GameBot._find_accept_buttons(bot, _img())
        tol = game_bot.GameBot._invite_row_tolerance(bot, buttons)
        self.assertEqual(tol, ROW_GAP // 3)
        self.assertGreater(tol, SAME_ROW_DELTA, "必须远大于同行误差")
        self.assertLess(tol, ROW_GAP / 2, "必须小于半行距，避免跨行配错")

    def test_tolerance_falls_back_for_single_row(self):
        """单行邀请无行距可推导，回退 35px。"""
        import game_bot
        bot = _bot()
        self.assertEqual(game_bot.GameBot._invite_row_tolerance(bot, [(400, 247)]), 35)
        self.assertEqual(game_bot.GameBot._invite_row_tolerance(bot, []), 35)

    def test_tolerance_adapts_to_smaller_gap(self):
        """行距变化时容差自适应，不锁死 35。"""
        import game_bot
        bot = _bot()
        self.assertEqual(game_bot.GameBot._invite_row_tolerance(bot, [(400, 200), (400, 260)]), 20)
        self.assertEqual(game_bot.GameBot._invite_row_tolerance(bot, [(400, 200), (400, 320)]), 40)

    def test_ocr_reads_only_invite_rows(self):
        """OCR 限定邀请行带后只返回 2 条邀请人，不刷顶部标题/底部 TAB 噪声。"""
        import game_bot
        bot = _bot()
        if bot._get_ocr_engine() is None:
            self.skipTest("OCR 不可用")
        rows = game_bot.GameBot._ocr_inviter_rows(bot, _img())
        self.assertEqual(len(rows), 2, "应只读到 2 条邀请人，实际 %s" % [r[1] for r in rows])
        raws = [r[1] for r in rows]
        self.assertTrue(any("潘刹啦魔盒" in r for r in raws))
        self.assertTrue(any("熊阳夏" in r for r in raws))
        for noise in ("向僵尸开炮", "牛油果", "征途", "角色"):
            self.assertFalse(any(noise in r for r in raws), "不应读到无关文字 %s" % noise)

    def _match_row(self, friend_name):
        import game_bot
        bot = _bot()
        if bot._get_ocr_engine() is None:
            self.skipTest("OCR 不可用")
        img = _img()
        rows = game_bot.GameBot._ocr_inviter_rows(bot, img)
        buttons = game_bot.GameBot._find_accept_buttons(bot, img)
        tol = game_bot.GameBot._invite_row_tolerance(bot, buttons)
        target = game_bot.GameBot._normalize_friend_text(friend_name)
        for norm, raw, cy in rows:
            if not game_bot.GameBot._friend_name_matches(target, norm):
                continue
            cands = [b for b in buttons if abs(b[1] - cy) <= tol]
            if cands:
                return min(cands, key=lambda b: abs(b[1] - cy))
        return None

    def test_accept_second_row_friend(self):
        """好友排第 2 行时必须点第 2 行的接受按钮，不能误点第 1 行。"""
        hit = self._match_row("熊阳夏")
        self.assertIsNotNone(hit, "应匹配到第 2 行")
        self.assertLessEqual(abs(hit[1] - 354), 3, "应点第 2 行按钮(354)，实际 %s" % (hit,))

    def test_accept_first_row_friend(self):
        """好友排第 1 行时点第 1 行按钮。"""
        hit = self._match_row("潘刹啦魔盒")
        self.assertIsNotNone(hit)
        self.assertLessEqual(abs(hit[1] - 247), 3, "应点第 1 行按钮(247)，实际 %s" % (hit,))

    def test_stranger_has_no_accept_button(self):
        """好友不在列表时不应误配任何接受按钮（调用方会点拒绝）。"""
        self.assertIsNone(self._match_row("完全不存在的人"))


if __name__ == "__main__":
    unittest.main()
