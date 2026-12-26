# -*- coding: utf-8 -*-
"""新功能单元测试：外部 Python 探测 / 打包用解释器选择 / 深色模式配置"""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import packer_core as core  # noqa: E402
import exe_packer  # noqa: E402


class TestBuildPython(unittest.TestCase):
    def test_find_returns_working_python(self):
        py = core.find_build_python()
        self.assertIsNotNone(py)
        self.assertTrue(Path(py).is_file())
        self.assertTrue(core._python_works(py))

    def test_override_valid(self):
        old = os.environ.get("PACKER_PYTHON")
        os.environ["PACKER_PYTHON"] = sys.executable
        try:
            self.assertEqual(core.find_build_python(), sys.executable)
        finally:
            if old is None:
                os.environ.pop("PACKER_PYTHON", None)
            else:
                os.environ["PACKER_PYTHON"] = old

    def test_override_invalid(self):
        old = os.environ.get("PACKER_PYTHON")
        os.environ["PACKER_PYTHON"] = r"Z:\不存在的\python.exe"
        try:
            self.assertIsNone(core.find_build_python())
            if core.IS_FROZEN:
                self.assertIsNone(core.get_build_python())
        finally:
            if old is None:
                os.environ.pop("PACKER_PYTHON", None)
            else:
                os.environ["PACKER_PYTHON"] = old

    def test_external_probe(self):
        items = core._check_env_external(sys.executable)
        names = " ".join(i["name"] for i in items)
        for key in ("Python", "pip", "tkinter", "Pillow", "PyInstaller"):
            self.assertIn(key, names)
        self.assertTrue(all(i["ok"] for i in items), items)

    def test_check_env_explicit_python(self):
        items = core.check_environment(sys.executable)
        self.assertTrue(all(i["ok"] for i in items))

    def test_probe_bad_python(self):
        items = core._check_env_external(r"Z:\不存在的\python.exe")
        self.assertFalse(items[0]["ok"])


class TestDarkMode(unittest.TestCase):
    def test_palettes_consistent(self):
        self.assertEqual(set(exe_packer.PALETTES["light"]),
                         set(exe_packer.PALETTES["dark"]))
        for pal in exe_packer.PALETTES.values():
            for v in pal.values():
                self.assertTrue(v.startswith("#"), v)

    def test_dark_actually_dark(self):
        dark = exe_packer.PALETTES["dark"]
        light = exe_packer.PALETTES["light"]
        lum = lambda h: int(h[1:3], 16) + int(h[3:5], 16) + int(h[5:7], 16)
        self.assertLess(lum(dark["bg"]), lum(light["bg"]))
        self.assertGreater(lum(dark["fg"]), lum(dark["bg"]))

    def test_config_roundtrip(self):
        cfg = exe_packer._config_path()
        backup = cfg.read_bytes() if cfg.is_file() else None
        try:
            exe_packer._save_prefs(True, "en")
            p = exe_packer._load_prefs()
            self.assertTrue(p["dark"])
            self.assertEqual(p["lang"], "en")
            exe_packer._save_prefs(False, "zh")
            p = exe_packer._load_prefs()
            self.assertFalse(p["dark"])
            self.assertEqual(p["lang"], "zh")
        finally:
            if backup is None:
                cfg.unlink(missing_ok=True)
            else:
                cfg.write_bytes(backup)

    def test_apply_theme_both_modes(self):
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        try:
            app = exe_packer.PackerApp(root)
            for dark in (True, False):
                app.dark_var.set(dark)
                app.apply_theme()
                expected = exe_packer.PALETTES["dark" if dark else "light"]
                self.assertEqual(app.palette, expected)
                self.assertEqual(str(root.cget("bg")), expected["bg"])
                self.assertEqual(str(app.log_text.cget("bg")), expected["log_bg"])
                self.assertEqual(str(app.icon_list.cget("bg")), expected["field"])
            root.update()
        finally:
            root.destroy()


