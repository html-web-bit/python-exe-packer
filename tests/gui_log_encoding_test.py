# -*- coding: utf-8 -*-
"""GUI 日志显示验证：GBK / UTF-8 子进程输出进入日志控件后均无乱码"""
import sys
import time
import tkinter as tk
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import exe_packer
import packer_core as core

root = tk.Tk()
root.withdraw()
app = exe_packer.PackerApp(root)

core.run_build([sys.executable, "-c",
                "import sys; sys.stdout.buffer.write('要求已经满足：中文GBK显示测试'.encode('gbk'))"],
               log=app._log_async)
core.run_build([sys.executable, "-c",
                "import sys; sys.stdout.buffer.write('正在安装缺失组件：UTF8显示测试'.encode('utf-8'))"],
               log=app._log_async)
t0 = time.time()
while time.time() - t0 < 3:
    root.update()
    time.sleep(0.05)
txt = app.log_text.get("1.0", "end")
root.destroy()
assert "要求已经满足：中文GBK显示测试" in txt, txt
assert "正在安装缺失组件：UTF8显示测试" in txt, txt
print("GUI 日志显示 GBK / UTF-8 子进程输出：均无乱码 ✔")
