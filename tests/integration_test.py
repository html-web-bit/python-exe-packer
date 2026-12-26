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


def get_manifest(path):
    """读取 EXE 内嵌 RT_MANIFEST(24) 资源文本"""
    import pefile
    pe = pefile.PE(str(path))
    try:
        if not hasattr(pe, "DIRECTORY_ENTRY_RESOURCE"):
            return ""
        for t in pe.DIRECTORY_ENTRY_RESOURCE.entries:
            if t.id == 24:  # RT_MANIFEST
                for name_e in t.directory.entries:
                    for lang_e in name_e.directory.entries:
                        rva = lang_e.data.struct.OffsetToData
                        size = lang_e.data.struct.Size
                        return pe.get_data(rva, size).decode("utf-8", errors="replace")
        return ""
    finally:
        pe.close()


def get_icon_resources(path):
    """读取 EXE 内嵌 RT_ICON(3) 资源的全部原始字节"""
    import pefile
    pe = pefile.PE(str(path))
    out = []
    try:
        if hasattr(pe, "DIRECTORY_ENTRY_RESOURCE"):
            for t in pe.DIRECTORY_ENTRY_RESOURCE.entries:
                if t.id == 3:  # RT_ICON
                    for name_e in t.directory.entries:
                        for lang_e in name_e.directory.entries:
                            out.append(pe.get_data(lang_e.data.struct.OffsetToData,
                                                   lang_e.data.struct.Size))
        return out
    finally:
        pe.close()


