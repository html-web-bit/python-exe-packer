# -*- coding: utf-8 -*-
"""
GUI 端到端流程测试（真实打包，仅将系统对话框替换为预置答案）：
  点击“开始打包” -> 环境自检 -> 询问是否用图标(答“是”)
  -> 资源管理器多选对话框(返回2张PNG) -> 合成ICO -> PyInstaller 打包 -> 成功提示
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


def fake_askopenfilenames(**kw):
    dialogs.append(("file_dialog", kw.get("title", "")))
    return tuple(str(p) for p in IMG_PATHS)  # 一次多选两张图片


def fake_showinfo(title, msg, **kw):
    dialogs.append(("info", msg))


def fake_showerror(title, msg, **kw):
    dialogs.append(("error", msg))


def main():
    global IMG_PATHS
    tmp = Path(tempfile.mkdtemp(prefix="GUI流程 测试 "))
    script = tmp / "示例.py"
    script.write_text("print('GUI_FLOW_OK')\n", encoding="utf-8")
    IMG_PATHS = []
    for i, color in enumerate([(200, 40, 40, 255), (40, 90, 200, 255)]):
        p = tmp / f"图{i}.png"
        img = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
        ImageDraw.Draw(img).ellipse((10, 10, 190, 190), fill=color)
        img.save(p)
        IMG_PATHS.append(p)

    messagebox.askyesnocancel = fake_askyesnocancel
    messagebox.showinfo = fake_showinfo
    messagebox.showerror = fake_showerror
    filedialog.askopenfilenames = fake_askopenfilenames

    root = tk.Tk()
    root.withdraw()  # 不弹出真实窗口，静默测试
    app = PackerApp(root)
    app.script_var.set(str(script))
    app.name_var.set("流程测试程序")
    app.dist_var.set(str(tmp / "输出"))
    app.start_build()

    t0 = time.time()
    while app.building and time.time() - t0 < 240:
        root.update()
        time.sleep(0.05)
    for _ in range(20):  # 收尾消息
        root.update()
        time.sleep(0.05)
    log_dump = app.log_text.get("1.0", "end")
    root.destroy()
    if any(k == "error" for k, _ in dialogs):
        print("—— 打包日志 ——\n" + log_dump)

    kinds = [k for k, _ in dialogs]
    assert "ask_icon" in kinds, "未触发图标询问"
    assert "file_dialog" in kinds, "未触发资源管理器多选对话框"
    assert "error" not in kinds, f"出现错误弹窗：{dialogs}"
    assert any(k == "info" and "打包成功" in m for k, m in dialogs), f"无成功提示：{dialogs}"
    exe = tmp / "输出" / "流程测试程序.exe"
    assert exe.is_file(), "EXE 未生成"
    ico = tmp / "输出" / "_icon_cache" / "流程测试程序.ico"
    assert ico.is_file(), "合成 ICO 未生成"
    with Image.open(ico) as im:
        assert im.format == "ICO" and len(im.info["sizes"]) >= 2, "ICO 尺寸不足"
    import subprocess
    r = subprocess.run([str(exe)], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", timeout=90,
                       creationflags=0x08000000)
    assert "GUI_FLOW_OK" in r.stdout, f"EXE 运行输出异常：{r.stdout}"

    print("GUI 端到端流程测试全部通过 ✔")
    print(f"  对话框序列：{kinds}")
    print(f"  生成 EXE：{exe}（{exe.stat().st_size // 1024} KB）")
    print(f"  合成 ICO 尺寸：{sorted(Image.open(ico).info['sizes'])}")
    print(f"  耗时 {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
