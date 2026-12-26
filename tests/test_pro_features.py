# -*- coding: utf-8 -*-
"""第六轮新功能测试：管理员运行(UAC) / 停止按钮 / 专业版 12 项功能"""
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import packer_core as core  # noqa: E402
import exe_packer  # noqa: E402
import exe_packer_pro as pro  # noqa: E402


def _mk_script(d, name="a.py", text="print(1)\n"):
    p = Path(d) / name
    p.write_text(text, encoding="utf-8")
    return p


class TestUacAdmin(unittest.TestCase):
    def test_command_flag(self):
        with tempfile.TemporaryDirectory() as d:
            s = _mk_script(d)
            self.assertNotIn("--uac-admin", core.build_command(s))
            self.assertIn("--uac-admin", core.build_command(s, uac_admin=True))

    def test_admin_checkbox_default_off(self):
        import tkinter as tk
        root = tk.Tk(); root.withdraw()
        try:
            app = exe_packer.PackerApp(root)
            self.assertFalse(app.admin_var.get())
            app.lang = "en"; app.apply_lang()
            self.assertIn("administrator", str(app.admin_check.cget("text")))
            app.lang = "zh"; app.apply_lang()
            self.assertIn("管理员", str(app.admin_check.cget("text")))
        finally:
            root.destroy()


class TestStopButton(unittest.TestCase):
    def test_stop_button_states(self):
        import tkinter as tk
        root = tk.Tk(); root.withdraw()
        try:
            app = exe_packer.PackerApp(root)
            self.assertEqual(str(app.stop_btn.cget("state")), "disabled")
            app._set_busy(True, "…")
            self.assertEqual(str(app.stop_btn.cget("state")), "normal")
            app.stop_build()
            self.assertTrue(app.cancel_event.is_set())
            self.assertEqual(str(app.stop_btn.cget("state")), "disabled")
            app._set_busy(False, "…")
            self.assertEqual(str(app.stop_btn.cget("state")), "disabled")
        finally:
            root.destroy()

    def test_stopped_message(self):
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk(); root.withdraw()
        old = messagebox.showinfo
        shown = []
        messagebox.showinfo = lambda t, m, **kw: shown.append(m)
        try:
            app = exe_packer.PackerApp(root)
            app._handle_msg("build_done", (0, 2, Path("."), True))
            self.assertIn("停止", app.status_var.get())
            self.assertTrue(any("0/2" in m for m in shown), shown)
        finally:
            messagebox.showinfo = old
            root.destroy()

    def test_run_build_cancel(self):
        ev = threading.Event()
        lines = []
        cmd = [sys.executable, "-c",
               "import time; print('started', flush=True); time.sleep(60)"]
        timer = threading.Timer(1.0, ev.set)
        timer.start()
        t0 = time.time()
        code = core.run_build(cmd, log=lines.append, cancel_event=ev)
        elapsed = time.time() - t0
        self.assertEqual(code, core.CANCEL_RETURNCODE)
        self.assertLess(elapsed, 15, "取消后应及时返回")
        self.assertTrue(any("started" in ln for ln in lines))

    def test_run_build_no_cancel_unaffected(self):
        lines = []
        code = core.run_build([sys.executable, "-c", "print('ok')"],
                              log=lines.append, cancel_event=threading.Event())
        self.assertEqual(code, 0)
        self.assertTrue(any("ok" in ln for ln in lines))


class TestNameSanitize(unittest.TestCase):
    def test_sanitize(self):
        self.assertEqual(core.sanitize_exe_name('a/b\\c:d*e?f"g<h>i|j'), "a_b_c_d_e_f_g_h_i_j")
        self.assertEqual(core.sanitize_exe_name("  .. "), "app")
        self.assertEqual(core.sanitize_exe_name(""), "app")
        self.assertEqual(core.sanitize_exe_name("正常名称"), "正常名称")

    def test_dedupe(self):
        self.assertEqual(core.dedupe_names(["a", "b", "a", "A"]),
                         ["a", "b", "a_2", "A_3"])
        self.assertEqual(core.dedupe_names([]), [])


