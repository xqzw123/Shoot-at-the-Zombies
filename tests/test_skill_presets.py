"""技能方案（方案1~3）回归。

覆盖：默认值、三套互不干扰、切换时当前编辑回写、存盘/重载、旧配置迁移、
以及启动/停止时方案单选按钮的禁用与恢复。
"""
from __future__ import annotations

import ast
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GAME_BOT_PATH = os.path.join(ROOT, "game_bot.py")


def _source() -> str:
    with open(GAME_BOT_PATH, encoding="utf-8") as fh:
        return fh.read()


def _gui_method_source(method_name: str) -> str:
    source = _source()
    tree = ast.parse(source)
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "GameBotGUI":
            for item in node.body:
                if isinstance(item, ast.FunctionDef) and item.name == method_name:
                    return ast.get_source_segment(source, item)
    raise AssertionError("找不到 GameBotGUI.%s" % method_name)


class TestPresetDefaults(unittest.TestCase):
    """三套默认值：方案1=代码默认，方案2/3=用户指定组合。"""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, ROOT)
        import game_bot

        cls.gb = game_bot

    def test_preset_order(self):
        self.assertEqual(self.gb.SKILL_PRESET_ORDER, (1, 2, 3))

    def test_preset1_is_code_default(self):
        preset = self.gb.default_skill_preset(1)
        self.assertEqual(
            preset["priority_skills"],
            ["干冰弹", "空投轰炸", "枪械", "温压弹", ""],
        )

    def test_preset2_defaults(self):
        preset = self.gb.default_skill_preset(2)
        self.assertEqual(
            preset["priority_skills"],
            ["空投轰炸", "温压弹", "时空裂隙", "装甲车", ""],
        )

    def test_preset3_defaults(self):
        preset = self.gb.default_skill_preset(3)
        self.assertEqual(
            preset["priority_skills"],
            ["时空裂隙", "跃迁电子", "电极柱", "电磁穿刺", ""],
        )

    def test_every_preset_has_derivative_defaults(self):
        """每套方案里每个技能都要带 3 格衍生默认值（空技能除外）。"""
        for idx in self.gb.SKILL_PRESET_ORDER:
            preset = self.gb.default_skill_preset(idx)
            for name in preset["priority_skills"]:
                if not name:
                    continue
                self.assertIn(name, preset["priority_derivatives"], f"方案{idx} 缺 {name}")
                self.assertEqual(
                    len(preset["priority_derivatives"][name]), 3,
                    f"方案{idx} {name} 衍生不足 3 格",
                )
                self.assertTrue(
                    any(preset["priority_derivatives"][name]),
                    f"方案{idx} {name} 衍生默认值全空",
                )

    def test_preset_skills_are_valid_names(self):
        valid = {s["name"] for s in self.gb.SKILL_LIST}
        for idx in self.gb.SKILL_PRESET_ORDER:
            for name in self.gb.default_skill_preset(idx)["priority_skills"]:
                if name:
                    self.assertIn(name, valid, f"方案{idx} 含未知技能 {name}")

    def test_normalize_pads_and_falls_back(self):
        out = self.gb.normalize_preset(
            {"priority_skills": ["空投轰炸"], "priority_derivatives": {"空投轰炸": ["精准打击"]}}
        )
        self.assertEqual(out["priority_skills"], ["空投轰炸", "", "", "", ""])
        self.assertEqual(
            out["priority_derivatives"]["空投轰炸"], ["精准打击", "", ""]
        )

    def test_normalize_keeps_defaults_for_missing_derivative_key(self):
        out = self.gb.normalize_preset({"priority_skills": ["温压弹"]})
        self.assertEqual(
            out["priority_derivatives"]["温压弹"],
            self.gb.SKILL_DEFAULT_DERIVATIVES["温压弹"][:3],
        )

    def test_normalize_tolerates_garbage(self):
        for raw in ("bad", None, {}, {"priority_skills": "x"}):
            out = self.gb.normalize_preset(raw)
            self.assertEqual(out["priority_skills"], ["", "", "", "", ""])
            self.assertEqual(out["priority_derivatives"], {})