def ico_entries(path):
    """解析 ICO 文件目录，返回各尺寸图像的原始字节"""
    import struct
    data = Path(path).read_bytes()
    count = struct.unpack("<H", data[4:6])[0]
    out = []
    for i in range(count):
        off = 6 + i * 16
        size, offset = struct.unpack("<II", data[off + 8:off + 16])
        out.append(data[offset:offset + size])
    return out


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
        manifest_a = get_manifest(exe_a)
        check("A7 默认不提权：清单为 asInvoker",
              "asInvoker" in manifest_a and "requireAdministrator" not in manifest_a)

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

    # ---------------- 场景 C：--uac-admin 管理员清单 ----------------
    print("\n[场景C] 以管理员身份运行（UAC 提权清单）")
    proj_c = base / "项目 C"
    proj_c.mkdir()
    script_c = proj_c / "admin_app.py"
    script_c.write_text("print('MARKER_C_OK')\n", encoding="utf-8")
    dist_c = proj_c / "输出"
    cmd = core.build_command(script_c, onefile=True, uac_admin=True,
                             name="管理员程序", distpath=dist_c,
                             workpath=proj_c / "build")
    check("C1 命令包含 --uac-admin", "--uac-admin" in cmd)
    code = core.run_build(cmd, log=lambda s: None, cwd=proj_c)
    check("C2 UAC 打包退出码为 0", code == 0, f"code={code}")
    exe_c = dist_c / "管理员程序.exe"
    check("C3 EXE 已生成", exe_c.is_file())
    if exe_c.is_file():
        manifest_c = get_manifest(exe_c)
        check("C4 清单含 requireAdministrator", "requireAdministrator" in manifest_c,
              manifest_c[manifest_c.find("requestedExecutionLevel"):][:120]
              if manifest_c else "无清单")
        # 不运行该 EXE：避免集成测试触发真实 UAC 弹窗

    # ---------------- 场景 D：版本信息 + 附加数据 + 隐藏导入/排除 + noupx ----------------
    print("\n[场景D] 版本信息 + add-data + 隐藏导入/排除模块 + --noupx")
    proj_d = base / "项目 D"
    proj_d.mkdir()
    data_d = proj_d / "资源.txt"
    data_d.write_text("DATA_D_OK", encoding="utf-8")
    script_d = proj_d / "ver_app.py"
    script_d.write_text(
        "import sys, os, json\n"
        "b = getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__)))\n"
        "print('MARKER_D_OK', open(os.path.join(b, '资源.txt'), encoding='utf-8').read().strip())\n",
        encoding="utf-8")
    vf = core.write_version_file(proj_d / "version.txt", company="IntegrTestCo",
                                 product="集成版本程序", version="3.2.1",
                                 copyright="(c) 2026 集成测试", description="集成测试 D")
    dist_d = proj_d / "输出"
    cmd = core.build_command(script_d, onefile=True, icon=None, name="版本程序",
                             distpath=dist_d, workpath=proj_d / "build",
                             version_file=vf, add_data=[(str(data_d), ".")],
                             hidden_imports=["json"], excludes=["unittest"],
                             noupx=True)
    check("D1 命令含版本/数据/隐藏导入/排除/noupx 参数",
          all(x in cmd for x in ("--version-file", "--add-data", "--hidden-import",
                                 "--exclude-module", "--noupx")))
    code = core.run_build(cmd, log=lambda s: None, cwd=proj_d)
    check("D2 高级参数打包退出码为 0", code == 0, f"code={code}")
    exe_d = dist_d / "版本程序.exe"
    check("D3 EXE 已生成", exe_d.is_file())
    if exe_d.is_file():
        blob = exe_d.read_bytes()
        check("D4 版本资源含公司名(UTF-16)", "IntegrTestCo".encode("utf-16-le") in blob)
        check("D5 版本资源含产品版本", "3.2.1.0".encode("utf-16-le") in blob)
        r = run_exe(exe_d)
        check("D6 EXE 运行且读到附加数据", "MARKER_D_OK DATA_D_OK" in r.stdout,
              r.stdout.strip()[:80])

    # ---------------- 场景 E：非方形 JPG 图标真实嵌入 EXE（图标 bug 回归） ----------------
    print("\n[场景E] 非方形 JPG → 方形 ICO → 图标资源真实嵌入 EXE")
    proj_e = base / "项目 E"
    proj_e.mkdir()
    script_e = proj_e / "icon_app.py"
    script_e.write_text("print('MARKER_E_OK')\n", encoding="utf-8")
    wide = proj_e / "宽图.jpg"
    Image.new("RGB", (400, 100), (200, 120, 40)).save(wide)
    ico_e = core.make_ico([wide], proj_e / "宽图.ico")
    sizes_e = sorted(Image.open(ico_e).info["sizes"])
    check("E1 非方形图片生成全套方形 ICO",
          all(w == h for w, h in sizes_e) and (256, 256) in sizes_e, str(sizes_e))
    dist_e = proj_e / "输出"
    cmd = core.build_command(script_e, onefile=True, icon=ico_e, name="图标程序",
                             distpath=dist_e, workpath=proj_e / "build")
    code = core.run_build(cmd, log=lambda s: None, cwd=proj_e)
    check("E2 非方形来源图标打包退出码为 0", code == 0, f"code={code}")
    exe_e = dist_e / "图标程序.exe"
    check("E3 EXE 已生成", exe_e.is_file())
    if exe_e.is_file():
        embedded = get_icon_resources(exe_e)
        ours = ico_entries(ico_e)
        matched = sum(1 for b in ours if b in embedded)
        check("E4 我们的图标字节真实嵌入 EXE（RT_ICON 匹配）", matched >= 3,
              f"匹配 {matched}/{len(ours)} 个尺寸")
        r = run_exe(exe_e)
        check("E5 EXE 可运行", "MARKER_E_OK" in r.stdout, r.stdout.strip()[:60])

    print(f"\n耗时 {time.time() - t0:.1f}s ｜ 通过 {len(PASS)} 项，失败 {len(FAIL)} 项")
    if FAIL:
        print("失败项：" + ", ".join(FAIL))
        sys.exit(1)
    print("集成测试全部通过 ✔")
    print(f"产物目录（供图标资源检查）：{base}")


if __name__ == "__main__":
    main()