class TestVersionFile(unittest.TestCase):
    def test_content(self):
        with tempfile.TemporaryDirectory() as d:
            vf = core.write_version_file(Path(d) / "v.txt", company="TestCo",
                                         product="产品X", version="2.3",
                                         copyright="(c) 2026", description="描述")
            text = vf.read_text(encoding="utf-8")
            for key in ("VSVersionInfo", "StringFileInfo", "VarFileInfo",
                        "TestCo", "产品X", "(c) 2026", "描述"):
                self.assertIn(key, text)
            self.assertIn("filevers=(2, 3, 0, 0)", text)
            self.assertIn("'FileVersion', '2.3.0.0'", text)

    def test_escape_and_bad_version(self):
        with tempfile.TemporaryDirectory() as d:
            vf = core.write_version_file(Path(d) / "v.txt", company="a'b\\c",
                                         version="x.y")
            text = vf.read_text(encoding="utf-8")
            self.assertIn("a\\'b\\\\c", text)
            self.assertIn("filevers=(0, 0, 0, 0)", text)

    def test_command_includes_version_file(self):
        with tempfile.TemporaryDirectory() as d:
            s = _mk_script(d)
            vf = core.write_version_file(Path(d) / "v.txt")
            cmd = core.build_command(s, version_file=vf)
            self.assertIn("--version-file", cmd)
            with self.assertRaises(FileNotFoundError):
                core.build_command(s, version_file=Path(d) / "缺失.txt")


class TestAdvancedCommand(unittest.TestCase):
    def test_add_data_hidden_excludes_upx(self):
        with tempfile.TemporaryDirectory() as d:
            s = _mk_script(d)
            data = Path(d) / "res.txt"
            data.write_text("x", encoding="utf-8")
            cmd = core.build_command(s, add_data=[(str(data), "res")],
                                     hidden_imports=["m1", "m2"],
                                     excludes=["tkinter"], noupx=True)
            i = cmd.index("--add-data")
            self.assertEqual(cmd[i + 1], f"{data};res")
            self.assertEqual(cmd.count("--hidden-import"), 2)
            self.assertIn("--exclude-module", cmd)
            self.assertIn("--noupx", cmd)
            cmd2 = core.build_command(s, upx_dir=r"C:\upx")
            self.assertIn("--upx-dir", cmd2)
            self.assertNotIn("--noupx", cmd2)
            with self.assertRaises(FileNotFoundError):
                core.build_command(s, add_data=[(str(Path(d) / "无.txt"), ".")])

    def test_find_upx_type(self):
        r = core.find_upx()
        self.assertTrue(r is None or isinstance(r, str))


class TestAnalyzeImports(unittest.TestCase):
    def test_static_and_dynamic(self):
        with tempfile.TemporaryDirectory() as d:
            s = _mk_script(d, text=(
                "import os, json\n"
                "import requests\n"
                "from PIL import Image\n"
                "m = __import__('json')\n"))
            r = core.analyze_imports(s)
            self.assertIsNone(r["syntax_error"])
            self.assertIn("os", r["stdlib"])
            self.assertEqual(r["third_party"], ["PIL", "requests"])
            self.assertTrue(r["dynamic"])

    def test_import_module_dynamic(self):
        with tempfile.TemporaryDirectory() as d:
            s = _mk_script(d, text="import importlib\nm=importlib.import_module('x')\n")
            self.assertTrue(core.analyze_imports(s)["dynamic"])

    def test_syntax_error(self):
        with tempfile.TemporaryDirectory() as d:
            s = _mk_script(d, text="def f(:\n")
            r = core.analyze_imports(s)
            self.assertIsNotNone(r["syntax_error"])


class TestPreflight(unittest.TestCase):
    def test_all_ok(self):
        with tempfile.TemporaryDirectory() as d:
            s = _mk_script(d)
            items = core.preflight_check([s], Path(d) / "out")
            self.assertTrue(all(i["ok"] for i in items), items)

    def test_missing_and_syntax(self):
        with tempfile.TemporaryDirectory() as d:
            bad = _mk_script(d, "bad.py", "def f(:\n")
            items = core.preflight_check([Path(d) / "无.py", bad], Path(d) / "out")
            self.assertFalse(items[0]["ok"])
            self.assertFalse(items[1]["ok"])
            self.assertIn("语法", items[1]["detail"])

    def test_dist_not_writable(self):
        with tempfile.TemporaryDirectory() as d:
            s = _mk_script(d)
            blocker = Path(d) / "file.txt"
            blocker.write_text("x", encoding="utf-8")
            items = core.preflight_check([s], blocker)
            self.assertFalse(items[-1]["ok"])

    def test_dup_names_warning(self):
        with tempfile.TemporaryDirectory() as d:
            s = _mk_script(d)
            items = core.preflight_check([s], Path(d) / "out", names=["a", "a"])
            dup = [i for i in items if i["name"] == "EXE 名称"]
            self.assertTrue(dup and dup[0]["ok"] and "重名" in dup[0]["detail"])


