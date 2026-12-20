# -*- coding: utf-8 -*-
"""packer_core 单元测试：python -m unittest discover -s tests -v"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import packer_core as core  # noqa: E402
from PIL import Image  # noqa: E402


def make_image(path: Path, size=(100, 100), color=(200, 30, 30, 255)):
    Image.new("RGBA", size, color).save(path)
    return path


class TestEnv(unittest.TestCase):
    def test_env_items_complete(self):
        items = core.check_environment()
        names = " ".join(i["name"] for i in items)
        for key in ("Python", "pip", "tkinter", "Pillow", "PyInstaller"):
            self.assertIn(key, names)
        for it in items:
            self.assertIsInstance(it["ok"], bool)
            self.assertTrue(it["detail"])

    def test_python_ok(self):
        self.assertTrue(core.check_environment()[0]["ok"])

    def test_missing_filter(self):
        fake = [{"name": "x", "ok": False, "detail": "", "package": "pillow"},
                {"name": "y", "ok": True, "detail": "", "package": "pyinstaller"},
                {"name": "z", "ok": False, "detail": "", "package": None}]
        self.assertEqual(core.missing_installable(fake), ["pillow"])
        self.assertEqual(len(core.blocking_problems(fake)), 1)


class TestScriptValidation(unittest.TestCase):
    def test_missing_file(self):
        with self.assertRaises(FileNotFoundError):
            core.validate_script("Z:/不存在的目录/no.py")

    def test_wrong_suffix(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.txt"
            p.write_text("x", encoding="utf-8")
            with self.assertRaises(ValueError):
                core.validate_script(p)

    def test_valid(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "a.py"
            p.write_text("print(1)", encoding="utf-8")
            self.assertEqual(core.validate_script(p), p)


class TestBuildCommand(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="打包 测试 ")  # 含空格+中文
        self.script = Path(self.tmp.name) / "示例 程序.py"
        self.script.write_text("print('hi')", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_default_flags(self):
        cmd = core.build_command(self.script)
        self.assertIn("--onefile", cmd)
        self.assertIn("--noconfirm", cmd)
        self.assertIn("--clean", cmd)
        self.assertNotIn("--windowed", cmd)
        self.assertEqual(cmd[-1], str(self.script))
        self.assertEqual(cmd[:3], [sys.executable, "-m", "PyInstaller"])

    def test_all_options(self):
        ico = Path(self.tmp.name) / "i.ico"
        make_image(Path(self.tmp.name) / "i.png")
        core.make_ico([Path(self.tmp.name) / "i.png"], ico)
        cmd = core.build_command(self.script, onefile=False, windowed=True,
                                 icon=ico, name="我的程序",
                                 distpath=Path(self.tmp.name) / "out",
                                 workpath=Path(self.tmp.name) / "tmp",
                                 clean=False)
        self.assertIn("--onedir", cmd)
        self.assertIn("--windowed", cmd)
        self.assertNotIn("--clean", cmd)
        self.assertEqual(cmd[cmd.index("--icon") + 1], str(ico))
        self.assertEqual(cmd[cmd.index("--name") + 1], "我的程序")

    def test_reject_non_ico_icon(self):
        png = make_image(Path(self.tmp.name) / "x.png")
        with self.assertRaises(ValueError):
            core.build_command(self.script, icon=png)

    def test_reject_missing_icon(self):
        with self.assertRaises(FileNotFoundError):
            core.build_command(self.script, icon=Path(self.tmp.name) / "无.ico")


class TestMakeIco(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def ico_sizes(self, p):
        with Image.open(p) as im:
            self.assertEqual(im.format, "ICO")
            return set(im.info["sizes"])

    def test_single_png_full_sizes(self):
        png = make_image(self.d / "a.png", (300, 300))
        out = core.make_ico([png], self.d / "a.ico")
        self.assertTrue(set(core.DEFAULT_ICO_SIZES) <= self.ico_sizes(out))

    def test_small_image_upscaled(self):
        png = make_image(self.d / "s.png", (8, 8))
        out = core.make_ico([png], self.d / "s.ico")
        self.assertIn((256, 256), self.ico_sizes(out))

    def test_jpg_bmp_gif_webp(self):
        for ext in ("jpg", "bmp", "gif", "webp"):
            p = self.d / f"i.{ext}"
            Image.new("RGBA", (64, 64), (0, 120, 200, 255)).convert(
                "RGB" if ext == "jpg" else "RGBA").save(p)
            out = core.make_ico([p], self.d / f"i_{ext}.ico")
            with Image.open(out) as im:
                self.assertEqual(im.format, "ICO")

    def test_multi_images_merge(self):
        imgs = [make_image(self.d / f"m{i}.png", (50 + i * 10,) * 2,
                           (i * 40, 100, 200, 255)) for i in range(4)]
        out = core.make_ico(imgs, self.d / "merge.ico")
        sizes = self.ico_sizes(out)
        self.assertTrue({(16, 16), (24, 24), (32, 32), (48, 48)} <= sizes)

    def test_ico_passthrough(self):
        src = core.make_ico([make_image(self.d / "p.png")], self.d / "p.ico")
        out = core.make_ico([src], self.d / "copy.ico")
        self.assertEqual(out.read_bytes(), src.read_bytes())

    def test_transparency_preserved(self):
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        p = self.d / "t.png"
        img.save(p)
        out = core.make_ico([p], self.d / "t.ico")
        with Image.open(out) as im:
            im.size = (64, 64)
            self.assertEqual(im.convert("RGBA").getpixel((1, 1))[3], 0)

    def test_empty_list(self):
        with self.assertRaises(ValueError):
            core.make_ico([], self.d / "x.ico")

    def test_missing_image(self):
        with self.assertRaises(FileNotFoundError):
            core.make_ico([self.d / "none.png"], self.d / "x.ico")

    def test_bad_suffix(self):
        p = self.d / "a.txt"
        p.write_text("x", encoding="utf-8")
        with self.assertRaises(ValueError):
            core.make_ico([p], self.d / "x.ico")

    def test_corrupt_image(self):
        p = self.d / "fake.png"
        p.write_text("这不是图片", encoding="utf-8")
        with self.assertRaises(ValueError):
            core.make_ico([p], self.d / "x.ico")

    def test_output_dir_autocreate(self):
        png = make_image(self.d / "a.png")
        out = core.make_ico([png], self.d / "深" / "层" / "a.ico")
        self.assertTrue(out.is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)
