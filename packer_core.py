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
import shutil
import subprocess
import sys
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


def make_ico(image_paths: list[str | Path], out_path: str | Path,
             sizes: list[tuple[int, int]] | None = None) -> Path:
    """
    将图片转为多尺寸 ICO：
      * 单个 .ico  → 原样复制；
      * 单张图片   → 自动生成 16~256 全套尺寸；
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
        shutil.copyfile(paths[0], out)
        return out

    try:
        if len(paths) == 1:
            img = _open_rgba(paths[0])
            # 保证能生成 256 大尺寸：小图先放大
            if max(img.size) < 256:
                img = img.resize((256, 256), Image.LANCZOS)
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

    # 自检：确保产物是合法 ICO
    from PIL import Image
    with Image.open(out) as check:
        if check.format != "ICO":
            raise ValueError("生成的文件不是合法 ICO")
    return out


# ---------------------------------------------------------------- 打包命令
def build_command(script: str | Path, *, onefile: bool = True,
                  windowed: bool = False, icon: str | Path | None = None,
                  name: str | None = None, distpath: str | Path | None = None,
                  workpath: str | Path | None = None, clean: bool = True,
                  python: str | None = None) -> list[str]:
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
    if icon:
        icon = Path(icon)
        if not icon.is_file():
            raise FileNotFoundError(f"图标不存在：{icon}")
        if icon.suffix.lower() != ICO_EXT:
            raise ValueError("打包图标必须是 .ico（请先用图片转换）")
        cmd += ["--icon", str(icon)]
    if name:
        cmd += ["--name", name]
    if distpath:
        cmd += ["--distpath", str(distpath)]
    if workpath:
        cmd += ["--workpath", str(workpath)]
    cmd.append(str(p))
    return cmd


def run_build(cmd: list[str], log=print, cwd: str | Path | None = None) -> int:
    """执行打包命令，实时回传日志行，返回进程退出码（0 为成功）"""
    log("$ " + " ".join(cmd))
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    proc = subprocess.Popen(
        cmd, cwd=str(cwd) if cwd else None,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        env=env, creationflags=_CREATE_NO_WINDOW,
    )
    _stream_lines(proc, log)
    return proc.returncode
