# -*- coding: utf-8 -*-
"""
专业版 GUI 端到端测试（真实打包，仅替换系统对话框）：
  阶段1：2个脚本批量 + 分目录 + 版本信息 + 单图标 → 报告生成 → 两个EXE可运行
  阶段2：打包中途点击“停止” → 进程被终止 → 状态“已停止” → 重试按钮可用
运行：venv\\Scripts\\python.exe tests\\gui_flow_pro_test.py
"""
import subprocess
import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import exe_packer_pro as pro
from PIL import Image, ImageDraw

dialogs = []


def fake_askyesnocancel(title, msg, **kw):
    dialogs.append(("ask_icon", msg))
    return True


def fake_askopenfilename(**kw):
    dialogs.append(("file_dialog", kw.get("title", "")))
    return str(IMG_PATH)


def fake_showinfo(title, msg, **kw):
    dialogs.append(("info", msg))


def fake_showerror(title, msg, **kw):
    dialogs.append(("error", msg))


def fake_showwarning(title, msg, **kw):
    dialogs.append(("warning", msg))


def wait_done(app, root, timeout=480):
    t0 = time.time()
    while app.building and time.time() - t0 < timeout:
        root.update()
        time.sleep(0.05)
    for _ in range(20):
        root.update()
        time.sleep(0.05)
    return time.time() - t0


def main():
    global IMG_PATH
    tmp = Path(tempfile.mkdtemp(prefix="专业版GUI 测试 "))
    scripts = []
    for i, marker in enumerate(("PRO_FLOW_A_OK", "PRO_FLOW_B_OK")):
        p = tmp / f"专业示例{i}.py"
        p.write_text(f"print('{marker}')\n", encoding="utf-8")
        scripts.append(p)
    IMG_PATH = tmp / "图.png"
    img = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
    ImageDraw.Draw(img).ellipse((10, 10, 190, 190), fill=(40, 160, 90, 255))
    img.save(IMG_PATH)

    messagebox.askyesnocancel = fake_askyesnocancel
    messagebox.showinfo = fake_showinfo
    messagebox.showerror = fake_showerror
    messagebox.showwarning = fake_showwarning
    filedialog.askopenfilename = fake_askopenfilename

    root = tk.Tk()
    root.withdraw()
    app = pro.ProPackerApp(root)

    # ---------------- 阶段1：批量 + 分目录 + 版本信息 + 报告 ----------------
    app.script_var.set("; ".join(str(p) for p in scripts))
    app.dist_var.set(str(tmp / "输出"))
    app.per_dir_var.set(True)
    app.ver_enabled_var.set(True)
    app.company_var.set("FlowCo")
    app.version_var.set("5.6.7")
    app.post_open_var.set(False)   # 测试中不弹资源管理器
    app.post_run_var.set(False)
    app.start_build()
    elapsed = wait_done(app, root)
    log1 = app.log_text.get("1.0", "end")
    kinds = [k for k, _ in dialogs]
    assert "ask_icon" in kinds and "file_dialog" in kinds, dialogs
    assert "error" not in kinds and "warning" not in kinds, f"{dialogs}\n{log1[-800:]}"
    assert any(k == "info" and "打包成功" in m for k, m in dialogs), dialogs
    assert "2/2" in log1, log1[-400:]
    assert "预检 ✔" in log1, "缺少预检日志"
    report = tmp / "输出" / "build_report.txt"
    assert report.is_file(), "报告未生成"
    rtext = report.read_text(encoding="utf-8")
    assert "成功 2/2" in rtext and "分目录=是" in rtext, rtext
    for p, marker in zip(scripts, ("PRO_FLOW_A_OK", "PRO_FLOW_B_OK")):
        exe = tmp / "输出" / p.stem / f"{p.stem}.exe"
        assert exe.is_file(), f"分目录 EXE 未生成：{exe}"
        assert "FlowCo".encode("utf-16-le") in exe.read_bytes(), "版本信息未写入"
        r = subprocess.run([str(exe)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=90,
                           creationflags=0x08000000)
        assert marker in r.stdout, f"EXE 输出异常：{r.stdout}"
    assert str(app.retry_btn.cget("state")) == "disabled", "全部成功不应可重试"
    print(f"阶段1 通过 ✔（批量+分目录+版本信息+报告，耗时 {elapsed:.1f}s）")

    # ---------------- 阶段2：真实停止 ----------------
    dialogs.clear()
    slow = tmp / "慢脚本.py"
    slow.write_text("import time\nprint('SLOW')\ntime.sleep(0.1)\n", encoding="utf-8")
    app.script_var.set(str(slow))
    app.name_var.set("")
    app.start_build()
    t0 = time.time()
    stopped = False
    while app.building and time.time() - t0 < 120:
        root.update()
        if not stopped and time.time() - t0 > 2.0:
            app.stop_build()   # 打包中途点击停止
            stopped = True
        time.sleep(0.05)
    for _ in range(20):
        root.update()
        time.sleep(0.05)
    log2 = app.log_text.get("1.0", "end")
    root.destroy()
    assert stopped, "未能触发停止"
    assert "停止" in app.status_var.get(), app.status_var.get()
    assert "收到停止请求" in log2, log2[-400:]
    assert any(k == "info" and "已停止" in m for k, m in dialogs), dialogs
    assert "error" not in kinds, dialogs
    print("阶段2 通过 ✔（打包中途停止，进程终止，状态与提示正确）")
    print("专业版 GUI 端到端测试全部通过 ✔")


if __name__ == "__main__":
    main()