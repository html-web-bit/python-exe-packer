# -*- coding: utf-8 -*-
"""
GUI 端到端流程测试（真实打包，仅将系统对话框替换为预置答案）：
  预置2个脚本(批量) -> 点击“开始打包” -> 环境自检 -> 询问是否用图标(答“是”)
  -> 资源管理器单选对话框(返回1张PNG) -> 转ICO并套用到全部脚本
  -> PyInstaller 逐个打包 -> 成功提示 -> 两个EXE均可运行
运行：venv\\Scripts\\python.exe tests\\gui_flow_test.py
"""
import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import exe_packer
from exe_packer import PackerApp
from PIL import Image, ImageDraw

dialogs = []


def fake_askyesnocancel(title, msg, **kw):
    dialogs.append(("ask_icon", msg))
    return True  # 用户选择“是，使用图标”


def fake_askopenfilename(**kw):
    dialogs.append(("file_dialog", kw.get("title", "")))
    return str(IMG_PATH)  # 图标只选一张


def fake_showinfo(title, msg, **kw):
    dialogs.append(("info", msg))


def fake_showerror(title, msg, **kw):
    dialogs.append(("error", msg))


def fake_showwarning(title, msg, **kw):
    dialogs.append(("warning", msg))


def main():
    global IMG_PATH
    tmp = Path(tempfile.mkdtemp(prefix="GUI流程 测试 "))
    scripts = []
    for i, marker in enumerate(("GUI_FLOW_A_OK", "GUI_FLOW_B_OK")):
        p = tmp / f"示例{i}.py"
        p.write_text(f"print('{marker}')\n", encoding="utf-8")
        scripts.append(p)
    IMG_PATH = tmp / "图.png"
    img = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
    ImageDraw.Draw(img).ellipse((10, 10, 190, 190), fill=(200, 40, 40, 255))
    img.save(IMG_PATH)

    messagebox.askyesnocancel = fake_askyesnocancel
    messagebox.showinfo = fake_showinfo
    messagebox.showerror = fake_showerror
    messagebox.showwarning = fake_showwarning
    filedialog.askopenfilename = fake_askopenfilename

    root = tk.Tk()
    root.withdraw()  # 不弹出真实窗口，静默测试
    app = PackerApp(root)
    app.script_var.set("; ".join(str(p) for p in scripts))  # 批量：两个脚本
    app.dist_var.set(str(tmp / "输出"))
    app.start_build()

    t0 = time.time()
    while app.building and time.time() - t0 < 480:
        root.update()
        time.sleep(0.05)
    for _ in range(20):  # 收尾消息
        root.update()
        time.sleep(0.05)
    log_dump = app.log_text.get("1.0", "end")
    root.destroy()
    if any(k in ("error", "warning") for k, _ in dialogs):
        print("—— 打包日志 ——\n" + log_dump)

    kinds = [k for k, _ in dialogs]
    assert "ask_icon" in kinds, "未触发图标询问"
    assert "file_dialog" in kinds, "未触发资源管理器图标单选对话框"
    assert "error" not in kinds and "warning" not in kinds, f"出现错误/部分失败弹窗：{dialogs}"
    assert any(k == "info" and "打包成功" in m for k, m in dialogs), f"无成功提示：{dialogs}"
    assert "2/2" in log_dump, f"日志缺少批量结果：{log_dump[-400:]}"
    ico = tmp / "输出" / "_icon_cache" / "shared_icon.ico"
    assert ico.is_file(), "共用 ICO 未生成"
    with Image.open(ico) as im:
        assert im.format == "ICO" and len(im.info["sizes"]) >= 2, "ICO 尺寸不足"
    import subprocess
    for p, marker in zip(scripts, ("GUI_FLOW_A_OK", "GUI_FLOW_B_OK")):
        exe = tmp / "输出" / f"{p.stem}.exe"
        assert exe.is_file(), f"EXE 未生成：{exe}"
        r = subprocess.run([str(exe)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=90,
                           creationflags=0x08000000)
        assert marker in r.stdout, f"EXE 运行输出异常：{r.stdout}"

    print("GUI 端到端批量流程测试全部通过 ✔")
    print(f"  对话框序列：{kinds}")
    print(f"  生成 EXE：{[p.stem + '.exe' for p in scripts]}（共用一张图标）")
    print(f"  共用 ICO 尺寸：{sorted(Image.open(ico).info['sizes'])}")
    print(f"  耗时 {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
