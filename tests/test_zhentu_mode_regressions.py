"""寰球征途 (mode=6) 回归：唯一锚点、自适应滚动、组队大厅快速加入、只准备不出票。

本环境常无 pywin32，沿用项目既有做法：源码断言 + AST 抽方法绑定 stub，
避免 import game_bot。
"""
from __future__ import annotations

import ast
import os
import textwrap
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(ROOT, "tests", "fixtures")
GAME_BOT_PATH = os.path.join(ROOT, "game_bot.py")


def _game_bot_source():
    with open(GAME_BOT_PATH, encoding="utf-8") as fh:
        return fh.read()


def _method_source(class_name: str, method_name: str) -> str:
    """从 game_bot.py AST 抽出方法源码（含缩进）。"""
    source = _game_bot_source()
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and item.name == method_name:
                    return ast.get_source_segment(source, item)
    raise AssertionError("找不到 %s.%s" % (class_name, method_name))


_DEFAULT_ZHENTU_TITLES = (
    "zhentu-title-beast.png",
    "zhentu-title-lab.png",
    "zhentu-title-deep-a.png",
    "zhentu-title-deep-b.png",
    "zhentu-title-mist.png",
)


def _bind_method(method_name: str):
    src = _method_source("GameBot", method_name)
    wrapped = "class _Stub:\n" + textwrap.indent(src, "    ")
    ns = {"time": time, "os": os}
    # 方法依赖的模块级常量/函数要一并注入，否则单独 exec 时 NameError。
    try:
        import game_bot as _gb
        ns["ZHENTU_G_MAP"] = _gb.ZHENTU_G_MAP
        ns["ZHENTU_G_NO_MINIONS"] = _gb.ZHENTU_G_NO_MINIONS
        ns["zhentu_g_for_title"] = _gb.zhentu_g_for_title
    except Exception:
        pass
    exec(compile(wrapped, GAME_BOT_PATH, "exec"), ns)
    stub = ns["_Stub"]()
    stub.running = True  # 真实实例默认运行状态
    # 验房白名单：真实 __init__ 会按勾选 Gx 填充；stub 默认等同旧「全开」
    stub.zhentu_title_templates = list(_DEFAULT_ZHENTU_TITLES)
    stub.zhentu_allowed_gs = ["G1", "G2", "G3", "G4"]
    return stub


class TestZhentuEntry(unittest.TestCase):
    def test_anchor_templates_exist(self):
        for name in ("huanqiu-zhentu-challenge.png", "huanqiu-zhentu-title.png",
                     "zhentu-back.png", "zhentu-team-hall.png",
                     "leave-team-confirm.png", "leave-cancel.png"):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "templates", name)), "缺少模板 %s" % name)

    def test_challenge_click_uses_unique_pair_anchor(self):
        bot = _bind_method("find_click_zhentu_challenge")
        bot.game_window = (100, 50, 542, 1010)
        with mock.patch.object(bot, "find_zhentu_challenge_anchor", create=True,
                               return_value=(357, 554)), \
             mock.patch.object(bot, "find_zhentu_title", create=True) as title, \
             mock.patch.object(bot, "click", create=True) as click:
            self.assertTrue(bot.find_click_zhentu_challenge())
            # 锚点模板中心(357,554) + 组内挑战偏移(+71,0) = (428,554)
            click.assert_called_once_with(428, 554, human_like=False)
            title.assert_not_called()

    def test_challenge_click_falls_back_to_title_anchor(self):
        bot = _bind_method("find_click_zhentu_challenge")
        bot.game_window = (100, 50, 542, 1010)
        with mock.patch.object(bot, "find_zhentu_challenge_anchor", create=True, return_value=None), \
             mock.patch.object(bot, "find_zhentu_title", create=True, return_value=(207, 731)), \
             mock.patch.object(bot, "click", create=True) as click:
            self.assertTrue(bot.find_click_zhentu_challenge())
            click.assert_called_once_with(508, 885, human_like=False)

    def test_challenge_click_waits_for_button_fully_visible(self):
        bot = _bind_method("find_click_zhentu_challenge")
        bot.game_window = (100, 50, 542, 1010)
        for anchor_y in (1000, 60):
            with self.subTest(anchor_y=anchor_y), \
                 mock.patch.object(bot, "find_zhentu_challenge_anchor", create=True,
                                   return_value=(357, anchor_y)), \
                 mock.patch.object(bot, "find_zhentu_title", create=True, return_value=None), \
                 mock.patch.object(bot, "click", create=True) as click:
                self.assertFalse(bot.find_click_zhentu_challenge())
                click.assert_not_called()

    def test_scroll_distance_is_adaptive_not_fixed(self):
        bot = _bind_method("scroll_zhentu_toward_challenge")
        bot.game_window = (100, 50, 542, 1010)
        # 按钮客户区 y=950 → 上滑 950-720=230px，而不是固定 200
        with mock.patch.object(bot, "find_zhentu_challenge_anchor", create=True,
                               return_value=(357, 1000)), \
             mock.patch.object(bot, "swipe_up", create=True) as up, \
             mock.patch.object(bot, "swipe_down", create=True) as down:
            bot.scroll_zhentu_toward_challenge()
            up.assert_called_once_with(230)
            down.assert_not_called()
        # 按钮滑出屏幕顶部 → 反向拉回
        with mock.patch.object(bot, "find_zhentu_challenge_anchor", create=True,
                               return_value=(357, 60)), \
             mock.patch.object(bot, "swipe_up", create=True) as up, \
             mock.patch.object(bot, "swipe_down", create=True) as down:
            bot.scroll_zhentu_toward_challenge()
            down.assert_called_once_with(400)
            up.assert_not_called()

    def test_join_team_sequence_challenge_hall_fast_join(self):
        bot = _bind_method("zhentu_join_team")
        bot.expedition_in_team_max_time = 0
        bot.wait_time = 60
        calls = []
        with mock.patch.object(bot, "find_click_zhentu_challenge", create=True,
                               side_effect=lambda: calls.append("challenge") or True), \
             mock.patch.object(bot, "_wait_zhentu_team_hall", create=True,
                               side_effect=lambda: calls.append("hall") or True), \
             mock.patch.object(bot, "_wait_click_template", create=True,
                               side_effect=lambda name: calls.append("wait:" + name) or True):
            self.assertTrue(bot.zhentu_join_team())
        self.assertEqual(calls, [
            "challenge", "hall", "wait:expedition-fast-join.png",
        ])
        self.assertGreater(bot.expedition_in_team_max_time, time.time())

    def test_team_hall_threshold_relaxed_with_fixed_coordinate_fallback(self):
        src = _method_source("GameBot", "find_click_zhentu_team_hall")
        self.assertIn('"zhentu-team-hall.png", threshold=0.85', src)  # 专用模板首选
        self.assertIn('threshold=0.7', src)
        self.assertIn('self.game_window[0] + 488', src)
        self.assertIn('self.game_window[1] + 918', src)
        # 固定坐标兜底前必须确认在房间页，避免在大厅/战斗页误点
        self.assertIn("start-game-button.png", src)
        self.assertIn("expedition-ready.png", src)

    def test_join_team_stops_when_challenge_never_visible(self):
        bot = _bind_method("zhentu_join_team")
        with mock.patch.object(bot, "find_click_zhentu_challenge", create=True, return_value=False), \
             mock.patch.object(bot, "scroll_zhentu_toward_challenge", create=True), \
             mock.patch.object(bot, "_wait_click_template", create=True) as wait:
            self.assertFalse(bot.zhentu_join_team())
            wait.assert_not_called()


