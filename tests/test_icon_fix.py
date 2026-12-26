# -*- coding: utf-8 -*-
"""图标 bug 修复回归测试：假 ICO / 非方形图片 / 小尺寸 ICO / 损坏文件 / 真 ICO 保留"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import packer_core as core  # noqa: E402
from PIL import Image  # noqa: E402

FULL = set(core.DEFAULT_ICO_SIZES)


def _sizes(path):
    with Image.open(path) as im:
        assert im.format == "ICO", f"不是 ICO：{im.format}"
        return set(im.info.get("sizes", []))


class TestIconFix(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="图标修复测试 "))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def _img(self, name, size, mode="RGB"):
        p = self.tmp / name
        Image.new(mode, size, (120, 60, 200) if mode == "RGB" else 3).save(p)
        return p

    def test_fake_ico_converted(self):
        """假 ICO（PNG 改名）应被识别并转换为真 ICO，而不是原样复制"""
        fake = self.tmp / "fake.ico"
        Image.new("RGB", (80, 80), (1, 2, 3)).save(fake, format="PNG")
        out = core.make_ico([fake], self.tmp / "out.ico")
        sizes = _sizes(out)
        self.assertIn((256, 256), sizes)
        self.assertTrue(all(w == h for w, h in sizes))

    def test_nonsquare_wide(self):
        """宽幅非方形图片 → 全部方形尺寸（原 bug：256x144 等非方形）"""
        p = self._img("wide.png", (400, 100))
        sizes = _sizes(core.make_ico([p], self.tmp / "w.ico"))
        self.assertEqual(sizes, FULL)

    def test_nonsquare_large_jpg(self):
        p = self._img("big.jpg", (1920, 1080))
        sizes = _sizes(core.make_ico([p], self.tmp / "b.ico"))
        self.assertEqual(sizes, FULL)

    def test_small_image_upscaled(self):
        p = self._img("small.png", (20, 20))
        sizes = _sizes(core.make_ico([p], self.tmp / "s.ico"))
        self.assertEqual(sizes, FULL)

    def test_tiny_ico_regenerated(self):
        """只含 16x16 的真 ICO → 自动补齐全套尺寸"""
        tiny = self.tmp / "tiny.ico"
        Image.new("RGB", (16, 16), (7, 7, 7)).save(tiny, format="ICO", sizes=[(16, 16)])
        sizes = _sizes(core.make_ico([tiny], self.tmp / "t.ico"))
        self.assertIn((256, 256), sizes)
        self.assertTrue(all(w == h for w, h in sizes))

    def test_good_ico_preserved(self):
        """真·多尺寸 ICO 原样保留（字节一致）"""
        good = self.tmp / "good.ico"
        Image.new("RGB", (300, 300), (5, 5, 5)).save(
            good, format="ICO", sizes=core.DEFAULT_ICO_SIZES)
        out = core.make_ico([good], self.tmp / "g.ico")
        self.assertEqual(good.read_bytes(), out.read_bytes())

    def test_corrupt_ico_raises(self):
        bad = self.tmp / "bad.ico"
        bad.write_bytes(b"\x00\x01garbage-not-image\xff" * 10)
        with self.assertRaises(ValueError):
            core.make_ico([bad], self.tmp / "x.ico")

    def test_corrupt_png_raises(self):
        bad = self.tmp / "bad.png"
        bad.write_bytes(b"not a png at all")
        with self.assertRaises(ValueError):
            core.make_ico([bad], self.tmp / "x.ico")

    def test_uppercase_ext(self):
        p = self.tmp / "UP.PNG"
        Image.new("RGB", (70, 70), (1, 2, 3)).save(p)
        self.assertEqual(_sizes(core.make_ico([p], self.tmp / "u.ico")), FULL)

    def test_palette_and_la_modes(self):
        for name, mode, size in (("p.gif", "P", (80, 80)), ("la.png", "LA", (60, 60))):
            p = self.tmp / name
            Image.new(mode, size, 3 if mode == "P" else (128, 200)).save(p)
            self.assertEqual(_sizes(core.make_ico([p], self.tmp / (name + ".ico"))), FULL)

    def test_chinese_space_path(self):
        d = self.tmp / "目录 带空格"
        d.mkdir()
        p = d / "图 片.png"
        Image.new("RGB", (90, 90), (9, 9, 9)).save(p)
        self.assertEqual(_sizes(core.make_ico([p], d / "输出 图.ico")), FULL)

    def test_refresh_icon_cache_no_crash(self):
        core.refresh_icon_cache()  # 不应抛异常


if __name__ == "__main__":
    unittest.main(verbosity=2)