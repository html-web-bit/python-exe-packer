# -*- coding: utf-8 -*-
"""
EXE 打包工具 —— 核心逻辑模块（与界面完全解耦，便于自动化测试）

提供：
  check_environment()   环境自检（Python / pip / tkinter / Pillow / PyInstaller）
  install_packages()    一键安装缺失组件
  make_ico()            图片转 ICO（支持多张图片合成多尺寸图标）
  build_command()       生成 PyInstaller 打包命令
  run_build()           执行打包并实时回传日志
"""
from __future__ import annotations

import importlib.metadata
import importlib.util
import os
import queue as _queue
import shutil
import subprocess
import sys
import threading
from pathlib import Path

# 支持的图片扩展名（除 ico 外均可自动转换为 ico）
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp"}
ICO_EXT = ".ico"
ALL_ICON_EXTS = IMAGE_EXTS | {ICO_EXT}

# 生成的 ICO 内含的标准尺寸（覆盖任务栏/桌面/大图标/资源管理器等场景）
DEFAULT_ICO_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48),
                     (64, 64), (128, 128), (256, 256)]

IS_WINDOWS = os.name == "nt"
IS_FROZEN = bool(getattr(sys, "frozen", False))
_CREATE_NO_WINDOW = 0x08000000 if IS_WINDOWS else 0


def app_base_dir() -> Path:
    """程序所在目录（冻结成 EXE 时为 EXE 所在目录）"""
    if IS_FROZEN:
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent


# ---------------------------------------------------------------- 打包用 Python
_PY_CACHE: dict[str, str | None] = {}


def _python_works(cand: str) -> bool:
    try:
        r = subprocess.run([cand, "-c", "print('ok')"], capture_output=True,
                           text=True, timeout=15, creationflags=_CREATE_NO_WINDOW)
        return r.returncode == 0 and "ok" in r.stdout
    except Exception:  # noqa: BLE001
        return False