class TestZhentuNoTicket(unittest.TestCase):
    def test_ready_button_is_clicked(self):
        bot = _bind_method("zhentu_handle_team_state")
        bot.expedition_in_team_max_time = time.time() + 60
        bot.wait_time = 60
        with mock.patch.object(bot, "find_template", create=True,
                               side_effect=lambda name, threshold=0.8: (11, 22)
                               if name == "expedition-ready.png" else None), \
             mock.patch.object(bot, "click", create=True) as click, \
             mock.patch.object(bot, "click_expedition_fast_join", create=True) as rejoin:
            bot.zhentu_handle_team_state()
            click.assert_called_once_with(11, 22)
            rejoin.assert_not_called()

    def test_start_game_visible_triggers_rejoin_not_start(self):
        bot = _bind_method("zhentu_handle_team_state")
        bot.expedition_in_team_max_time = time.time() + 60
        with mock.patch.object(bot, "find_template", create=True,
                               side_effect=lambda name, threshold=0.8: (33, 44)
                               if name == "start-game-button.png" else None), \
             mock.patch.object(bot, "zhentu_rejoin_hall", create=True) as rejoin, \
             mock.patch.object(bot, "click", create=True) as click:
            bot.zhentu_handle_team_state()
            rejoin.assert_called_once_with()
            click.assert_not_called()

    def test_start_game_threshold_lowered_below_measured_score(self):
        """房主状态「开始游戏」实测分数 0.899~0.900，判定阈值必须留余量。

        否则队友退光变房主时判不中，误走「其它页面」去大厅刷
        「未找到征途卡片」，而不是重加队伍。
        """
        handle = _method_source("GameBot", "zhentu_handle_team_state")
        self.assertIn('self.find_template("start-game-button.png", threshold=0.85)', handle)
        self.assertNotIn('self.find_template("start-game-button.png", threshold=0.9)', handle)
        main_loop = _method_source("GameBot", "main_loop")
        block = main_loop.split("if self.mode == 6:", 1)[1].split("if self.mode in [2, 3]:", 1)[0]
        self.assertIn('self.find_template("start-game-button.png", 0.85)', block)
        self.assertNotIn('self.find_template("start-game-button.png", 0.9)', block)

    def test_owner_detected_before_lobby_search(self):
        """房主检测必须排在"去大厅找征途卡片"之前，否则变房主后仍会滚大厅。"""
        main_loop = _method_source("GameBot", "main_loop")
        block = main_loop.split("if self.mode == 6:", 1)[1].split("if self.mode in [2, 3]:", 1)[0]
        owner = block.index('self.find_template("start-game-button.png", 0.85)')
        room = block.index('self.find_template("zhentu-team-hall.png", 0.85)')
        lobby = block.index("self.find_zhentu_challenge_anchor()")
        self.assertLess(owner, room)
        self.assertLess(owner, lobby)
        self.assertIn("self.zhentu_rejoin_hall()", block)

    def test_owner_check_never_uses_return_arrow_as_room_anchor(self):
        """返回箭头在大厅也匹配 0.93，不能用来判定"在房间"，否则堵死入口。"""
        main_loop = _method_source("GameBot", "main_loop")
        block = main_loop.split("if self.mode == 6:", 1)[1].split("if self.mode in [2, 3]:", 1)[0]
        self.assertNotIn('find_template("return-1.png"', block)

    def test_rejoin_goes_through_zhentu_hall_method(self):
        """重加必须走征途专用组队大厅方法，不能复用远征那条默认阈值0.8会静默失败的路径。"""
        src = _method_source("GameBot", "zhentu_rejoin_hall")
        self.assertIn("self.find_click_zhentu_team_hall()", src)
        self.assertIn('self._wait_click_template("expedition-fast-join.png")', src)
        self.assertNotIn("self.click_expedition_fast_join()", src)
        self.assertNotIn("find_click_start_game_button", src)

    def test_main_loop_never_starts_game_for_zhentu(self):
        main_loop = _method_source("GameBot", "main_loop")
        block = main_loop.split("if self.mode == 6:", 1)[1].split("if self.mode in [2, 3]:", 1)[0]
        for token in ("expedition_in_team(True)", "find_click_start_game_button()",
                      "handle_expedition_team_state()"):
            self.assertNotIn(token, block)
        self.assertIn("zhentu_handle_team_state()", block)

    def test_start_game_button_still_used_by_other_modes(self):
        # 防止为了征途把其它模式的出票逻辑一起删掉
        self.assertIn("self.find_click_start_game_button()", _method_source("GameBot", "expedition_in_team"))


