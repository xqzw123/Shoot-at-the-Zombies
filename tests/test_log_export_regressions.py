"""GUI 日志导出 + 启动轮转回归测试。

背景：客户反馈"环球单人用不上"时拿不到日志——发布版日志写在
%APPDATA%\\jiangshikaipao（不在安装目录），客户不会手动找。
修复：GUI 加"导出日志"按钮直接另存；启动时把上一份日志转存为 .1，
既避免多次运行无限累积，又保留一份历史供排查。
"""
from __future__ import annotations

import os
import tempfile
import unittest
from unittest import mock

import game_bot


class TestLogRotation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.log = os.path.join(self.tmp.name, "bot.log")
        self.bak = os.path.join(self.tmp.name, "bot.log.1")

    def test_first_start_rotates_current_log(self):
        """已有日志时：当前日志转存为 .1，原路径清空。"""
        with open(self.log, "w", encoding="utf-8") as fh:
            fh.write("上一次运行的日志\n")
        self.assertTrue(game_bot.rotate_log_file(self.log, self.bak))
        with open(self.bak, encoding="utf-8") as fh:
            self.assertIn("上一次运行的日志", fh.read())
        self.assertFalse(os.path.exists(self.log), "当前日志应已腾空")

    def test_second_start_keeps_only_one_backup(self):
        """再次启动：旧的 .1 被覆盖，不无限累积。"""
        with open(self.log, "w", encoding="utf-8") as fh:
            fh.write("第二轮日志")
        with open(self.bak, "w", encoding="utf-8") as fh:
            fh.write("更早的日志")
        game_bot.rotate_log_file(self.log, self.bak)
        with open(self.bak, encoding="utf-8") as fh:
            content = fh.read()
        self.assertIn("第二轮日志", content)
        self.assertNotIn("更早的日志", content)

    def test_no_log_is_noop(self):
        """首次安装没有日志时：静默跳过，不报错。"""
        self.assertFalse(game_bot.rotate_log_file(self.log, self.bak))
        self.assertFalse(os.path.exists(self.bak))


class TestExportLog(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.log = os.path.join(self.tmp.name, "bot.log")
        self.bak = os.path.join(self.tmp.name, "bot.log.1")

    def _make_gui_stub(self):
        """不启动 Tk，最小桩测 export_log 逻辑。"""
        gui = object.__new__(game_bot.GameBotGUI)
        gui.status_var = mock.Mock()
        return gui

    def test_export_copies_log_to_chosen_path(self):
        """导出：把当前日志复制到用户选的位置。"""
        with open(self.log, "w", encoding="utf-8") as fh:
            fh.write("[12:00:00] 关键日志\n")
        dest = os.path.join(self.tmp.name, "导出", "运行日志.log")
        os.makedirs(os.path.dirname(dest))

        gui = self._make_gui_stub()
        with mock.patch.object(game_bot, "LOG_FILE", self.log), \
             mock.patch.object(game_bot, "LOG_BACKUP", self.bak), \
             mock.patch.object(game_bot.filedialog, "asksaveasfilename", return_value=dest), \
             mock.patch.object(game_bot.messagebox, "showinfo") as info:
            gui.export_log()

        with open(dest, encoding="utf-8") as fh:
            self.assertIn("关键日志", fh.read())
        info.assert_called_once()
        gui.status_var.set.assert_called_with("日志已导出")

    def test_export_without_log_prompts(self):
        """没有日志时给出提示，不弹保存对话框。"""
        gui = self._make_gui_stub()
        with mock.patch.object(game_bot, "LOG_FILE", self.log), \
             mock.patch.object(game_bot.filedialog, "asksaveasfilename") as dialog, \
             mock.patch.object(game_bot.messagebox, "showinfo") as info:
            gui.export_log()
        dialog.assert_not_called()
        info.assert_called_once()

    def test_export_cancel_is_noop(self):
        """用户取消保存对话框时不做任何事。"""
        with open(self.log, "w", encoding="utf-8") as fh:
            fh.write("日志")
        gui = self._make_gui_stub()
        with mock.patch.object(game_bot, "LOG_FILE", self.log), \
             mock.patch.object(game_bot.filedialog, "asksaveasfilename", return_value=""), \
             mock.patch.object(game_bot.messagebox, "showinfo") as info:
            gui.export_log()
        info.assert_not_called()


if __name__ == "__main__":
    unittest.main()