def find_build_python() -> str | None:
    """
    寻找可用于打包的外部 Python（工具被打包成 EXE 后必须借助外部解释器）。
    优先级：环境变量 PACKER_PYTHON > EXE 旁的 venv > py 启动器 > PATH > 常见安装目录。
    """
    if "PACKER_PYTHON" in os.environ:
        cand = os.environ["PACKER_PYTHON"]
        if Path(cand).is_file() and _python_works(cand):
            return cand
        return None
    if "path" in _PY_CACHE:
        return _PY_CACHE["path"]
    result: str | None = None
    cands: list[str] = []
    venv_py = app_base_dir() / "venv" / "Scripts" / "python.exe"
    if venv_py.is_file():
        cands.append(str(venv_py))
    # py 启动器
    try:
        r = subprocess.run(["py", "-3", "-c", "import sys;print(sys.executable)"],
                           capture_output=True, text=True, timeout=15,
                           creationflags=_CREATE_NO_WINDOW)
        if r.returncode == 0 and r.stdout.strip():
            cands.append(r.stdout.strip().splitlines()[-1])
    except Exception:  # noqa: BLE001
        pass
    # PATH 中的 python
    try:
        r = subprocess.run(["where.exe", "python"], capture_output=True,
                           text=True, timeout=15, creationflags=_CREATE_NO_WINDOW)
        if r.returncode == 0:
            cands += [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]
    except Exception:  # noqa: BLE001
        pass
    # 常见安装位置
    for root in (Path(os.environ.get("ProgramFiles", r"C:\Program Files")),
                 Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Python"):
        if root.is_dir():
            cands += [str(p / "python.exe") for p in sorted(root.glob("Python3*"),
                                                            reverse=True)]
    for cand in cands:
        if not Path(cand).is_file():
            continue
        if IS_FROZEN and Path(cand).resolve() == Path(sys.executable).resolve():
            continue
        if _python_works(cand):
            result = cand
            break
    _PY_CACHE["path"] = result
    return result


def get_build_python() -> str | None:
    """当前用于执行 pip / PyInstaller 的解释器"""
    if not IS_FROZEN:
        return sys.executable
    return find_build_python()


_PROBE = (
    "import sys,json,importlib.util,importlib.metadata\n"
    "def ver(p):\n"
    "    try: return importlib.metadata.version(p)\n"
    "    except Exception: return '已安装'\n"
    "items=[]\n"
    "v=sys.version_info\n"
    "items.append({'name':'Python ≥ 3.8','ok':v>=(3,8),'detail':f'{v.major}.{v.minor}.{v.micro}（{sys.executable}）','package':None})\n"
    "hp=importlib.util.find_spec('pip') is not None\n"
    "items.append({'name':'pip','ok':hp,'detail':ver('pip') if hp else '未安装','package':None})\n"
    "ht=importlib.util.find_spec('tkinter') is not None\n"
    "td='未安装'\n"
    "if ht:\n"
    "    try:\n"
    "        import tkinter; td=f'Tk {tkinter.TkVersion}'\n"
    "    except Exception as e: ht=False; td=f'导入失败：{e}'\n"
    "items.append({'name':'tkinter（图形界面）','ok':ht,'detail':td,'package':None})\n"
    "for label,mod,pkg in (('Pillow（图片转 ICO）','PIL','pillow'),('PyInstaller（打包引擎）','PyInstaller','PyInstaller')):\n"
    "    ok=importlib.util.find_spec(mod) is not None\n"
    "    items.append({'name':label,'ok':ok,'detail':ver(pkg) if ok else '未安装','package':pkg.lower()})\n"
    "print('PACKER_ENV_JSON:'+json.dumps(items,ensure_ascii=False))\n"
)


# ---------------------------------------------------------------- 环境自检
def check_environment(python: str | None = None) -> list[dict]:
    """
    返回各组件状态列表：name / ok / detail / package(可 pip 安装的包名或 None)。
    python 为 None 时自动选择：源码运行用当前解释器；EXE 运行用外部 Python。
    """
    python = python or get_build_python()
    if python is None:
        return [{"name": "打包用 Python", "ok": False,
                 "detail": "未找到可用的外部 Python（打包 EXE 必需），请安装 Python 3.8+ 或在本程序旁放置 venv",
                 "package": None}]
    if not IS_FROZEN and Path(python).resolve() == Path(sys.executable).resolve():
        return _check_env_inprocess()
    return _check_env_external(python)


def _check_env_external(python: str) -> list[dict]:
    try:
        r = subprocess.run([python, "-c", _PROBE], capture_output=True, timeout=60,
                           env=dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8"),
                           creationflags=_CREATE_NO_WINDOW)
        for ln in _decode_line(r.stdout).splitlines():
            if ln.startswith("PACKER_ENV_JSON:"):
                import json
                return json.loads(ln[len("PACKER_ENV_JSON:"):])
        return [{"name": "打包用 Python", "ok": False,
                 "detail": f"环境探测失败：{_decode_line(r.stderr).strip()[:200] or '无输出'}",
                 "package": None}]
    except Exception as e:  # noqa: BLE001
        return [{"name": "打包用 Python", "ok": False,
                 "detail": f"环境探测异常：{e}", "package": None}]


def _check_env_inprocess() -> list[dict]:
    """返回各组件状态列表：name / ok / detail / package(可 pip 安装的包名或 None)"""
    items: list[dict] = []

    v = sys.version_info
    items.append({
        "name": "Python ≥ 3.8",
        "ok": v >= (3, 8),
        "detail": f"{v.major}.{v.minor}.{v.micro}（{sys.executable}）",
        "package": None,
    })

    has_pip = importlib.util.find_spec("pip") is not None
    pip_ver = ""
    if has_pip:
        try:
            pip_ver = importlib.metadata.version("pip")
        except Exception:
            pass
    items.append({"name": "pip", "ok": has_pip,
                  "detail": pip_ver or "未安装", "package": None})

    has_tk = importlib.util.find_spec("tkinter") is not None
    tk_detail = "未安装"
    if has_tk:
        try:
            import tkinter
            tk_detail = f"Tk {tkinter.TkVersion}"
        except Exception as e:  # noqa: BLE001
            has_tk, tk_detail = False, f"导入失败：{e}"
    items.append({"name": "tkinter（图形界面）", "ok": has_tk,
                  "detail": tk_detail, "package": None})

    for label, module, pkg in (
        ("Pillow（图片转 ICO）", "PIL", "pillow"),
        ("PyInstaller（打包引擎）", "PyInstaller", "pyinstaller"),
    ):
        ok = importlib.util.find_spec(module) is not None
        detail = "未安装"
        if ok:
            try:
                detail = importlib.metadata.version(pkg)
            except Exception:  # noqa: BLE001
                detail = "已安装"
        items.append({"name": label, "ok": ok, "detail": detail, "package": pkg})

    return items


def missing_installable(items: list[dict]) -> list[str]:
    """从自检结果中提取可通过 pip 安装的缺失包名"""
    return [it["package"] for it in items if not it["ok"] and it["package"]]


def blocking_problems(items: list[dict]) -> list[str]:
    """无法自动修复、会阻止打包的问题描述"""
    problems = []
    for it in items:
        if not it["ok"] and not it["package"]:
            problems.append(f"{it['name']} 不可用：{it['detail']}")
    # tkinter 缺失只影响本工具界面，不影响命令行打包，但界面已在运行则必然存在
    return [p for p in problems if "tkinter" not in p]


def _decode_line(raw: bytes) -> str:
    """子进程输出解码：优先 UTF-8，失败回退 GBK（中文 Windows 控制台码页），再回退 latin-1。
    避免 pip / PyInstaller 在不同码页下输出中文时出现乱码。"""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        try:
            return raw.decode("gbk")
        except UnicodeDecodeError:
            return raw.decode("latin-1")


def fix_mojibake(s: str) -> str:
    """修复“UTF-8 被按 GBK 误读”型乱码；正常文本原样返回。"""
    try:
        return s.encode("gbk").decode("utf-8")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return s


def _stream_lines(proc, log):
    assert proc.stdout is not None
    for raw in proc.stdout:
        log(_decode_line(raw).rstrip())
    proc.wait()


def install_packages(packages: list[str], log=print, python: str | None = None) -> bool:
    """用打包用解释器的 pip 安装缺失组件，实时输出日志，返回是否成功"""
    if not packages:
        return True
    python = python or get_build_python()
    if python is None:
        log("未找到可用的 Python，无法安装组件")
        return False
    cmd = [python, "-m", "pip", "install", *packages,
           "--disable-pip-version-check"]
    log("正在安装缺失组件：" + " ".join(packages))
    log("$ " + " ".join(cmd))
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    proc = subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        env=env, creationflags=_CREATE_NO_WINDOW,
    )
    _stream_lines(proc, log)
    ok = proc.returncode == 0
    log("组件安装" + ("成功 ✔" if ok else "失败 ✘，请检查网络后重试"))
    return ok