class TestZhentuGuiAndConfig(unittest.TestCase):
    def test_leave_confirm_cancel_keeps_team(self):
        """识别到「离开队伍」确认框时点取消，避免脚本自动退队卡死。"""
        bot = _bind_method("find_click_leave_team_cancel")
        with mock.patch.object(bot, "find_template", create=True, return_value=(10, 20)), \
             mock.patch.object(bot, "click_template", create=True,
                               return_value=True) as cancel:
            self.assertTrue(bot.find_click_leave_team_cancel())
            cancel.assert_called_once_with("leave-cancel.png")

    def test_leave_confirm_only_cancel_when_template_hit(self):
        bot = _bind_method("find_click_leave_team_cancel")
        with mock.patch.object(bot, "find_template", create=True, return_value=None), \
             mock.patch.object(bot, "click_template", create=True) as cancel:
            self.assertFalse(bot.find_click_leave_team_cancel())
            cancel.assert_not_called()

    def test_main_loop_handles_leave_confirm_before_other_checks(self):
        main_loop = _method_source("GameBot", "main_loop")
        block = main_loop.split("if self.mode == 6:", 1)[1].split("if self.mode in [2, 3]:", 1)[0]
        self.assertIn('if self.find_click_leave_team_cancel():', block)
        # 关键：征途分支内绝不能主动点返回箭头（会弹确认框导致自动退队卡死）。
        # 除了 find_click_zhentu_back，还要防住从远征复制来的
        # find_in_huanqiu_team → find_click_dont_battle_return 这条链路。
        for token in ("self.find_click_zhentu_back()",
                      "self.find_click_dont_battle_return()",
                      "self.find_in_huanqiu_team()"):
            self.assertNotIn(token, block)

    def test_main_loop_zhentu_battle_before_room_and_nav(self):
        """战斗准备页/强化弹窗必须先于房间判定与历练大厅导航，否则弹窗上乱导航。"""
        main_loop = _method_source("GameBot", "main_loop")
        block = main_loop.split("if self.mode == 6:", 1)[1].split("if self.mode in [2, 3]:", 1)[0]
        leave = block.index("find_click_leave_team_cancel")
        battle = block.index("expedition_battle_info")
        step = block.index("run_expedition_battle_step")
        nav = block.index("zhentu_navigate_to_lobby()")
        self.assertLess(leave, battle)
        self.assertLess(battle, step)
        self.assertLess(step, nav)
        self.assertIn('tag="征途"', block)
        # 命中战斗页后必须 continue，不能落到导航
        self.assertIn("continue", block[step:nav])

    def test_expedition_team_label_not_used_to_detect_zhentu_room(self):
        """旧远征队伍标签模板在征途房间只有 0.61~0.83，不能用来判定房间。

        否则判定失败会误走「其它页面」分支点返回。征途房间必须用
        准备/开始游戏/组队大厅按钮判定。
        """
        main_loop = _method_source("GameBot", "main_loop")
        block = main_loop.split("if self.mode == 6:", 1)[1].split("if self.mode in [2, 3]:", 1)[0]
        self.assertNotIn("self.find_expedition_team()", block)
        self.assertIn('self.find_template("zhentu-team-hall.png", 0.85)', block)

    def test_esc_aborts_zhentu_roll_loop_and_waits(self):
        join = _method_source("GameBot", "zhentu_join_team")
        wait_tpl = _method_source("GameBot", "_wait_click_template")
        wait_hall = _method_source("GameBot", "_wait_zhentu_team_hall")
        for src in (join, wait_tpl, wait_hall):
            self.assertIn("self.running", src)
        render = _method_source("GameBot", "_wait_render")
        self.assertIn("self.running", render)

    def test_esc_handler_is_idempotent(self):
        src = _method_source("GameBot", "_handle_esc")
        self.assertIn("if not self.running:", src)

    def test_mode_registered_everywhere(self):
        src = _game_bot_source()
        for token in ('"寰球征途": 6', '6: "寰球征途"'):
            self.assertIn(token, src)
        self.assertIn('values=["环球", "主线", "深渊挑战", "元素试炼", "普通远征", "寰球征途"]', src)
        self.assertIn('"普通远征", "寰球征途"]:', src)  # load_config 白名单

    def test_mode6_forces_no_ticket_no_quick_exit(self):
        start_bot = _method_source("GameBotGUI", "start_bot")
        self.assertIn('"寰球征途": 6', start_bot)
        block = start_bot.split("if mode == 6:", 1)[1].split("friend_invite_enabled", 1)[0]
        self.assertIn("rich_mode = 0", block)
        self.assertIn("quick_exit = False", block)

    def test_mode6_hides_ticket_and_quick_exit_controls(self):
        # 消费模式仍只有环球/远征；征途改显示 G1–G4 勾选行
        src = _method_source("GameBotGUI", "on_mode_changed")
        self.assertIn('if mode in ["环球", "普通远征"]:', src)
        self.assertIn('mode == "寰球征途"', src)
        self.assertIn("zhentu_g_frame", src)

    def test_g_checkbox_config_and_start_wiring(self):
        src = _game_bot_source()
        self.assertIn("ZHENTU_G_MAP", src)
        self.assertIn("zhentu-title-lab.png", src)  # G2 冰封实验室
        self.assertIn("zhentu_g_vars", _method_source("GameBotGUI", "create_widgets"))
        self.assertIn("zhentu_allowed_gs", _method_source("GameBotGUI", "save_config"))
        self.assertIn("zhentu_allowed_gs", _method_source("GameBotGUI", "load_config"))
        start = _method_source("GameBotGUI", "start_bot")
        self.assertIn("zhentu_allowed_gs=", start)
        self.assertIn("请至少勾选一个征途副本", start)


class TestZhentuTemplatesOnScreenshots(unittest.TestCase):
    @staticmethod
    def _cv2():
        try:
            import cv2
            return cv2
        except ImportError:
            return None

    def test_pair_anchor_only_matches_lobby(self):
        cv2 = self._cv2()
        if cv2 is None:
            self.skipTest("opencv 不可用")
        template = cv2.imread(os.path.join(ROOT, "templates", "huanqiu-zhentu-challenge.png"))
        self.assertIsNotNone(template)
        score = lambda img: float(cv2.minMaxLoc(cv2.matchTemplate(img, template, cv2.TM_CCOEFF_NORMED))[1])
        lobby = cv2.imread(os.path.join(ROOT, "screenshots", "zhentu_after_back.png"))
        room = cv2.imread(os.path.join(ROOT, "screenshots", "zhentu_step1_after_challenge.png"))
        if lobby is not None:
            self.assertGreaterEqual(score(lobby), 0.85)
        if room is not None:
            self.assertLess(score(room), 0.85)

    def test_team_hall_template_matches_all_zhentu_dungeons(self):
        """组队大厅专用模板必须跨多种征途副本通用（未来新增副本也靠按钮样式通用）。"""
        cv2 = self._cv2()
        if cv2 is None:
            self.skipTest("opencv 不可用")
        template = cv2.imread(os.path.join(ROOT, "templates", "zhentu-team-hall.png"))
        self.assertIsNotNone(template)
        score = lambda img: float(cv2.minMaxLoc(cv2.matchTemplate(img, template, cv2.TM_CCOEFF_NORMED))[1])
        for name in ("g_921097df.jpg", "g_fdae4140.jpg", "g_c2a99bff.jpg", "g_df91b6a1.jpg",
                     "zhentu_nav_two_swipes.png", "zhentu_new_flow_joined.png"):
            img = cv2.imread(os.path.join(ROOT, "screenshots", name))
            if img is not None:
                self.assertGreaterEqual(score(img), 0.85, "%s 组队大厅按钮未命中" % name)