class TestPresetGuiSource(unittest.TestCase):
    """源码断言：切换/存盘/禁用链路必须齐全。"""

    def test_radio_buttons_created_for_each_preset(self):
        src = _gui_method_source("create_widgets")
        self.assertIn("SKILL_PRESET_ORDER", src)
        self.assertIn("self.preset_radios", src)
        self.assertIn("command=self.on_preset_changed", src)

    def test_switch_writes_back_before_loading(self):
        src = _gui_method_source("on_preset_changed")
        self.assertIn("self.skill_presets[old_index] = self._collect_current_preset()", src)
        self.assertIn("self._apply_preset_to_gui(new_index)", src)

    def test_save_config_persists_all_presets(self):
        src = _gui_method_source("save_config")
        self.assertIn("active_preset", src)
        self.assertIn("skill_presets", src)
        self.assertIn("self.skill_presets[active] = self._collect_current_preset()", src)

    def test_load_config_migrates_legacy(self):
        src = _gui_method_source("load_config")
        self.assertIn("skill_presets", src)
        self.assertIn("normalize_preset(legacy)", src)

    def test_radios_disabled_on_start_and_restored_on_stop(self):
        self.assertIn("self.preset_radios", _gui_method_source("start_bot"))
        stop_src = _gui_method_source("stop_bot")
        self.assertIn("self.preset_radios", stop_src)
        self.assertIn("state=tk.NORMAL", stop_src)

    def test_preset_row_is_above_skill_rows(self):
        """方案单选必须独占一行且在 5 行优先技能之上（用户明确要求）。"""
        src = _gui_method_source("create_widgets")
        self.assertIn("preset_frame.grid(row=7, column=0, columnspan=3", src)
        self.assertIn("row=SKILL_ROW_BASE + i, column=1", src)
        self.assertIn("row=SKILL_ROW_BASE + i, column=2", src)
        self.assertIn("SKILL_ROW_BASE = 8", _source())