class TestEncoding(unittest.TestCase):
    def test_decode_utf8(self):
        self.assertEqual(core._decode_line("中文".encode("utf-8")), "中文")

    def test_decode_gbk_fallback(self):
        self.assertEqual(core._decode_line("中文".encode("gbk")), "中文")

    def test_decode_mixed_invalid(self):
        self.assertIsInstance(core._decode_line(b"\xff\xfe\x00abc"), str)

    def test_run_build_gbk_child(self):
        lines = []
        cmd = [sys.executable, "-c",
               "import sys; sys.stdout.buffer.write('要求已经满足：中文GBK'.encode('gbk'))"]
        code = core.run_build(cmd, log=lines.append)
        self.assertEqual(code, 0)
        self.assertTrue(any("要求已经满足：中文GBK" in ln for ln in lines), lines)

    def test_run_build_utf8_child(self):
        lines = []
        cmd = [sys.executable, "-c",
               "import sys; sys.stdout.buffer.write('正在安装缺失组件：UTF8'.encode('utf-8'))"]
        code = core.run_build(cmd, log=lines.append)
        self.assertEqual(code, 0)
        self.assertTrue(any("正在安装缺失组件：UTF8" in ln for ln in lines), lines)

    def test_install_log_literal_clean(self):
        lines = []
        core.install_packages([], log=lines.append)
        self.assertEqual(lines, [])

    def test_fix_mojibake_repairs(self):
        bad = "要求已经满足: pillow".encode("utf-8").decode("gbk")
        self.assertNotEqual(bad, "要求已经满足: pillow")
        self.assertEqual(core.fix_mojibake(bad), "要求已经满足: pillow")

    def test_fix_mojibake_keeps_normal(self):
        for s in ("正在安装缺失组件", "Requirement already satisfied", "中文English123"):
            self.assertEqual(core.fix_mojibake(s), s)


class TestI18nAndRunMode(unittest.TestCase):
    def test_string_tables_parity(self):
        zh, en = exe_packer.STRINGS["zh"], exe_packer.STRINGS["en"]
        self.assertEqual(set(zh), set(en))
        for k in zh:
            if k != "env_names":
                self.assertTrue(en[k], k)
        self.assertEqual(set(zh["env_names"]), set(en["env_names"]))

    def test_tr_fallback_and_format(self):
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        try:
            app = exe_packer.PackerApp(root)
            app.lang = "en"
            self.assertEqual(app.tr("build"), "Start building")
            self.assertIn("2/3", app.tr("batch_summary", ok=2, n=3))
            self.assertEqual(app.tr("不存在的键"), "不存在的键")
        finally:
            root.destroy()

    def test_apply_lang_switches_widgets(self):
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        try:
            app = exe_packer.PackerApp(root)
            app.lang = "en"
            app.apply_lang()
            self.assertEqual(str(app.build_btn.cget("text")), "Start building")
            self.assertEqual(root.title(), "Python → EXE Packer")
            app.lang = "zh"
            app.apply_lang()
            self.assertEqual(str(app.build_btn.cget("text")), "开始打包")
        finally:
            root.destroy()

    def test_run_mode_default_foreground(self):
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        try:
            app = exe_packer.PackerApp(root)
            self.assertFalse(app.windowed_var.get())
            self.assertEqual(app.run_combo.current(), 0)
            app.run_combo.current(1)
            app._run_mode_changed()
            self.assertTrue(app.windowed_var.get())
            app.run_combo.current(0)
            app._run_mode_changed()
            self.assertFalse(app.windowed_var.get())
        finally:
            root.destroy()

    def test_foreground_command_has_no_windowed(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            s = Path(d) / "a.py"
            s.write_text("print(1)", encoding="utf-8")
            cmd = core.build_command(s, windowed=False)
            self.assertNotIn("--windowed", cmd)
            cmd = core.build_command(s, windowed=True)
            self.assertIn("--windowed", cmd)


class TestBatchAndSingleIcon(unittest.TestCase):
    def test_parse_scripts(self):
        self.assertEqual(exe_packer.parse_scripts(" a.py ; b.py ;"), ["a.py", "b.py"])
        self.assertEqual(exe_packer.parse_scripts("  "), [])

    def test_browse_script_multi_join(self):
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        old = filedialog.askopenfilenames
        filedialog.askopenfilenames = lambda **kw: ("C:/x/a.py", "C:/x/b.py")
        try:
            app = exe_packer.PackerApp(root)
            app.browse_script()
            self.assertEqual(app.script_var.get(), "C:/x/a.py; C:/x/b.py")
        finally:
            filedialog.askopenfilenames = old
            root.destroy()

    def test_icon_single_only(self):
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        old = filedialog.askopenfilename
        filedialog.askopenfilename = lambda **kw: "C:/x/i.png"
        try:
            app = exe_packer.PackerApp(root)
            self.assertTrue(app.choose_images())
            self.assertEqual(len(app.selected_images), 1)
            self.assertEqual(app.icon_list.size(), 1)
        finally:
            filedialog.askopenfilename = old
            root.destroy()

    def test_onefile_and_merge_controls_removed(self):
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        try:
            app = exe_packer.PackerApp(root)
            self.assertFalse(hasattr(app, "onefile_var"))
            self.assertFalse(hasattr(app, "merge_var"))
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main(verbosity=2)
