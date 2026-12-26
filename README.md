# Python → EXE Packer | Python 打包 EXE 工具

A Windows GUI tool that packages Python scripts into standalone EXEs with PyInstaller.
中文 / English 双语界面、深色模式、环境自检、脚本批量多选打包、单张图标套用到全部产物、前台运行打包、
管理员身份运行（UAC）、停止按钮。

> **专业版（Pro）已独立到单独仓库：** <https://github.com/html-web-bit/python-exe-packer-pro>
> 专业版包含标准版全部功能（管理员运行、停止按钮等），另加 12 项进阶功能；本仓库仅保留标准版源码。

## Features | 功能（标准版）
- **Environment check first | 先自检环境**：Python / pip / tkinter / Pillow / PyInstaller，缺失组件一键安装；打包前再次强制自检。
- **Batch scripts | 脚本批量多选**：文件资源管理器一次多选 `.py`（也可只选一个），逐个打包、各生成一个单文件 EXE；不再提供单文件模式开关。
- **One shared icon | 一张图标套用全部**：图标只选一张 `.ico/.png/.jpg/.jpeg/.bmp/.gif/.webp`，自动转 16–256 多尺寸 ICO，统一套用到本次全部被打包程序；实时预览。
- **Foreground by default | 默认前台运行**：打包出的 EXE 默认带控制台窗口前台运行；仅 GUI 程序才选“后台（无窗口）”。
- **Run as administrator | 管理员身份运行**：勾选后 EXE 内嵌 `requireAdministrator` 清单（PyInstaller `--uac-admin`），双击启动弹 UAC 提权；默认关闭，批量时套用到全部脚本。
- **Stop button | 停止按钮**：打包中可随时停止，终止整个 PyInstaller 进程树，剩余脚本跳过，已完成产物保留。
- **Bilingual + dark mode | 双语 + 深色**：中文 / English 即时切换，深/浅主题，偏好持久化，首次跟随系统。
- **Robust logging | 日志防乱码**：UTF-8 优先、GBK 自动回退解码，另加乱码逆向修复兜底。
- **Tested | 经过全面测试**：80 项单元测试 + 真实打包集成测试（PE 子系统 / UAC 清单 / 版本资源校验）+ 标准版与专业版 GUI 端到端流程（含真实停止）+ 深浅色/中英截图 + EXE 形态自测（`--cli-test`）。

## Pro edition | 专业版（exe_packer_pro.py）
包含标准版全部功能（含管理员运行与停止按钮），另加 12 项：
1. 批量打包报告 `build_report.txt`（路径 / 大小 / 耗时 / 成败 / 图标 / 设置）
2. 失败重试（只重打失败项）+ 日志导出
3. EXE 名称非法字符清洗与重名自动去重（`_2/_3` 后缀）
4. 按脚本分子目录输出（`dist/名称/名称.exe`）
5. 记住上次选择（脚本 / 目录 / 运行方式 / 管理员 / 高级选项，`packer_pro_config.json`）
6. 拖拽添加脚本 / 图标（tkinterdnd2，缺失时自动降级为按钮选择）
7. 打包前预检（脚本存在与语法 / 输出目录可写 / 图标合法 / 重名提示，阻断问题直接拦截）
8. 版本信息（公司 / 产品 / 版本 / 版权 / 描述 → EXE 资源，资源管理器“属性→详细信息”可见）
9. 依赖分析预览（第三方导入清单 + `__import__`/`import_module` 动态导入警告）
10. 附加数据 `--add-data`（每行 `源路径=目标目录`）/ 隐藏导入 / 排除模块
11. 可选 UPX 压缩（默认关闭；需 `upx.exe` 在 PATH 或程序旁 `upx/` 目录；有杀毒误报风险）
12. 打包后自动打开输出目录 / 运行首个 EXE（管理员 EXE 会自然弹 UAC）

## Run | 运行
```bat
:: 方式一：双击启动器（首次自动建 venv 装依赖）
启动工具.bat
:: 方式二：直接运行源码
venv\Scripts\python.exe exe_packer.py       :: 标准版
venv\Scripts\python.exe exe_packer_pro.py   :: 专业版
```
成品 EXE（`Python打包EXE工具.exe` / `Python打包EXE工具专业版.exe`）不入库，用以下命令构建：
```bat
venv\Scripts\python.exe -m PyInstaller --noconfirm --onefile --windowed ^
  --icon assets\python_terminal.ico --add-data "assets\python_terminal.ico;assets" ^
  --name Python打包EXE工具 --distpath . --workpath build_tool --specpath build_tool exe_packer.py

venv\Scripts\python.exe -m PyInstaller --noconfirm --onefile --windowed ^
  --collect-all tkinterdnd2 ^
  --icon assets\python_terminal.ico --add-data "assets\python_terminal.ico;assets" ^
  --name Python打包EXE工具专业版 --distpath . --workpath build_tool_pro --specpath build_tool_pro exe_packer_pro.py
```
EXE 版运行时自动寻找外部 Python（优先旁置 venv → py 启动器 → PATH → 常见安装目录）。

## Test | 测试
```bat
venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
venv\Scripts\python.exe tests\integration_test.py
venv\Scripts\python.exe tests\gui_flow_test.py
venv\Scripts\python.exe tests\gui_flow_pro_test.py
venv\Scripts\python.exe tests\gui_log_encoding_test.py
pwsh -NoProfile -File tests\gui_smoke_test.ps1 -Theme dark -Lang en -Out shot.png -Target exe
pwsh -NoProfile -File tests\gui_smoke_test.ps1 -Edition pro -Theme dark -Lang en -Out pro.png -Target exe
Python打包EXE工具.exe --cli-test         :: 结果见 %TEMP%\packer_cli_test.log
Python打包EXE工具专业版.exe --cli-test   :: 结果见 %TEMP%\packer_pro_cli_test.log
```

## Layout | 目录
| 文件 | 说明 |
|---|---|
| `exe_packer.py` | 标准版 GUI（i18n / 主题 / 批量打包 / UAC / 停止） |
| `exe_packer_pro.py` | 专业版 GUI（继承标准版 + 12 项进阶功能） |
| `packer_core.py` | 核心逻辑：环境自检、图片转 ICO、打包命令（UAC/版本/数据/UPX）、可取消执行、名称清洗、预检、依赖分析 |
| `启动工具.bat` | 双击启动器 |
| `assets/python_terminal.ico` | 从 python.exe 提取的 7 尺寸 Python 终端图标 |
| `tools/extract_python_icon.ps1` | 图标再生脚本（二进制资产不入库时用它重建 assets） |
| `tests/` | 单元 / 集成 / GUI 流程（标准+专业）/ 编码 / 截图冒烟测试与证据 |
| `使用说明.md` / `测试报告.md` | 中文使用说明与六轮测试报告 |

Requires Windows + Python 3.8+ (build venv uses 3.14). MIT-style personal project.