class TestZhentuReadyWait(unittest.TestCase):
    def test_cancel_ready_template_has_strong_cross_state_separation(self):
        """「取消准备」模板必须只认已准备状态，才能作为等待期间的房间标志。"""
        cv2 = self._cv2() if hasattr(self, "_cv2") else None
        if cv2 is None:
            try:
                import cv2
            except ImportError:
                self.skipTest("opencv 不可用")
        template = cv2.imread(os.path.join(ROOT, "templates", "zhentu-cancel-ready.png"))
        self.assertIsNotNone(template)
        score = lambda img: float(cv2.minMaxLoc(cv2.matchTemplate(img, template, cv2.TM_CCOEFF_NORMED))[1])
        for name in ("zhentu_after_ready_20261129.png", "zhentu_new_flow_ready_clicked.png"):
            img = cv2.imread(os.path.join(ROOT, "screenshots", name))
            if img is not None:
                self.assertGreaterEqual(score(img), 0.9, "%s 应识别为已准备" % name)
        for name in ("zhentu_step1_after_challenge.png", "zhentu_nav_two_swipes.png",
                     "zhentu_after_back.png"):
            img = cv2.imread(os.path.join(ROOT, "screenshots", name))
            if img is not None:
                self.assertLess(score(img), 0.75, "%s 不应误判为已准备" % name)

    def test_click_ready_enters_wait_state(self):
        bot = _bind_method("zhentu_handle_team_state")
        bot.expedition_in_team_max_time = time.time() + 60
        bot.wait_time = 60
        bot.zhentu_ready_waiting = False
        bot.zhentu_ready_wait_logged = False
        with mock.patch.object(bot, "find_template", create=True,
                               side_effect=lambda name, threshold=0.8: (11, 22)
                               if name == "expedition-ready.png" else None), \
             mock.patch.object(bot, "click", create=True):
            bot.zhentu_handle_team_state()
        self.assertTrue(bot.zhentu_ready_waiting)
        self.assertFalse(bot.zhentu_ready_wait_logged)

    def test_cancel_ready_keeps_wait_state_without_reclick(self):
        bot = _bind_method("zhentu_handle_team_state")
        bot.expedition_in_team_max_time = time.time() + 60
        bot.wait_time = 60
        bot.zhentu_ready_waiting = True
        with mock.patch.object(bot, "find_template", create=True,
                               side_effect=lambda name, threshold=0.8: (11, 22)
                               if name == "zhentu-cancel-ready.png" else None), \
             mock.patch.object(bot, "click", create=True) as click:
            bot.zhentu_handle_team_state()
        self.assertTrue(bot.zhentu_ready_waiting)
        click.assert_not_called()  # 已准备时绝不重复点

    def test_main_loop_wait_never_swipes_or_navigates(self):
        main_loop = _method_source("GameBot", "main_loop")
        block = main_loop.split("if self.mode == 6:", 1)[1].split("if self.mode in [2, 3]:", 1)[0]
        wait = block.split("if self.zhentu_ready_waiting:", 1)[1].split("# 注意：征途分支绝不调用", 1)[0]
        self.assertNotIn("scroll_zhentu_toward_challenge", wait)
        self.assertNotIn("swipe_up", wait)
        self.assertNotIn("zhentu_join_team", wait)
        self.assertIn("self._wait_render(1.0)", wait)
        self.assertIn("等待其他玩家", wait)

    def test_wait_does_not_use_return_arrow_as_in_room_anchor(self):
        main_loop = _method_source("GameBot", "main_loop")
        block = main_loop.split("if self.mode == 6:", 1)[1].split("if self.mode in [2, 3]:", 1)[0]
        wait = block.split("if self.zhentu_ready_waiting:", 1)[1].split("# 注意：征途分支绝不调用", 1)[0]
        self.assertNotIn('find_template("return-1.png"', wait)

    def test_rejoin_resets_wait_state(self):
        for name in ("zhentu_rejoin_hall", "zhentu_join_team"):
            src = _method_source("GameBot", name)
            self.assertIn("self.zhentu_ready_waiting = False", src)

    def test_room_branch_recognises_ready_waiting_state(self):
        """等待结束回到正常判定后，已准备态必须仍被判成房间。"""
        main_loop = _method_source("GameBot", "main_loop")
        block = main_loop.split("if self.mode == 6:", 1)[1].split("if self.mode in [2, 3]:", 1)[0]
        room = block.split("# 征途房间页（准备/组队大厅）", 1)[1].split("self.zhentu_verify_room_title()", 1)[0]
        self.assertIn('find_template("zhentu-cancel-ready.png", 0.9)', room)

    def test_room_miss_captures_evidence(self):
        """房间判据落空必须取证（分数+现场帧），不允许凭猜测改判据。"""
        main_loop = _method_source("GameBot", "main_loop")
        block = main_loop.split("if self.mode == 6:", 1)[1].split("if self.mode in [2, 3]:", 1)[0]
        self.assertGreaterEqual(block.count("self.zhentu_diag_room_scores("), 3)
        src = _method_source("GameBot", "zhentu_diag_room_scores")
        self.assertIn("take_screenshot(force_new=True)", src)
        self.assertIn("cv2.imwrite", src)
        self.assertIn("zhentu-cancel-ready.png", src)

    def test_mode6_wait_time_is_three_minutes(self):
        """征途队伍等待上限放宽到 180 秒，其它模式仍是 60 秒。"""
        src = _game_bot_source()
        self.assertIn("ZHENTU_TEAM_WAIT_SECONDS = 180", src)
        start = _method_source("GameBotGUI", "start_bot")
        self.assertIn("wait_time = 60", start)
        block = start.split("if mode == 6:", 1)[1].split("friend_invite_enabled", 1)[0]
        self.assertIn("wait_time = ZHENTU_TEAM_WAIT_SECONDS", block)
        self.assertIn("wait_time,", start)  # 传给 GameBot 的第 7 个位置参数