# ---------------------------------------------------------------- 脚本校验
def validate_script(path: str | Path) -> Path:
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"脚本不存在：{p}")
    if p.suffix.lower() != ".py":
        raise ValueError(f"只能打包 .py 文件：{p.name}")
    return p


# ---------------------------------------------------------------- 图标转换
def _open_rgba(path: Path):
    from PIL import Image
    with Image.open(path) as img:
        img.load()
        return img.convert("RGBA")


def _to_square_256(img):
    """等比缩放到 256 内并居中放到 256x256 透明画布（小图放大、大图缩小）。
    Windows 图标硬性要求方形尺寸，非方形图片必须先放入方形画布，
    否则生成的 ICO 含 256x144 等非方形尺寸，打包报错或图标不显示。"""
    from PIL import Image
    scale = 256 / max(img.size)
    w = max(1, round(img.width * scale))
    h = max(1, round(img.height * scale))
    img = img.resize((w, h), Image.LANCZOS)
    canvas = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    canvas.paste(img, ((256 - w) // 2, (256 - h) // 2), img)
    return canvas


def make_ico(image_paths: list[str | Path], out_path: str | Path,
             sizes: list[tuple[int, int]] | None = None) -> Path:
    """
    将图片转为多尺寸方形 ICO：
      * 单个真 .ico 且最大尺寸 ≥64 → 原样复制；
      * 假 .ico（实为图片改名）/ 小尺寸 .ico → 按图片重新生成全套尺寸；
      * 单张图片   → 等比放入方形透明画布，生成 16~256 全套方形尺寸；
      * 多张图片   → 按顺序把每张图缩放到一个标准尺寸，合成一个多尺寸 ICO
                    （图片数超过尺寸数时循环使用尺寸）。
    返回生成的 ico 路径。所有异常统一抛 ValueError / FileNotFoundError。
    """
    if not image_paths:
        raise ValueError("未选择任何图片")
    paths = [Path(p) for p in image_paths]
    for p in paths:
        if not p.is_file():
            raise FileNotFoundError(f"图片不存在：{p}")
        if p.suffix.lower() not in ALL_ICON_EXTS:
            raise ValueError(f"不支持的图片格式：{p.name}")

    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    sizes = sizes or DEFAULT_ICO_SIZES

    try:
        from PIL import Image  # noqa: F401
    except ImportError as e:
        raise RuntimeError("缺少 Pillow，无法转换图片，请先安装：pip install pillow") from e

    if len(paths) == 1 and paths[0].suffix.lower() == ICO_EXT:
        try:
            with Image.open(paths[0]) as im:
                im.load()
                is_ico = im.format == "ICO"
                biggest = max((w for w, h in im.info.get("sizes", [(im.width, im.height)])),
                              default=0)
        except Exception as e:  # noqa: BLE001
            raise ValueError(f"图标文件损坏或不是图片：{e}") from e
        if is_ico and biggest >= 64:
            shutil.copyfile(paths[0], out)
            return out
        # 假 ICO（可当图片打开）或尺寸过小 → 落到下方统一转换补齐

    try:
        if len(paths) == 1:
            img = _to_square_256(_open_rgba(paths[0]))
            img.save(out, format="ICO", sizes=sizes)
        else:
            frames = []
            for i, p in enumerate(paths):
                target = sizes[i % len(sizes)]
                img = _open_rgba(p)
                frames.append(img.resize(target, Image.LANCZOS))
            # Pillow 以首图为基准过滤尺寸，必须让最大的图作为主图
            frames.sort(key=lambda f: f.size[0], reverse=True)
            frames[0].save(out, format="ICO",
                           sizes=[f.size for f in frames],
                           append_images=frames[1:])
    except (ValueError, FileNotFoundError):
        raise
    except Exception as e:  # noqa: BLE001  损坏的图片等
        raise ValueError(f"图片转换失败：{e}") from e

    # 自检：确保产物是合法 ICO 且全部为方形尺寸
    from PIL import Image
    with Image.open(out) as check:
        if check.format != "ICO":
            raise ValueError("生成的文件不是合法 ICO")
        if any(w != h for w, h in check.info.get("sizes", [])):
            raise ValueError("生成的 ICO 含非方形尺寸，Windows 无法使用")
    return out


def refresh_icon_cache() -> None:
    """通知 Windows 刷新图标缓存（EXE 图标已嵌入但资源管理器仍显示旧图标时）"""
    if not IS_WINDOWS:
        return
    try:
        from ctypes import windll
        # SHCNE_ASSOCCHANGED=0x08000000, SHCNF_IDLIST=0
        windll.shell32.SHChangeNotify(0x08000000, 0, None, None)
    except Exception:  # noqa: BLE001
        pass


# ---------------------------------------------------------------- 打包命令
def build_command(script: str | Path, *, onefile: bool = True,
                  windowed: bool = False, icon: str | Path | None = None,
                  name: str | None = None, distpath: str | Path | None = None,
                  workpath: str | Path | None = None, clean: bool = True,
                  python: str | None = None, uac_admin: bool = False,
                  version_file: str | Path | None = None,
                  add_data: list[tuple[str, str]] | None = None,
                  hidden_imports: list[str] | None = None,
                  excludes: list[str] | None = None,
                  upx_dir: str | Path | None = None,
                  noupx: bool = False) -> list[str]:
    """生成 PyInstaller 命令。
    uac_admin=True 时加入 --uac-admin：EXE 清单写入 requireAdministrator，
    双击启动时弹 UAC 提权。其余高级参数供专业版使用。"""
    p = validate_script(script)
    python = python or get_build_python()
    if python is None:
        raise RuntimeError("未找到可用的 Python，无法打包")
    cmd = [python, "-m", "PyInstaller", "--noconfirm"]
    if clean:
        cmd.append("--clean")
    cmd.append("--onefile" if onefile else "--onedir")
    if windowed:
        cmd.append("--windowed")
    if uac_admin:
        cmd.append("--uac-admin")
    if icon:
        icon = Path(icon)
        if not icon.is_file():
            raise FileNotFoundError(f"图标不存在：{icon}")
        if icon.suffix.lower() != ICO_EXT:
            raise ValueError("打包图标必须是 .ico（请先用图片转换）")
        cmd += ["--icon", str(icon)]
    if version_file:
        vf = Path(version_file)
        if not vf.is_file():
            raise FileNotFoundError(f"版本信息文件不存在：{vf}")
        cmd += ["--version-file", str(vf)]
    for src, dest in (add_data or []):
        if not Path(src).exists():
            raise FileNotFoundError(f"附加数据不存在：{src}")
        cmd += ["--add-data", f"{src}{os.pathsep}{dest}"]
    for mod in (hidden_imports or []):
        if mod.strip():
            cmd += ["--hidden-import", mod.strip()]
    for mod in (excludes or []):
        if mod.strip():
            cmd += ["--exclude-module", mod.strip()]
    if noupx:
        cmd.append("--noupx")
    elif upx_dir:
        cmd += ["--upx-dir", str(upx_dir)]
    if name:
        cmd += ["--name", name]
    if distpath:
        cmd += ["--distpath", str(distpath)]
    if workpath:
        cmd += ["--workpath", str(workpath)]
    cmd.append(str(p))
    return cmd


# ---------------------------------------------------------------- 停止打包
CANCEL_RETURNCODE = -15  # run_build 被取消时的返回码


def kill_process_tree(pid: int) -> None:
    """终止进程及其全部子进程（PyInstaller 会派生子进程）"""
    try:
        if IS_WINDOWS:
            subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                           capture_output=True, timeout=15,
                           creationflags=_CREATE_NO_WINDOW)
        else:
            import signal
            os.kill(pid, signal.SIGKILL)
    except Exception:  # noqa: BLE001
        pass


def run_build(cmd: list[str], log=print, cwd: str | Path | None = None,
              cancel_event: threading.Event | None = None) -> int:
    """执行打包命令，实时回传日志行，返回进程退出码（0 为成功）。
    cancel_event 被置位时终止整个进程树并返回 CANCEL_RETURNCODE。"""
    log("$ " + " ".join(cmd))
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    proc = subprocess.Popen(
        cmd, cwd=str(cwd) if cwd else None,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        env=env, creationflags=_CREATE_NO_WINDOW,
    )
    q: _queue.Queue = _queue.Queue()

    def _reader():
        assert proc.stdout is not None
        for raw in proc.stdout:
            q.put(raw)
        q.put(None)

    th = threading.Thread(target=_reader, daemon=True)
    th.start()
    while True:
        if cancel_event is not None and cancel_event.is_set():
            kill_process_tree(proc.pid)
            try:
                proc.wait(timeout=10)
            except Exception:  # noqa: BLE001
                pass
            if proc.stdout:
                proc.stdout.close()
            return CANCEL_RETURNCODE
        try:
            item = q.get(timeout=0.2)
        except _queue.Empty:
            continue
        if item is None:
            break
        log(_decode_line(item).rstrip())
    proc.wait()
    th.join(timeout=2)
    if proc.stdout:
        proc.stdout.close()
    return proc.returncode


# ---------------------------------------------------------------- 名称清洗
_INVALID_NAME_CHARS = set('\\/:*?"<>|')


def sanitize_exe_name(name: str, fallback: str = "app") -> str:
    """去除 Windows 文件名非法字符与控制字符；空结果回退 fallback"""
    cleaned = "".join("_" if (c in _INVALID_NAME_CHARS or ord(c) < 32) else c
                      for c in name)
    cleaned = cleaned.strip().strip(".").strip()
    return cleaned or fallback


def dedupe_names(names: list[str]) -> list[str]:
    """同名（忽略大小写）自动追加 _2/_3… 后缀，避免批量打包互相覆盖"""
    seen: dict[str, int] = {}
    out: list[str] = []
    for n in names:
        key = n.lower()
        if key in seen:
            seen[key] += 1
            out.append(f"{n}_{seen[key]}")
        else:
            seen[key] = 1
            out.append(n)
    return out


# ---------------------------------------------------------------- 版本信息
def _version_tuple(version: str) -> tuple[int, int, int, int]:
    parts: list[int] = []
    for seg in str(version).split("."):
        digits = "".join(ch for ch in seg if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    parts = (parts + [0, 0, 0, 0])[:4]
    return tuple(parts)  # type: ignore[return-value]


def _esc(s: str) -> str:
    return str(s).replace("\\", "\\\\").replace("'", "\\'")


def write_version_file(out_path: str | Path, *, company: str = "",
                       product: str = "", version: str = "1.0.0.0",
                       copyright: str = "", description: str = "") -> Path:
    """生成 PyInstaller --version-file 所需的版本资源文本（中文 0804 / Unicode）"""
    vt = _version_tuple(version)
    vstr = ".".join(str(x) for x in vt)
    product = product or "app"
    text = (
        "VSVersionInfo(\n"
        "  ffi=FixedFileInfo(\n"
        f"    filevers={vt},\n"
        f"    prodvers={vt},\n"
        "    mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0,\n"
        "    date=(0, 0)),\n"
        "  kids=[\n"
        "    StringFileInfo([StringTable('080404b0', [\n"
        f"      StringStruct('CompanyName', '{_esc(company)}'),\n"
        f"      StringStruct('FileDescription', '{_esc(description or product)}'),\n"
        f"      StringStruct('FileVersion', '{vstr}'),\n"
        f"      StringStruct('InternalName', '{_esc(product)}'),\n"
        f"      StringStruct('LegalCopyright', '{_esc(copyright)}'),\n"
        f"      StringStruct('OriginalFilename', '{_esc(product)}.exe'),\n"
        f"      StringStruct('ProductName', '{_esc(product)}'),\n"
        f"      StringStruct('ProductVersion', '{vstr}')])]),\n"
        "    VarFileInfo([VarStruct('Translation', [2052, 1200])])\n"
        "  ]\n"
        ")\n"
    )
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    return out


# ---------------------------------------------------------------- 依赖分析
def analyze_imports(script: str | Path) -> dict:
    """静态分析脚本 import：返回 imports / stdlib / third_party / dynamic / syntax_error。
    dynamic=True 表示存在 __import__ / importlib.import_module 动态导入，
    打包时可能需要手动补充隐藏导入。"""
    import ast
    p = validate_script(script)
    result: dict = {"imports": [], "stdlib": [], "third_party": [],
                    "dynamic": False, "syntax_error": None}
    try:
        tree = ast.parse(p.read_text(encoding="utf-8", errors="replace"))
    except SyntaxError as e:
        result["syntax_error"] = f"第 {e.lineno} 行：{e.msg}"
        return result
    mods: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                mods.add(node.module.split(".")[0])
        elif isinstance(node, ast.Call):
            f = node.func
            if isinstance(f, ast.Name) and f.id == "__import__":
                result["dynamic"] = True
            elif isinstance(f, ast.Attribute) and f.attr in ("import_module", "__import__"):
                result["dynamic"] = True
    stdlib = set(getattr(sys, "stdlib_module_names", ()))
    result["imports"] = sorted(mods)
    result["stdlib"] = sorted(m for m in mods if m in stdlib)
    result["third_party"] = sorted(m for m in mods if m not in stdlib)
    return result


# ---------------------------------------------------------------- 打包预检
def preflight_check(scripts: list[str | Path], dist: str | Path,
                    icon: str | Path | None = None,
                    names: list[str] | None = None) -> list[dict]:
    """打包前预检：脚本存在/语法、输出目录可写、图标合法、重名提示。
    返回 [{name, ok, detail}]，ok=False 为阻断问题。"""
    import ast
    items: list[dict] = []
    for s in scripts:
        p = Path(s)
        label = f"脚本 {p.name}"
        if not p.is_file():
            items.append({"name": label, "ok": False, "detail": f"文件不存在：{p}"})
            continue
        if p.suffix.lower() not in (".py", ".pyw"):
            items.append({"name": label, "ok": False, "detail": "不是 .py/.pyw 文件"})
            continue
        try:
            ast.parse(p.read_text(encoding="utf-8", errors="replace"))
            items.append({"name": label, "ok": True, "detail": "存在，语法检查通过"})
        except SyntaxError as e:
            items.append({"name": label, "ok": False,
                          "detail": f"语法错误 第 {e.lineno} 行：{e.msg}"})
    d = Path(dist)
    try:
        d.mkdir(parents=True, exist_ok=True)
        probe = d / "_preflight_probe.tmp"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        items.append({"name": "输出目录", "ok": True, "detail": f"可写：{d}"})
    except Exception as e:  # noqa: BLE001
        items.append({"name": "输出目录", "ok": False, "detail": f"不可写：{e}"})
    if icon:
        ip = Path(icon)
        try:
            if not ip.is_file():
                raise FileNotFoundError(str(ip))
            if ip.suffix.lower() == ICO_EXT:
                from PIL import Image
                with Image.open(ip) as img:
                    img.load()
            elif ip.suffix.lower() in IMAGE_EXTS:
                from PIL import Image
                with Image.open(ip) as img:
                    img.load()
            else:
                raise ValueError(f"不支持的图标格式：{ip.suffix}")
            items.append({"name": "图标", "ok": True, "detail": str(ip)})
        except Exception as e:  # noqa: BLE001
            items.append({"name": "图标", "ok": False, "detail": f"图标无效：{e}"})
    if names:
        lowered = [n.lower() for n in names]
        dups = sorted({n for n in lowered if lowered.count(n) > 1})
        if dups:
            items.append({"name": "EXE 名称", "ok": True,
                          "detail": "存在重名，将自动加后缀区分：" + "、".join(dups)})
    return items


# ---------------------------------------------------------------- UPX
def find_upx() -> str | None:
    """查找 UPX 可执行文件：PATH 或程序旁 upx 目录；找不到返回 None"""
    found = shutil.which("upx")
    if found:
        return found
    cand = app_base_dir() / "upx" / ("upx.exe" if IS_WINDOWS else "upx")
    if cand.is_file():
        return str(cand)
    return None