class TestProParsers(unittest.TestCase):
    def test_parse_list(self):
        self.assertEqual(pro.parse_list("a, b；c，d; e"), ["a", "b", "c", "d", "e"])
        self.assertEqual(pro.parse_list(""), [])

    def test_parse_add_data(self):
        text = "# 注释\nC:\\data\\a.txt=res\n\nC:\\b = .\n"
        self.assertEqual(pro.parse_add_data(text),
                         [("C:\\data\\a.txt", "res"), ("C:\\b", ".")])
        with self.assertRaises(ValueError):
            pro.parse_add_data("格式错误行\n")

    def test_report(self):
        with tempfile.TemporaryDirectory() as d:
            results = [dict(script="a.py", name="a", exe="a.exe", ok=True,
                            code=0, seconds=2.5, size=2 * 1048576, skipped=False),
                       dict(script="b.py", name="b", exe="", ok=False,
                            code=1, seconds=1.0, size=0, skipped=False)]
            rp = pro.write_build_report(results, dict(dist=d, uac_admin=True), Path(d))
            text = rp.read_text(encoding="utf-8")
            self.assertIn("成功 1/2", text)
            self.assertIn("2.00 MB", text)
            self.assertIn("管理员运行=是", text)
            self.assertIn("失败 ✘", text)