class UnifiedNavigationTests(unittest.TestCase):
    """从任意页面都能统一导航进历练大厅，不卡在基地页上滑。"""

    def test_base_lilian_templates_exist(self):
        for name in ("base-lilian-hall-1.png", "base-lilian-hall-2.png", "zhentu-tab.png"):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "templates", name)),
                            "缺少模板 %s" % name)

    def test_navigation_method_uses_base_specific_templates(self):
        src = _method_source("GameBot", "zhentu_navigate_to_lobby")
        # 直接点底部「基地」TAB 回基地，再用基地专用历练大厅双模板
        self.assertIn('"base-lilian-hall-1.png"', src)
        self.assertIn('"base-lilian-hall-2.png"', src)
        self.assertIn('"base.png"', src)
        self.assertIn('"base-2.png"', src)
        # 不再依赖 zhentu-tab 门控（主线卡关页常命中不了 → 进厅死循环）
        self.assertNotIn('"zhentu-tab.png"', src)

    def test_main_loop_other_page_uses_unified_navigation(self):
        main_loop = _method_source("GameBot", "main_loop")
        block = main_loop.split("if self.mode == 6:", 1)[1].split("if self.mode in [2, 3]:", 1)[0]
        other = block.split("# 其它页面", 1)[1]
        self.assertIn("self.zhentu_navigate_to_lobby()", other)
        # 兜底分支不得再直接上滑找卡片
        self.assertNotIn("self.swipe_up", other)

    def test_base_lilian_template_matches_base_page_only(self):
        cv2 = self._cv2()
        if cv2 is None:
            self.skipTest("opencv 不可用")
        t1 = cv2.imread(os.path.join(ROOT, "templates", "base-lilian-hall-1.png"))
        t2 = cv2.imread(os.path.join(ROOT, "templates", "base-lilian-hall-2.png"))
        self.assertIsNotNone(t1)
        self.assertIsNotNone(t2)
        score = lambda im, t: float(cv2.minMaxLoc(cv2.matchTemplate(im, t, cv2.TM_CCOEFF_NORMED))[1])
        # 两张不同状态的基地页应各自命中一个模板
        base_a = cv2.imread(os.path.join(ROOT, "screenshots", "zhentu_back_to_base.png"))
        base_b = cv2.imread(os.path.join(ROOT, "screenshots", "zhentu_tab_source.png"))
        if base_a is not None:
            self.assertGreaterEqual(max(score(base_a, t1), score(base_a, t2)), 0.9)
        if base_b is not None:
            self.assertGreaterEqual(max(score(base_b, t1), score(base_b, t2)), 0.9)
        # 房间页不得误命中（避免把房间误判成基地）
        room = cv2.imread(os.path.join(ROOT, "screenshots", "zhentu_step1_after_challenge.png"))
        if room is not None:
            self.assertLess(max(score(room, t1), score(room, t2)), 0.7)

    def test_zhentu_tab_distinguishes_base_from_lobby(self):
        cv2 = self._cv2()
        if cv2 is None:
            self.skipTest("opencv 不可用")
        t = cv2.imread(os.path.join(ROOT, "templates", "zhentu-tab.png"))
        score = lambda im: float(cv2.minMaxLoc(cv2.matchTemplate(im, t, cv2.TM_CCOEFF_NORMED))[1])
        base = cv2.imread(os.path.join(ROOT, "screenshots", "zhentu_tab_source.png"))
        lobby = cv2.imread(os.path.join(ROOT, "screenshots", "zhentu_swipe320_lobby.png"))
        if base is not None:
            self.assertGreaterEqual(score(base), 0.9)
        if lobby is not None:
            self.assertLess(score(lobby), 0.7)

    @staticmethod
    def _cv2():
        try:
            import cv2
            return cv2
        except ImportError:
            return None