class TestPresetGuiRuntime(unittest.TestCase):
    """真实实例化 GUI：切换、编辑保留、存盘重载、旧配置迁移。"""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, ROOT)
        import tkinter

        cls.tk = tkinter
        cls.gb = None

    def setUp(self):
        try:
            import game_bot  # noqa: F401
        except Exception as exc:  # pragma: no cover
            self.skipTest("game_bot 不可导入: %s" % exc)
        self._tmp = tempfile.TemporaryDirectory()
        self._old_cwd = os.getcwd()
        self._old_stdout = sys.stdout
        os.chdir(self._tmp.name)
        self.roots = []

    def tearDown(self):
        for root in self.roots:
            try:
                root.destroy()
            except Exception:
                pass
        # GameBotGUI 会把 sys.stdout 换成绑定控件的写入器，控件销毁后必须复位，
        # 否则下一个用例里 load_config 的 print 会打到已销毁的 widget 上。
        sys.stdout = self._old_stdout
        os.chdir(self._old_cwd)
        self._tmp.cleanup()

    def _gui(self):
        import game_bot

        sys.stdout = self._old_stdout
        root = self.tk.Tk()
        self.roots.append(root)
        return game_bot.GameBotGUI(root)

    def _skills(self, gui):
        return [v.get() for v in gui.priority_skill_vars]

    def _write_config(self, data):
        with open("config.json", "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False)

    def test_defaults_on_empty_config(self):
        gui = self._gui()
        self.assertEqual(self._skills(gui), ["干冰弹", "空投轰炸", "枪械", "温压弹", ""])

    def test_switch_loads_each_preset(self):
        gui = self._gui()
        gui.preset_var.set(2)
        gui.on_preset_changed()
        self.assertEqual(self._skills(gui), ["空投轰炸", "温压弹", "时空裂隙", "装甲车", ""])
        gui.preset_var.set(3)
        gui.on_preset_changed()
        self.assertEqual(self._skills(gui), ["时空裂隙", "跃迁电子", "电极柱", "电磁穿刺", ""])

    def test_edit_survives_switch_round_trip(self):
        gui = self._gui()
        gui.preset_var.set(3)
        gui.on_preset_changed()
        gui.priority_skill_vars[4].set("枪械")
        gui._fill_derivative_defaults(4, "枪械", force=True)
        gui.preset_var.set(1)
        gui.on_preset_changed()
        self.assertEqual(self._skills(gui), ["干冰弹", "空投轰炸", "枪械", "温压弹", ""])
        gui.preset_var.set(3)
        gui.on_preset_changed()
        self.assertEqual(self._skills(gui)[4], "枪械", "方案3 的编辑应保留")
        self.assertEqual(
            gui._collect_priority_derivatives()["枪械"],
            ["连发", "齐射", "子弹弹射"],
        )

    def test_presets_do_not_leak_into_each_other(self):
        gui = self._gui()
        gui.preset_var.set(2)
        gui.on_preset_changed()
        gui.priority_skill_vars[0].set("燃油弹")
        gui.preset_var.set(1)
        gui.on_preset_changed()
        self.assertEqual(self._skills(gui)[0], "干冰弹", "方案2 的改动不能污染方案1")

    def test_save_and_reload(self):
        gui = self._gui()
        gui.preset_var.set(2)
        gui.on_preset_changed()
        gui.priority_skill_vars[4].set("高能射线")
        gui.save_config()
        with open("config.json", encoding="utf-8") as fh:
            cfg = json.load(fh)
        self.assertEqual(cfg["active_preset"], 2)
        self.assertEqual(set(cfg["skill_presets"]), {"1", "2", "3"})
        self.assertEqual(cfg["skill_presets"]["2"]["priority_skills"][4], "高能射线")

        gui2 = self._gui()
        self.assertEqual(gui2._current_preset, 2)
        self.assertEqual(self._skills(gui2)[4], "高能射线")
        gui2.preset_var.set(3)
        gui2.on_preset_changed()
        self.assertEqual(self._skills(gui2), ["时空裂隙", "跃迁电子", "电极柱", "电磁穿刺", ""])

    def test_legacy_config_becomes_preset1(self):
        self._write_config(
            {
                "priority_skills": ["空投轰炸", "温压弹", "电极柱", "时空裂隙", "枪械"],
                "priority_derivatives": {"空投轰炸": ["精准打击"]},
            }
        )
        gui = self._gui()
        self.assertEqual(gui._current_preset, 1)
        self.assertEqual(
            self._skills(gui),
            ["空投轰炸", "温压弹", "电极柱", "时空裂隙", "枪械"],
        )
        self.assertEqual(gui.skill_presets[2]["priority_skills"][0], "空投轰炸")
        self.assertEqual(gui.skill_presets[3]["priority_skills"][0], "时空裂隙")

    def test_corrupt_preset_falls_back_to_default(self):
        self._write_config({"skill_presets": {"1": "bad", "2": None}, "active_preset": 9})
        gui = self._gui()
        self.assertEqual(gui._current_preset, 1)
        self.assertEqual(self._skills(gui), ["干冰弹", "空投轰炸", "枪械", "温压弹", ""])
        self.assertEqual(
            gui.skill_presets[2]["priority_skills"],
            ["空投轰炸", "温压弹", "时空裂隙", "装甲车", ""],
        )

    def test_preset_row_renders_above_skill_rows(self):
        """真实布局：方案行屏幕 y 必须小于所有技能行，且窗口高度够放下全部控件。"""
        gui = self._gui()
        gui.root.update_idletasks()
        preset_y = gui.preset_radios[0].master.winfo_rooty()
        skill_ys = [c.winfo_rooty() for c in gui.priority_skill_combos]
        self.assertLess(preset_y, min(skill_ys), "方案单选必须在优先技能上方")
        # 方案行与第一行技能不能挤在同一行
        self.assertLess(preset_y + gui.preset_radios[0].master.winfo_height(), skill_ys[0])
        # 窗口高度不低于控件需求高度，否则底部控制台会被挤掉
        self.assertGreaterEqual(
            gui.root.winfo_height(), gui.root.winfo_reqheight(),
            "窗口高度不足，底部控件会被裁切",
        )


if __name__ == "__main__":
    unittest.main()
