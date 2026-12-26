# Python → EXE Packer | Python 打包 EXE 工具

A Windows GUI tool that packages Python scripts into standalone EXEs with PyInstaller.
中文 / English 双语界面、深色模式、环境自检、脚本批量多选打包、单张图标套用到全部产物、前台运行打包。

## Features | 功能
- **Environment check first | 先自检环境**：Python / pip / tkinter / Pillow / PyInstaller，缺失组件一键安装；打包前再次强制自检。
- **Batch scripts | 脚本批量多选**：文件资源管理器一次多选 `.py`（也可只选一个），逐个打包、各生成一个单文件 EXE；不再提供单文件模式开关。
- **One shared icon | 一张图标套用全部**：图标只选一张 `.ico/.png/.jpg/.jpeg/.bmp/.gif/.webp`，自动转 16–256 多尺寸 ICO，统一套用到本次全部被打包程序；实时预览。
- **Foreground by default | 默认前台运行**：打包出的 EXE 默认带控制台窗口前台运行；仅 GUI 程序才选“后台（无窗口）”。
- **Bilingual + dark mode | 双语 + 深色**：中文 / English 即时切换，深/浅主题，偏好持久化，首次跟随系统。
- **Robust logging | 日志防乱码**：UTF-8 优先、GBK 自动回退解码，另加乱码逆向修复兜底。
- **Tested | 经过全面测试**：48 项单元测试 + 真实打包集成测试（含 PE 子系统前台校验）+ 批量 GUI 端到端流程 + 深浅色/中英截图 + EXE 形态自测（`--cli-test`）。

## Run | 运行
```bat
:: 方式一：双击启动器（首次自动建 venv 装依赖）
启动工具.bat
:: 方式二：直接运行源码
venv\Scripts\python.exe exe_packer.py
```
成品 EXE（`Python打包EXE工具.exe`）不入库，用以下命令构建：
```bat
venv\Scripts\python.exe -m PyInstaller --noconfirm --onefile --windowed ^
  --icon assets\python_terminal.ico --add-data "assets\python_terminal.ico;assets" ^
  --name Python打包EXE工具 --distpath . --workpath build_tool --specpath build_tool exe_packer.py
```
EXE 版运行时自动寻找外部 Python（优先旁置 venv → py 启动器 → PATH → 常见安装目录）。

## Test | 测试
```bat
venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
venv\Scripts\python.exe tests\integration_test.py
venv\Scripts\python.exe tests\gui_flow_test.py
venv\Scripts\python.exe tests\gui_log_encoding_test.py
pwsh -NoProfile -File tests\gui_smoke_test.ps1 -Theme dark -Lang en -Out shot.png -Target exe
Python打包EXE工具.exe --cli-test   :: 结果见 %TEMP%\packer_cli_test.log
```

## Layout | 目录
| 文件 | 说明 |
|---|---|
| `exe_packer.py` | GUI 主程序（i18n / 主题 / 打包流程） |
| `packer_core.py` | 核心逻辑：环境自检、外部 Python 探测、图片转 ICO、打包命令、防乱码解码 |
| `启动工具.bat` | 双击启动器 |
| `assets/python_terminal.ico` | 从 python.exe 提取的 7 尺寸 Python 终端图标 |
| `tools/extract_python_icon.ps1` | 图标再生脚本（二进制资产不入库时用它重建 assets） |
| `tests/` | 单元 / 集成 / GUI 流程 / 编码 / 截图冒烟测试与证据 |
| `使用说明.md` / `测试报告.md` | 中文使用说明与五轮测试报告 |

Requires Windows + Python 3.8+ (build venv uses 3.14). MIT-style personal project.
