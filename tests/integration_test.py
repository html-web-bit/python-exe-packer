# -*- coding: utf-8 -*-
"""
集成测试：真实调用 PyInstaller 打包并运行生成的 EXE。
场景 A：控制台单文件 + PNG 转 ICO 图标（路径含中文与空格）
场景 B：无控制台窗口 + 多张图片合成 ICO + onedir 模式
运行：python tests/integration_test.py
"""
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import packer_core as core
from PIL import Image, ImageDraw

PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(("  ✔ " if cond else "  ✘ ") + name + (f"  [{detail}]" if detail else ""))


def draw_icon(path, size, color):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse((4, 4, size - 4, size - 4), fill=color)
    d.rectangle((size // 4, size // 4, size * 3 // 4, size * 3 // 4),
                fill=(255, 255, 255, 255))
    img.save(path)
    return path


def run_exe(exe, args=(), timeout=90):
    return subprocess.run([str(exe), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout,
                          creationflags=0x08000000)


def main():
    t0 = time.time()
    base = Path(tempfile.mkdtemp(prefix="集成 测试 "))
    print(f"测试目录：{base}")

    # ---------------- 场景 A：onefile + 控制台 + 单图转 ICO ----------------
    print("\n[场景A] 单文件控制台程序 + PNG→ICO 图标（中文/空格路径）")
    proj_a = base / "项目 A"
    proj_a.mkdir()
    script_a = proj_a / "你好 程序.py"
    script_a.write_text(
        "import sys\n"
        "print('MARKER_A_OK')\n"
        "print('frozen=', getattr(sys, 'frozen', False))\n",
        encoding="utf-8")
    png = draw_icon(proj_a / "图标.png", 300, (220, 60, 60, 255))
    ico = core.make_ico([png], proj_a / "图标.ico")
    check("A1 PNG 成功转多尺寸 ICO", ico.is_file())

    dist_a = proj_a / "输出"
    cmd = core.build_command(script_a, onefile=True, windowed=False, icon=ico,
                             name="你好程序", distpath=dist_a,
                             workpath=proj_a / "build")
    logs = []
    code = core.run_build(cmd, log=logs.append, cwd=proj_a)
    check("A2 PyInstaller 打包退出码为 0", code == 0, f"code={code}")
    exe_a = dist_a / "你好程序.exe"
    check("A3 EXE 已生成", exe_a.is_file(),
          f"{exe_a.stat().st_size // 1024} KB" if exe_a.is_file() else "缺失")
    if exe_a.is_file():
        r = run_exe(exe_a)
        check("A4 EXE 可运行且输出正确", "MARKER_A_OK" in r.stdout, r.stdout.strip()[:80])
        check("A5 EXE 以冻结模式运行", "frozen= True" in r.stdout)
        import pefile
        pe = pefile.PE(str(exe_a), fast_load=True)
        check("A6 默认前台：控制台子系统(3)", pe.OPTIONAL_HEADER.Subsystem == 3,
              f"subsystem={pe.OPTIONAL_HEADER.Subsystem}")
        pe.close()

    # ---------------- 场景 B：onedir + windowed + 多图合成 ICO ----------------
    print("\n[场景B] 无窗口 onedir 程序 + 多张图片合成 ICO")
    proj_b = base / "项目 B"
    proj_b.mkdir()
    script_b = proj_b / "gui_app.py"
    script_b.write_text(
        "import sys, pathlib\n"
        "out = pathlib.Path(sys.argv[1])\n"
        "out.write_text('MARKER_B_OK frozen=%s' % getattr(sys, 'frozen', False),\n"
        "                encoding='utf-8')\n",
        encoding="utf-8")
    imgs = [draw_icon(proj_b / f"i{i}.png", 40 + i * 30, (30 * i, 90, 200, 255))
            for i in range(4)]
    ico_b = core.make_ico(imgs, proj_b / "合成.ico")
    check("B1 四张图片合成一个 ICO", ico_b.is_file())

    dist_b = proj_b / "输出"
    cmd = core.build_command(script_b, onefile=False, windowed=True, icon=ico_b,
                             name="窗口程序", distpath=dist_b,
                             workpath=proj_b / "build")
    code = core.run_build(cmd, log=lambda s: None, cwd=proj_b)
    check("B2 onedir+windowed 打包退出码为 0", code == 0, f"code={code}")
    exe_b = dist_b / "窗口程序" / "窗口程序.exe"
    check("B3 onedir EXE 已生成", exe_b.is_file())
    if exe_b.is_file():
        marker = proj_b / "result.txt"
        r = run_exe(exe_b, args=[str(marker)])
        ok = marker.is_file() and "MARKER_B_OK frozen=True" in marker.read_text(encoding="utf-8")
        check("B4 无窗口 EXE 可运行并完成任务", ok)
        import pefile
        pe = pefile.PE(str(exe_b), fast_load=True)
        check("B5 后台选项：GUI 子系统(2)", pe.OPTIONAL_HEADER.Subsystem == 2,
              f"subsystem={pe.OPTIONAL_HEADER.Subsystem}")
        pe.close()

    print(f"\n耗时 {time.time() - t0:.1f}s ｜ 通过 {len(PASS)} 项，失败 {len(FAIL)} 项")
    if FAIL:
        print("失败项：" + ", ".join(FAIL))
        sys.exit(1)
    print("集成测试全部通过 ✔")
    print(f"产物目录（供图标资源检查）：{base}")


if __name__ == "__main__":
    main()