class TestZhentuRoomTitleWhitelist(unittest.TestCase):
    """房间标题白名单：区分征途房间与被踢出后误入的远征房间。

    房间按钮和「远征一队/二队」标签在两种房间完全通用，只有副本标题可区分。
    实测征途标题自匹配 0.868~1.0，远征房间最高仅 0.45，阈值 0.85 有充足余量。
    """

    TITLES = (
        "zhentu-title-beast.png",
        "zhentu-title-lab.png",
        "zhentu-title-deep-a.png",
        "zhentu-title-deep-b.png",
        "zhentu-title-mist.png",
    )

    def test_lab_title_hits_g2_room_and_nothing_else(self):
        """G2 冰封实验室标题：命中自己房间，且不误命中远征/其它征途房间。"""
        cv2 = self._cv2()
        if cv2 is None:
            self.skipTest("opencv 不可用")
        lab = cv2.imread(os.path.join(ROOT, "templates", "zhentu-title-lab.png"))
        room = cv2.imread(os.path.join(FIXTURES, "zhentu_room_lab.jpg"))
        self.assertIsNotNone(lab, "缺少 templates/zhentu-title-lab.png")
        self.assertIsNotNone(room, "缺少 tests/fixtures/zhentu_room_lab.jpg")
        h, w = lab.shape[:2]
        self.assertLess(h, 80, "G2 标题模板过高(%dpx)，可能混入了限时时长条" % h)
        self.assertGreater(w, 100, "G2 标题模板过窄(%dpx)，可能没裁全文字" % w)
        score = lambda im, t: float(cv2.minMaxLoc(
            cv2.matchTemplate(im, t, cv2.TM_CCOEFF_NORMED))[1])
        # G2 两张房间图：房主态(开始游戏) + 非房主态(准备)，都必须命中
        for shot in ("zhentu_room_lab.jpg", "zhentu_nav_two_swipes.png"):
            img = cv2.imread(os.path.join(FIXTURES, shot))
            self.assertIsNotNone(img, "缺少 G2 房间截图 %s" % shot)
            self.assertGreaterEqual(score(img, lab), 0.85,
                                    "%s 未命中冰封实验室标题" % shot)
        others = ["expedition_room_dark_abbey.png", "g_921097df.jpg",
                  "g_c2a99bff.jpg", "g_df91b6a1.jpg", "g_fdae4140.jpg"]
        for shot in others:
            img = cv2.imread(os.path.join(ROOT, "screenshots", shot))
            self.assertIsNotNone(img, "缺少截图 %s" % shot)
            self.assertLess(score(img, lab), 0.7,
                            "冰封实验室标题误命中 %s" % shot)

    def test_whitelist_templates_exist(self):
        for name in self.TITLES + ("zhentu-leave-sure.png",):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "templates", name)),
                            "缺少模板 %s" % name)

    def test_verify_hits_any_whitelist_title(self):
        bot = _bind_method("zhentu_verify_room_title")
        with mock.patch.object(bot, "find_template", create=True,
                               side_effect=lambda name, threshold=0.8: (10, 20)
                               if name == "zhentu-title-mist.png" else None):
            self.assertTrue(bot.zhentu_verify_room_title())

    def test_verify_rejects_unchecked_dungeon(self):
        """只勾 G1 时，雾隐秘坛标题命中也不能留下。"""
        bot = _bind_method("zhentu_verify_room_title")
        bot.zhentu_title_templates = ["zhentu-title-beast.png"]
        with mock.patch.object(bot, "find_template", create=True,
                               side_effect=lambda name, threshold=0.8: (10, 20)
                               if name == "zhentu-title-mist.png" else None), \
             mock.patch.object(bot, "_wait_render", create=True):
            self.assertFalse(bot.zhentu_verify_room_title(retries=1, interval=0.1))

    def test_verify_empty_templates_rejects(self):
        bot = _bind_method("zhentu_verify_room_title")
        bot.zhentu_title_templates = []
        with mock.patch.object(bot, "find_template", create=True) as find:
            self.assertFalse(bot.zhentu_verify_room_title())
            find.assert_not_called()

    def test_verify_retries_before_rejecting(self):
        """判定非征途房间需双轮确认：每轮重试 + 轮间等待，避免单帧抖动误退。

        误退代价很高（要重跑整条入口链路，反复发生会卡住），而多等几秒
        让画面渲染稳定是可接受的，所以「退出」判定必须保守。
        """
        bot = _bind_method("zhentu_verify_room_title")
        with mock.patch.object(bot, "find_template", create=True, return_value=None), \
             mock.patch.object(bot, "_wait_render", create=True) as wait:
            self.assertFalse(bot.zhentu_verify_room_title(retries=3, interval=0.4))
            # 每轮 (retries-1)=2 次等待 × 2 轮 + 轮间 1 次 = 5 次
            self.assertEqual(wait.call_count, 5)
            # 轮间必须有一次较长的稳定等待(0.8s)
            self.assertIn(mock.call(0.8), wait.call_args_list)

    def test_hit_on_second_round_passes(self):
        """第一轮没渲染出来、第二轮才出现标题，也必须判为征途房间（不误退）。"""
        bot = _bind_method("zhentu_verify_room_title")
        calls = {"n": 0}

        def fake_find(name, threshold=0.8):
            calls["n"] += 1
            return (10, 20) if calls["n"] >= 5 else None

        with mock.patch.object(bot, "find_template", create=True, side_effect=fake_find), \
             mock.patch.object(bot, "_wait_render", create=True):
            self.assertTrue(bot.zhentu_verify_room_title(retries=3, interval=0.4))

    def test_verify_stops_when_esc_pressed(self):
        bot = _bind_method("zhentu_verify_room_title")
        bot.running = False
        with mock.patch.object(bot, "find_template", create=True) as find:
            self.assertFalse(bot.zhentu_verify_room_title())
            find.assert_not_called()

    def test_titles_separate_zhentu_from_expedition_room(self):
        cv2 = self._cv2()
        if cv2 is None:
            self.skipTest("opencv 不可用")
        score = lambda im, t: float(cv2.minMaxLoc(
            cv2.matchTemplate(im, t, cv2.TM_CCOEFF_NORMED))[1])
        templates = [cv2.imread(os.path.join(ROOT, "templates", n)) for n in self.TITLES]
        expedition = cv2.imread(os.path.join(ROOT, "screenshots", "expedition_room_dark_abbey.png"))
        self.assertTrue(all(t is not None for t in templates))
        self.assertIsNotNone(expedition)
        # 每张征途图至少命中一个标题；远征房间对所有标题都远低于阈值
        for shot in ("g_921097df.jpg", "g_c2a99bff.jpg", "g_df91b6a1.jpg", "g_fdae4140.jpg"):
            img = cv2.imread(os.path.join(ROOT, "screenshots", shot))
            self.assertIsNotNone(img, "缺少征途房间截图 %s" % shot)
            self.assertGreaterEqual(max(score(img, t) for t in templates), 0.85,
                                    "%s 未命中任何征途标题" % shot)
        self.assertLess(max(score(expedition, t) for t in templates), 0.7)

    def test_titles_are_pure_text_no_dynamic_chat_notice(self):
        """标题模板必须是纯文字，不能带入标题下方会实时刷新的世界聊天通知。

        这正是「明明在征途房间却退出重进」的根因：旧模板裁进了一条
        「xx在开启宝箱时获得了…」通知，通知一变同一房间就匹配不到。
        约束：模板高度应接近单行标题（<80px），且对 4 张征途房间图
        各自都能稳定命中（≥0.85），不能只匹配到自己那张。
        """
        cv2 = self._cv2()
        if cv2 is None:
            self.skipTest("opencv 不可用")
        templates = [cv2.imread(os.path.join(ROOT, "templates", n)) for n in self.TITLES]
        self.assertTrue(all(t is not None for t in templates))
        for t in templates:
            h, w = t.shape[:2]
            self.assertLess(h, 80, "标题模板过高(%dpx)，可能混入了动态通知条" % h)
            self.assertGreater(w, 100, "标题模板过窄(%dpx)，可能没裁全文字" % w)
        score = lambda im, t: float(cv2.minMaxLoc(
            cv2.matchTemplate(im, t, cv2.TM_CCOEFF_NORMED))[1])
        # 每张征途图必须被至少一个模板命中——而不只是"自己那张"能命中
        for shot in ("g_921097df.jpg", "g_c2a99bff.jpg", "g_df91b6a1.jpg", "g_fdae4140.jpg"):
            img = cv2.imread(os.path.join(ROOT, "screenshots", shot))
            best = max(score(img, t) for t in templates)
            self.assertGreaterEqual(best, 0.85, "%s 未被任何纯标题模板稳定命中(%.3f)" % (shot, best))

    def test_leave_wrong_room_clicks_sure_not_cancel(self):
        """退出错误房间要点「确定」离开，不能点「取消」留在队伍。"""
        bot = _bind_method("zhentu_leave_wrong_room")
        with mock.patch.object(bot, "click_template", create=True, return_value=True) as click, \
             mock.patch.object(bot, "find_template", create=True,
                               side_effect=lambda name, threshold=0.8: (10, 20)
                               if name == "leave-team-confirm.png" else None), \
             mock.patch.object(bot, "_wait_render", create=True), \
             mock.patch.object(bot, "zhentu_navigate_to_lobby", create=True) as nav, \
             mock.patch.object(bot, "zhentu_join_team", create=True, return_value=True) as join:
            self.assertTrue(bot.zhentu_leave_wrong_room())
            clicked = [c.args[0] for c in click.call_args_list]
            self.assertIn("zhentu-back.png", clicked)
            self.assertIn("zhentu-leave-sure.png", clicked)
            self.assertNotIn("leave-cancel.png", clicked)
            nav.assert_called_once_with()
            join.assert_called_once_with()

    def test_leave_wrong_room_aborts_on_esc(self):
        bot = _bind_method("zhentu_leave_wrong_room")
        bot.running = False
        with mock.patch.object(bot, "click_template", create=True) as click:
            self.assertFalse(bot.zhentu_leave_wrong_room())
            click.assert_not_called()

    def test_main_loop_checks_whitelist_in_both_room_branches(self):
        main_loop = _method_source("GameBot", "main_loop")
        block = main_loop.split("if self.mode == 6:", 1)[1].split("if self.mode in [2, 3]:", 1)[0]
        self.assertGreaterEqual(block.count("self.zhentu_verify_room_title()"), 2)
        self.assertGreaterEqual(block.count("self.zhentu_rejoin_hall()"), 2)
        # 白名单判定必须发生在房间分支内，不能在大厅/入口分支
        room = block.index('self.find_template("zhentu-team-hall.png", 0.85)')
        verify = block.index("self.zhentu_verify_room_title()")
        self.assertLess(room, verify)

    def test_wrong_room_rejoins_instead_of_leaving(self):
        """标题不在白名单：不退队，直接在当前房间重新「组队大厅 → 快速加入」。"""
        main_loop = _method_source("GameBot", "main_loop")
        block = main_loop.split("if self.mode == 6:", 1)[1].split("if self.mode in [2, 3]:", 1)[0]
        self.assertNotIn("self.zhentu_leave_wrong_room()", block)
        self.assertNotIn("退出重进", block)
        marker = "if not self.zhentu_verify_room_title():"
        self.assertEqual(block.count(marker), 2, "房间分支应各有一次白名单判定")
        idx = block.find(marker)
        while idx != -1:
            tail = block[idx:idx + 400]
            self.assertIn("self.zhentu_rejoin_hall()", tail,
                          "白名单未命中后必须重新快速加入")
            self.assertLess(tail.index("self.zhentu_rejoin_hall()"), tail.index("continue"),
                            "重新加入后必须 continue，避免同轮继续点准备")
            idx = block.find(marker, idx + 1)

    def test_main_loop_skips_join_when_navigation_fails(self):
        """导航失败时不能再滚卡片——在基地页滚只会一直刷「未找到征途卡片」。"""
        main_loop = _method_source("GameBot", "main_loop")
        block = main_loop.split("if self.mode == 6:", 1)[1].split("if self.mode in [2, 3]:", 1)[0]
        self.assertIn("if not self.zhentu_navigate_to_lobby():", block)
        nav = block.index("if not self.zhentu_navigate_to_lobby():")
        join = block.index("self.zhentu_join_team()", nav)
        # continue 必须夹在导航失败判定与 join 之间
        self.assertIn("continue", block[nav:join])

    def test_tab_position_guard_requires_bottom_area(self):
        """base 模板也可能假命中，点之前必须校验位置在屏幕底部。"""
        nav = _method_source("GameBot", "zhentu_navigate_to_lobby")
        self.assertIn("> 880", nav)
        self.assertIn('"base.png"', nav)
        self.assertIn("base-lilian-hall-2.png", nav)
        # 兜底点基地后必须同轮重试建筑标签，不能只靠 experience.png
        fallback = nav.index("self.find_click_base()")
        retry = nav.index('"base-lilian-hall-1.png"', fallback)
        self.assertLess(fallback, retry)

    def test_navigate_clicks_base_without_zhentu_tab(self):
        """主线卡关页无 zhentu-tab 时仍应点基地 TAB，再点历练大厅建筑。"""
        bot = _bind_method("zhentu_navigate_to_lobby")
        bot.game_window = (100, 50)
        clicks = []

        def fake_find(name, threshold=0.8):
            if name in ("base.png", "base-2.png"):
                return (150, 50 + 920)  # 相对 y=920 > 880
            return None

        def fake_click_first(names, sleep_after=0.05):
            if "base-lilian-hall-1.png" in names:
                clicks.append("lilian")
                return True
            return False

        with mock.patch.object(bot, "zhentu_in_lobby", create=True, return_value=False), \
             mock.patch.object(bot, "find_zhentu_challenge_anchor", create=True, return_value=None), \
             mock.patch.object(bot, "find_zhentu_title", create=True, return_value=None), \
             mock.patch.object(bot, "find_template", create=True, side_effect=fake_find), \
             mock.patch.object(bot, "click", create=True) as click, \
             mock.patch.object(bot, "click_first_template", create=True, side_effect=fake_click_first), \
             mock.patch.object(bot, "find_click_base", create=True) as base_fb, \
             mock.patch.object(bot, "find_click_experience", create=True) as exp, \
             mock.patch("time.sleep"):
            self.assertTrue(bot.zhentu_navigate_to_lobby(tag="远征"))
        click.assert_called_once_with(150, 970)
        self.assertEqual(clicks, ["lilian"])
        base_fb.assert_not_called()
        exp.assert_not_called()

    def test_navigate_retries_lilian_after_find_click_base(self):
        """兜底点到基地后必须同轮重试建筑标签，不能只走 experience.png。"""
        bot = _bind_method("zhentu_navigate_to_lobby")
        bot.game_window = (100, 50)
        attempts = {"n": 0}

        def fake_click_first(names, sleep_after=0.05):
            if "base-lilian-hall-1.png" not in names:
                return False
            attempts["n"] += 1
            return attempts["n"] >= 2  # 第一次失败，find_click_base 后再试成功

        with mock.patch.object(bot, "zhentu_in_lobby", create=True, return_value=False), \
             mock.patch.object(bot, "find_zhentu_challenge_anchor", create=True, return_value=None), \
             mock.patch.object(bot, "find_zhentu_title", create=True, return_value=None), \
             mock.patch.object(bot, "find_template", create=True, return_value=None), \
             mock.patch.object(bot, "click_first_template", create=True, side_effect=fake_click_first), \
             mock.patch.object(bot, "find_click_base", create=True) as base_fb, \
             mock.patch.object(bot, "find_click_experience", create=True) as exp, \
             mock.patch("time.sleep"):
            self.assertTrue(bot.zhentu_navigate_to_lobby())
        base_fb.assert_called_once()
        self.assertEqual(attempts["n"], 2)
        exp.assert_not_called()

    def test_startup_waits_for_render_before_loop(self):
        """窗口 resize 后首帧未稳定，主循环前必须清缓存并等待渲染。"""
        main_loop = _method_source("GameBot", "main_loop")
        self.assertIn("self.resize_game_window()", main_loop)
        self.assertIn("self._screenshot_bgr = None", main_loop)
        resize = main_loop.index("self.resize_game_window()")
        wait = main_loop.index("self._wait_render(0.8)")
        self.assertLess(resize, wait)

    def test_in_lobby_uses_back_arrow_not_card_anchor(self):
        """大厅页判据用返回箭头+排除房间，不能用征途卡片锚点。

        刚进大厅征途卡片在页面下方没露出：标题只有0.895、锚点0.434，
        用卡片锚点判定会导致已在厅内却反复刷「导航未成功」。
        """
        bot = _bind_method("zhentu_in_lobby")

        def fake_find(name, threshold=0.8):
            if name in ("zhentu-back.png", "return-1.png"):
                return (10, 20)  # 返回箭头命中
            return None  # 无房间按钮

        with mock.patch.object(bot, "find_template", create=True, side_effect=fake_find):
            self.assertTrue(bot.zhentu_in_lobby())

    def test_in_lobby_excludes_room_page(self):
        """房间页也有返回箭头，必须靠房间按钮排除，否则把房间当大厅。"""
        bot = _bind_method("zhentu_in_lobby")

        def fake_find(name, threshold=0.8):
            if name == "zhentu-back.png":
                return (10, 20)
            if name == "zhentu-team-hall.png":
                return (30, 40)  # 房间按钮命中
            return None

        with mock.patch.object(bot, "find_template", create=True, side_effect=fake_find):
            self.assertFalse(bot.zhentu_in_lobby())

    def test_in_lobby_excludes_ready_waiting_room(self):
        """已准备态只剩「取消准备」+返回箭头：不能判成大厅。

        等待结束回到正常判定时，若房间被当成大厅就会走入口链路，
        在房间里刷「未识别当前页面(既非基地也非大厅)」并反复上滑。
        """
        bot = _bind_method("zhentu_in_lobby")

        def fake_find(name, threshold=0.8):
            if name in ("zhentu-back.png", "return-1.png"):
                return (10, 20)  # 房间页也有返回箭头
            if name == "zhentu-cancel-ready.png":
                return (30, 40)  # 只有取消准备命中
            return None

        with mock.patch.object(bot, "find_template", create=True, side_effect=fake_find):
            self.assertFalse(bot.zhentu_in_lobby())

    def test_in_lobby_distinguishes_real_pages(self):
        """用真实截图验证：大厅命中、基地/征途房间/远征房间都不命中。"""
        cv2 = self._cv2()
        if cv2 is None:
            self.skipTest("opencv 不可用")
        score = lambda im, t: float(cv2.minMaxLoc(
            cv2.matchTemplate(im, t, cv2.TM_CCOEFF_NORMED))[1])
        back = lambda im: max(score(im, cv2.imread(os.path.join(ROOT, "templates", n)))
                              for n in ("zhentu-back.png", "return-1.png"))
        room = lambda im: max(score(im, cv2.imread(os.path.join(ROOT, "templates", n)))
                              for n in ("expedition-ready.png", "zhentu-team-hall.png",
                                        "start-game-button.png"))
        lobby_shots = (
            "C:/Users/Administrator/.workbuddy/clipboard-images/clipboard-2026-11-29T12-08-03-037Z-5252772f.jpg",
            "screenshots/zhentu_nav_lobby.png",
        )
        for p in lobby_shots:
            im = cv2.imread(p)
            if im is None:
                continue
            self.assertGreaterEqual(back(im), 0.85, "%s 返回箭头未命中" % p)
            self.assertLess(room(im), 0.9, "%s 误命中房间按钮" % p)
        for p in ("screenshots/g_921097df.jpg", "screenshots/expedition_room_dark_abbey.png"):
            im = cv2.imread(p)
            if im is None:
                continue
            self.assertGreaterEqual(room(im), 0.9, "%s 房间按钮未命中" % p)

    def test_main_loop_uses_in_lobby_before_navigation(self):
        main_loop = _method_source("GameBot", "main_loop")
        block = main_loop.split("if self.mode == 6:", 1)[1].split("if self.mode in [2, 3]:", 1)[0]
        self.assertIn("if self.zhentu_in_lobby()", block)
        in_lobby = block.index("if self.zhentu_in_lobby()")
        nav = block.index("self.zhentu_navigate_to_lobby()")
        self.assertLess(in_lobby, nav)

    @staticmethod
    def _cv2():
        try:
            import cv2
            return cv2
        except ImportError:
            return None


if __name__ == "__main__":
    unittest.main()
