"""同名双窗：按启动渠道（微信 / 应用宝）优先选 hwnd。"""
import os
import sys
import unittest
from unittest import mock

import game_bot
import launcher


class TestPickHwndByChannel(unittest.TestCase):
    def test_normalize_defaults_to_wechat(self):
        self.assertEqual(game_bot.normalize_window_channel(None), "wechat")
        self.assertEqual(game_bot.normalize_window_channel(""), "wechat")
        self.assertEqual(game_bot.normalize_window_channel("应用宝"), "androws")
        self.assertEqual(game_bot.normalize_window_channel("ANDROWS"), "androws")

    def test_prefer_wechat_when_both_present(self):
        cands = [
            (111, r"E:\Program Files\Tencent\Androws\WmpfRuntime\WeChatAppEx.exe"),
            (222, r"C:\Users\a\AppData\Roaming\Tencent\xwechat\xplugin\WeChatAppEx.exe"),
        ]
        self.assertEqual(game_bot.pick_hwnd_by_channel(cands, "wechat"), 222)

    def test_prefer_androws_when_selected(self):
        cands = [
            (111, r"E:\Program Files\Tencent\Androws\WmpfRuntime\WeChatAppEx.exe"),
            (222, r"C:\Users\a\AppData\Roaming\Tencent\xwechat\xplugin\WeChatAppEx.exe"),
        ]
        self.assertEqual(game_bot.pick_hwnd_by_channel(cands, "androws"), 111)

    def test_fallback_to_any_when_preferred_missing(self):
        cands = [
            (111, r"E:\Program Files\Tencent\Androws\WmpfRuntime\WeChatAppEx.exe"),
        ]
        self.assertEqual(game_bot.pick_hwnd_by_channel(cands, "wechat"), 111)

    def test_empty_candidates_returns_none(self):
        self.assertIsNone(game_bot.pick_hwnd_by_channel([], "wechat"))


class TestChannelInstanceMutex(unittest.TestCase):
    def tearDown(self):
        import ctypes
        for attr in ("_INSTANCE_MUTEX", "_HEARTBEAT_MUTEX"):
            handle = getattr(launcher, attr, None)
            setattr(launcher, attr, None)
            if handle and os.name == "nt":
                ctypes.WinDLL("kernel32").CloseHandle(handle)

    def test_different_channels_can_both_acquire(self):
        pid = os.getpid()
        a = "Local\\ShootAtZombies.TestChan.A.%d" % pid
        b = "Local\\ShootAtZombies.TestChan.B.%d" % pid
        launcher._INSTANCE_MUTEX = None
        self.assertTrue(launcher._acquire_single_instance(a))
        held = launcher._INSTANCE_MUTEX
        launcher._INSTANCE_MUTEX = None
        try:
            self.assertTrue(launcher._acquire_single_instance(b))
        finally:
            if launcher._INSTANCE_MUTEX:
                import ctypes
                ctypes.WinDLL("kernel32").CloseHandle(launcher._INSTANCE_MUTEX)
            launcher._INSTANCE_MUTEX = held

    def test_heartbeat_owner_only_first_wins(self):
        name = "Local\\ShootAtZombies.TestHb.%d" % os.getpid()
        launcher._HEARTBEAT_MUTEX = None
        self.assertTrue(launcher._try_own_heartbeat(name))
        owned = launcher._HEARTBEAT_MUTEX
        launcher._HEARTBEAT_MUTEX = None
        try:
            self.assertFalse(launcher._try_own_heartbeat(name))
        finally:
            launcher._HEARTBEAT_MUTEX = owned


class TestResolveLaunchChannel(unittest.TestCase):
    def test_argv_overrides_config(self):
        with mock.patch.object(sys, "argv", ["launcher.py", "--channel", "androws"]):
            self.assertEqual(
                launcher.resolve_launch_channel({"window_channel": "wechat"}),
                "androws",
            )

    def test_config_used_when_no_argv(self):
        with mock.patch.object(sys, "argv", ["launcher.py"]):
            self.assertEqual(
                launcher.resolve_launch_channel({"window_channel": "androws"}),
                "androws",
            )


if __name__ == "__main__":
    unittest.main()