class TestProGui(unittest.TestCase):
    def setUp(self):
        # 隔离本机 packer_pro_config.json，避免历史偏好（如 per_dir=true）
        # 污染“默认值”断言；所有读写都落到临时目录。
        self._cfg_tmp = tempfile.TemporaryDirectory()
        self._cfg_path = Path(self._cfg_tmp.name) / "packer_pro_config.json"
        self._orig_cfg_path = pro.ProPackerApp._pro_config_path
        pro.ProPackerApp._pro_config_path = lambda self: self._cfg_path

    def tearDown(self):
        pro.ProPackerApp._pro_config_path = self._orig_cfg_path
        self._cfg_tmp.cleanup()

    def _app(self, root):
        return pro.ProPackerApp(root)

    def test_widgets_and_defaults(self):
        import tkinter as tk
        root = tk.Tk(); root.withdraw()
        try:
            app = self._app(root)
            for attr in ("admin_check", "stop_btn", "retry_btn", "export_log_btn",
                         "analyze_btn", "preflight_btn", "add_data_text"):
                self.assertTrue(hasattr(app, attr), attr)
            self.assertFalse(app.admin_var.get())
            self.assertFalse(app.per_dir_var.get())
            self.assertFalse(app.upx_var.get())
            self.assertTrue(app.post_open_var.get())
            self.assertFalse(app.post_run_var.get())
            self.assertEqual(str(app.retry_btn.cget("state")), "disabled")
        finally:
            root.destroy()

    def test_pro_strings_parity_and_title(self):
        zh, en = pro.PRO_STRINGS["zh"], pro.PRO_STRINGS["en"]
        self.assertEqual(set(zh), set(en))
        import tkinter as tk
        root = tk.Tk(); root.withdraw()
        try:
            app = self._app(root)
            app.lang = "en"; app.apply_lang()
            self.assertEqual(root.title(), "Python → EXE Packer Pro")
            self.assertEqual(str(app.retry_btn.cget("text")), "Retry failed")
            app.lang = "zh"; app.apply_lang()
            self.assertIn("专业版", root.title())
            self.assertEqual(str(app.retry_btn.cget("text")), "重试失败项")
        finally:
            root.destroy()

    def test_pro_theme(self):
        import tkinter as tk
        root = tk.Tk(); root.withdraw()
        try:
            app = self._app(root)
            for dark in (True, False):
                app.dark_var.set(dark)
                app.apply_theme()
                pal = exe_packer.PALETTES["dark" if dark else "light"]
                self.assertEqual(str(app.add_data_text.cget("bg")), pal["field"])
        finally:
            root.destroy()

    def test_pro_prefs_roundtrip(self):
        import tkinter as tk
        root = tk.Tk(); root.withdraw()
        cfg = core.app_base_dir() / "packer_pro_config.json"
        backup = cfg.read_bytes() if cfg.is_file() else None
        try:
            app = self._app(root)
            app.script_var.set("X:/a.py; X:/b.py")
            app.admin_var.set(True)
            app.per_dir_var.set(True)
            app.company_var.set("记忆公司")
            app.add_data_text.delete("1.0", "end")
            app.add_data_text.insert("1.0", "C:/x=.")
            app._save_pro_prefs()
            app2 = self._app(root)
            self.assertEqual(app2.script_var.get(), "X:/a.py; X:/b.py")
            self.assertTrue(app2.admin_var.get())
            self.assertTrue(app2.per_dir_var.get())
            self.assertEqual(app2.company_var.get(), "记忆公司")
            self.assertIn("C:/x=.", app2.add_data_text.get("1.0", "end"))
        finally:
            if backup is None:
                cfg.unlink(missing_ok=True)
            else:
                cfg.write_bytes(backup)
            root.destroy()

    def test_current_names_sanitized(self):
        import tkinter as tk
        root = tk.Tk(); root.withdraw()
        try:
            app = self._app(root)
            names = app._current_names(["C:/x/a.py", "C:/y/a.py", "C:/z/b?.py"])
            self.assertEqual(names, ["a", "a_2", "b_"])
        finally:
            root.destroy()

    def test_retry_uses_failed_subset(self):
        import tkinter as tk
        root = tk.Tk(); root.withdraw()
        try:
            app = self._app(root)
            app.last_params = dict(scripts=["a.py", "b.py"], names=["a", "b"],
                                   missing=["pillow"])
            app.last_results = [
                dict(script="a.py", name="a", ok=True, skipped=False),
                dict(script="b.py", name="b", ok=False, skipped=False)]
            captured = {}
            app._run_batch = lambda params, clear_log=True: captured.update(
                params=params, clear_log=clear_log)
            app.retry_failed()
            self.assertEqual(captured["params"]["scripts"], ["b.py"])
            self.assertEqual(captured["params"]["names"], ["b"])
            self.assertEqual(captured["params"]["missing"], [])
            self.assertFalse(captured["clear_log"])
        finally:
            root.destroy()

    def test_export_log(self):
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk(); root.withdraw()
        old = filedialog.asksaveasfilename
        try:
            with tempfile.TemporaryDirectory() as d:
                out = Path(d) / "log.txt"
                filedialog.asksaveasfilename = lambda **kw: str(out)
                app = self._app(root)
                app._handle_msg("log", "测试日志行")
                root.update()
                app.export_log()
                self.assertIn("测试日志行", out.read_text(encoding="utf-8"))
        finally:
            filedialog.asksaveasfilename = old
            root.destroy()

    def test_pro_done_enables_retry(self):
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk(); root.withdraw()
        olds = (messagebox.showinfo, messagebox.showerror, messagebox.showwarning)
        messagebox.showinfo = messagebox.showerror = messagebox.showwarning = \
            lambda *a, **kw: None
        try:
            app = self._app(root)
            params = dict(scripts=["a.py", "b.py"], dist=Path("."),
                          post_open=False, post_run=False)
            results = [dict(script="a.py", name="a", exe="a.exe", ok=True,
                            code=0, seconds=1, size=1, skipped=False),
                       dict(script="b.py", name="b", exe="", ok=False,
                            code=1, seconds=1, size=0, skipped=False)]
            app._handle_msg("pro_done", (results, params, False))
            self.assertEqual(str(app.retry_btn.cget("state")), "normal")
            self.assertIn("部分", app.status_var.get())
        finally:
            (messagebox.showinfo, messagebox.showerror, messagebox.showwarning) = olds
            root.destroy()

    def test_drop_handlers(self):
        import tkinter as tk
        root = tk.Tk(); root.withdraw()
        try:
            app = self._app(root)

            class E:
                data = "C:/x/a.py C:/x/b.py C:/x/c.txt"
            app._on_drop_scripts(E())
            self.assertEqual(app.script_var.get(), "C:/x/a.py; C:/x/b.py")

            class E2:
                data = "C:/x/pic.png"
            app._on_drop_icon(E2())
            self.assertEqual(app.selected_images, ["C:/x/pic.png"])
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main(verbosity=2)