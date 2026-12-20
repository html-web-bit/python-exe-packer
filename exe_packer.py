# -*- coding: utf-8 -*-
"""
Python 打包 EXE 工具（图形界面版，中/英双语，深色模式）

功能：
  1. 启动即自检环境（Python / pip / tkinter / Pillow / PyInstaller），缺失组件可一键安装；
  2. 打包前再次校验环境，并询问是否使用 ICO 或其他图片作为图标；
  3. 图标选择使用 Windows 文件资源管理器对话框，支持一次多选图片
     （ico/png/jpg/jpeg/bmp/gif/webp），可任选其一，也可把多张图片合成一个多尺寸 ICO；
  4. 运行方式明确可选：前台（显示控制台窗口，默认）/ 后台（无窗口，仅 GUI 程序）；
  5. 中文 / English 界面切换、深色模式，偏好均持久化；
  6. 实时打包日志、成功后一键打开输出目录。

运行：python exe_packer.py
"""
from __future__ import annotations

import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
import json
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

import packer_core as core

ICON_FILETYPES_ZH = [
    ("图标与图片（可多选）", "*.ico *.png *.jpg *.jpeg *.bmp *.gif *.webp"),
    ("ICO 图标", "*.ico"),
    ("图片文件", "*.png *.jpg *.jpeg *.bmp *.gif *.webp"),
    ("所有文件", "*.*"),
]
ICON_FILETYPES_EN = [
    ("Icons & images (multi-select)", "*.ico *.png *.jpg *.jpeg *.bmp *.gif *.webp"),
    ("ICO icon", "*.ico"),
    ("Image files", "*.png *.jpg *.jpeg *.bmp *.gif *.webp"),
    ("All files", "*.*"),
]

STRINGS = {
    "zh": {
        "app_title": "Python 打包 EXE 工具",
        "dark": "深色模式", "lang_label": "语言",
        "env_frame": "① 环境自检", "col_component": "组件", "col_status": "状态", "col_detail": "详情",
        "recheck": "重新检查", "install_missing": "一键安装缺失组件",
        "env_ok": "环境完备，可以打包 ✔", "env_missing": "缺失：", "env_blocked": "存在阻断问题",
        "opt_frame": "② 打包设置", "script": "Python 脚本：", "browse": "浏览…",
        "exe_name": "EXE 名称：", "name_hint": "留空=脚本名", "dist": "输出目录：",
        "onefile": "单文件模式（--onefile）",
        "run_mode": "运行方式：", "run_fg": "前台（显示控制台窗口）", "run_bg": "后台（无窗口）",
        "run_hint": "后台模式无可见窗口，仅适合 GUI 程序",
        "icon_frame": "③ 程序图标（打包时会询问，也可在此提前选择）",
        "choose_icon": "选择图标 / 图片（可多选）…", "clear_icon": "清除图标",
        "merge": "将所选多张图片合成一个多尺寸 ICO",
        "no_preview": "无预览", "no_icon": "未选择图标", "preview_fail": "无法预览",
        "icon_selected": "已选 {n} 张\n{mode}", "mode_merge": "合成多尺寸 ICO", "mode_single": "使用选中这张",
        "build": "开始打包", "open_dist": "打开输出目录",
        "ready": "就绪", "installing": "正在安装组件…", "building": "打包中…",
        "build_ok": "打包成功 ✔", "build_fail": "打包失败 ✘",
        "log_frame": "打包日志",
        "dlg_pick_script": "选择要打包的 Python 脚本", "ft_script": "Python 脚本", "ft_all": "所有文件",
        "dlg_pick_dist": "选择输出目录",
        "dlg_pick_icon": "选择图标图片（按住 Ctrl / Shift 可一次选择多张）",
        "dlg_install_title": "将安装：", "dlg_install_ask": "\n是否继续？",
        "dlg_no_missing": "没有缺失的可安装组件。",
        "dlg_install_done": "组件安装完成 ✔", "dlg_install_fail": "组件安装失败，请查看日志。",
        "dlg_icon_ask": "是否为 EXE 设置图标？\n\n"
                        "“是”＝打开文件资源管理器选择 .ico 或图片\n"
                        "（支持一次多选 png/jpg/bmp/gif/webp，自动转 ICO）\n"
                        "“否”＝不使用图标，直接打包",
        "dlg_no_icon": "未选择图片，将不使用图标继续打包。",
        "dlg_env_block": "环境存在问题，无法打包：\n",
        "dlg_missing_ask": "检测到缺失组件：", "dlg_missing_ask2": "\n是否立即自动安装？",
        "dlg_build_ok": "打包成功！\n输出目录：{dist}\n\n点击“打开输出目录”可在资源管理器中查看。",
        "dlg_build_fail": "打包失败，请查看日志排查。",
        "log_ico_made": "已生成多尺寸图标：", "log_ico_use": "使用现有 ICO：", "log_error": "错误：",
        "env_names": {"tkinter（图形界面）": "tkinter（图形界面）",
                      "Pillow（图片转 ICO）": "Pillow（图片转 ICO）",
                      "PyInstaller（打包引擎）": "PyInstaller（打包引擎）",
                      "打包用 Python": "打包用 Python"},
    },
    "en": {
        "app_title": "Python → EXE Packer",
        "dark": "Dark mode", "lang_label": "Language",
        "env_frame": "① Environment check", "col_component": "Component", "col_status": "Status",
        "col_detail": "Details",
        "recheck": "Re-check", "install_missing": "Install missing components",
        "env_ok": "Environment ready ✔", "env_missing": "Missing: ", "env_blocked": "Blocking problems",
        "opt_frame": "② Build settings", "script": "Python script:", "browse": "Browse…",
        "exe_name": "EXE name:", "name_hint": "blank = script name", "dist": "Output folder:",
        "onefile": "Single file (--onefile)",
        "run_mode": "Run mode:", "run_fg": "Foreground (console window)", "run_bg": "Background (no window)",
        "run_hint": "Background mode has no visible window; GUI apps only",
        "icon_frame": "③ App icon (asked at build time, or pick here in advance)",
        "choose_icon": "Choose icon / images (multi-select)…", "clear_icon": "Clear icon",
        "merge": "Merge selected images into one multi-size ICO",
        "no_preview": "No preview", "no_icon": "No icon selected", "preview_fail": "Cannot preview",
        "icon_selected": "{n} selected\n{mode}", "mode_merge": "merge into multi-size ICO",
        "mode_single": "use the selected one",
        "build": "Start building", "open_dist": "Open output folder",
        "ready": "Ready", "installing": "Installing components…", "building": "Building…",
        "build_ok": "Build succeeded ✔", "build_fail": "Build failed ✘",
        "log_frame": "Build log",
        "dlg_pick_script": "Select the Python script to package", "ft_script": "Python script",
        "ft_all": "All files",
        "dlg_pick_dist": "Select output folder",
        "dlg_pick_icon": "Select icon images (hold Ctrl / Shift to multi-select)",
        "dlg_install_title": "Will install: ", "dlg_install_ask": "\nContinue?",
        "dlg_no_missing": "No missing installable components.",
        "dlg_install_done": "Components installed ✔", "dlg_install_fail": "Install failed, see log.",
        "dlg_icon_ask": "Set an icon for the EXE?\n\n"
                        "Yes = open File Explorer to pick .ico or images\n"
                        "(multi-select png/jpg/bmp/gif/webp, auto-converted to ICO)\n"
                        "No = build without icon",
        "dlg_no_icon": "No image selected; building without icon.",
        "dlg_env_block": "Environment problems, cannot build:\n",
        "dlg_missing_ask": "Missing components: ", "dlg_missing_ask2": "\nInstall them now?",
        "dlg_build_ok": "Build succeeded!\nOutput: {dist}\n\nClick “Open output folder” to view it in Explorer.",
        "dlg_build_fail": "Build failed, check the log.",
        "log_ico_made": "Multi-size icon generated: ", "log_ico_use": "Using existing ICO: ",
        "log_error": "Error: ",
        "env_names": {"tkinter（图形界面）": "tkinter (GUI)",
                      "Pillow（图片转 ICO）": "Pillow (image→ICO)",
                      "PyInstaller（打包引擎）": "PyInstaller (build engine)",
                      "打包用 Python": "Python for building"},
    },
}

PALETTES = {
    "light": {
        "bg": "#f0f0f0", "fg": "#1a1a1a", "field": "#ffffff", "field_fg": "#1a1a1a",
        "log_bg": "#ffffff", "log_fg": "#1a1a1a", "select": "#cde2ff", "select_fg": "#000000",
        "accent": "#0066cc", "ok": "#008000", "err": "#bb0000", "muted": "#666666",
        "border": "#d0d0d0", "btn": "#e8e8e8", "btn_active": "#d8d8d8", "head": "#e6e6e6",
    },
    "dark": {
        "bg": "#1e1f22", "fg": "#e8e8e8", "field": "#2b2d30", "field_fg": "#e8e8e8",
        "log_bg": "#161719", "log_fg": "#d8d8d8", "select": "#35507a", "select_fg": "#ffffff",
        "accent": "#5b9dff", "ok": "#5ec26a", "err": "#ff7b72", "muted": "#9a9a9a",
        "border": "#3c3f41", "btn": "#35373b", "btn_active": "#43464b", "head": "#2b2d30",
    },
}


def _system_dark() -> bool:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == 0
    except Exception:  # noqa: BLE001
        return False


def _system_lang() -> str:
    try:
        from ctypes import windll
        return "zh" if (windll.kernel32.GetUserDefaultUILanguage() & 0xFF) == 0x04 else "en"
    except Exception:  # noqa: BLE001
        return "zh"


def _config_path() -> Path:
    return core.app_base_dir() / "packer_config.json"


def _load_prefs() -> dict:
    try:
        d = json.loads(_config_path().read_text(encoding="utf-8"))
        return {"dark": bool(d.get("dark", _system_dark())),
                "lang": d.get("lang") if d.get("lang") in ("zh", "en") else _system_lang()}
    except Exception:  # noqa: BLE001
        return {"dark": _system_dark(), "lang": _system_lang()}


def _save_prefs(dark: bool, lang: str):
    try:
        _config_path().write_text(json.dumps({"dark": dark, "lang": lang}), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


def _set_window_icon(root: tk.Tk):
    try:
        if core.IS_FROZEN:
            base = Path(getattr(sys, "_MEIPASS", core.app_base_dir()))
        else:
            base = core.app_base_dir()
        p = base / "assets" / "python_terminal.ico"
        if p.is_file():
            root.iconbitmap(str(p))
    except Exception:  # noqa: BLE001
        pass


class PackerApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.geometry("880x780")
        root.minsize(780, 660)

        self.selected_images: list[str] = []
        self.icon_path: Path | None = None
        self.preview_photo = None
        self.msg_queue: queue.Queue = queue.Queue()
        self.building = False
        self.last_dist: Path | None = None
        self.palette = PALETTES["light"]
        prefs = _load_prefs()
        self.lang = prefs["lang"]

        self._build_ui()
        _set_window_icon(root)
        self.dark_var.set(prefs["dark"])
        self.apply_theme()
        self.apply_lang()
        self.root.after(100, self._poll_queue)

        if os.environ.get("PACKER_SELFTEST") == "1":
            self.root.after(1500, self.root.destroy)

    # ------------------------------------------------------------ i18n
    def tr(self, key: str, **kw) -> str:
        s = STRINGS[self.lang].get(key) or STRINGS["zh"].get(key) or key
        return s.format(**kw) if kw else s

    def _toggle_lang(self, _evt=None):
        self.lang = "en" if self.lang_combo.get() == "English" else "zh"
        self.apply_lang()
        _save_prefs(self.dark_var.get(), self.lang)

    def apply_lang(self):
        t = self.tr
        self.lang_combo.set("English" if self.lang == "en" else "中文")
        self.root.title(t("app_title"))
        self.title_label.config(text=t("app_title"))
        self.dark_check.config(text=t("dark"))
        self.lang_label.config(text=t("lang_label"))
        self.env_frame.config(text=t("env_frame"))
        self.env_tree.heading("#0", text=t("col_component"))
        self.env_tree.heading("status", text=t("col_status"))
        self.env_tree.heading("detail", text=t("col_detail"))
        self.recheck_btn.config(text=t("recheck"))
        self.install_btn.config(text=t("install_missing"))
        self.opt_frame.config(text=t("opt_frame"))
        self.script_label.config(text=t("script"))
        self.name_label.config(text=t("exe_name"))
        self.dist_label.config(text=t("dist"))
        self.browse_script_btn.config(text=t("browse"))
        self.browse_dist_btn.config(text=t("browse"))
        self.name_hint.config(text=t("name_hint"))
        self.onefile_check.config(text=t("onefile"))
        self.run_label.config(text=t("run_mode"))
        self.run_combo.config(values=[t("run_fg"), t("run_bg")])
        self.run_combo.current(1 if self.windowed_var.get() else 0)
        self.run_hint.config(text=t("run_hint"))
        self.icon_frame.config(text=t("icon_frame"))
        self.choose_icon_btn.config(text=t("choose_icon"))
        self.clear_icon_btn.config(text=t("clear_icon"))
        self.merge_check.config(text=t("merge"))
        if not self.preview_photo:
            self.preview_label.config(text=t("no_preview"))
        self.build_btn.config(text=t("build"))
        self.open_btn.config(text=t("open_dist"))
        self.log_frame.config(text=t("log_frame"))
        if not self.building:
            self.status_var.set(t("ready"))
        self.refresh_env()
        self.update_preview()

    # ------------------------------------------------------------ 界面
    def _build_ui(self):
        pad = {"padx": 8, "pady": 4}
        main = ttk.Frame(self.root)
        main.pack(fill="both", expand=True, padx=10, pady=8)

        top = ttk.Frame(main)
        top.pack(fill="x", pady=(0, 4))
        self.title_label = ttk.Label(top, font=("Microsoft YaHei UI", 11, "bold"))
        self.title_label.pack(side="left", padx=4)
        self.dark_var = tk.BooleanVar(value=False)
        self.dark_check = ttk.Checkbutton(top, variable=self.dark_var, command=self._toggle_theme)
        self.dark_check.pack(side="right", padx=4)
        self.lang_combo = ttk.Combobox(top, values=["中文", "English"], state="readonly", width=8)
        self.lang_combo.pack(side="right", padx=4)
        self.lang_combo.bind("<<ComboboxSelected>>", self._toggle_lang)
        self.lang_label = ttk.Label(top)
        self.lang_label.pack(side="right")

        self.env_frame = ttk.LabelFrame(main)
        self.env_frame.pack(fill="x", **pad)
        self.env_tree = ttk.Treeview(self.env_frame, columns=("status", "detail"),
                                     show="tree headings", height=5)
        self.env_tree.column("#0", width=220, anchor="w")
        self.env_tree.column("status", width=60, anchor="center")
        self.env_tree.column("detail", width=520, anchor="w")
        self.env_tree.pack(fill="x", padx=6, pady=4)
        env_btns = ttk.Frame(self.env_frame)
        env_btns.pack(fill="x", padx=6, pady=(0, 6))
        self.recheck_btn = ttk.Button(env_btns, command=self.refresh_env)
        self.recheck_btn.pack(side="left")
        self.install_btn = ttk.Button(env_btns, command=self.install_missing)
        self.install_btn.pack(side="left", padx=8)
        self.env_summary = ttk.Label(env_btns, text="")
        self.env_summary.pack(side="left", padx=8)

        self.opt_frame = ttk.LabelFrame(main)
        self.opt_frame.pack(fill="x", **pad)
        self.opt_frame.columnconfigure(1, weight=1)
        self.script_label = ttk.Label(self.opt_frame)
        self.script_label.grid(row=0, column=0, sticky="e", padx=6, pady=4)
        self.script_var = tk.StringVar()
        ttk.Entry(self.opt_frame, textvariable=self.script_var).grid(row=0, column=1, sticky="ew", pady=4)
        self.browse_script_btn = ttk.Button(self.opt_frame, command=self.browse_script)
        self.browse_script_btn.grid(row=0, column=2, padx=6)
        self.name_label = ttk.Label(self.opt_frame)
        self.name_label.grid(row=1, column=0, sticky="e", padx=6, pady=4)
        self.name_var = tk.StringVar()
        ttk.Entry(self.opt_frame, textvariable=self.name_var).grid(row=1, column=1, sticky="ew", pady=4)
        self.name_hint = ttk.Label(self.opt_frame)
        self.name_hint.grid(row=1, column=2, padx=6)
        self.dist_label = ttk.Label(self.opt_frame)
        self.dist_label.grid(row=2, column=0, sticky="e", padx=6, pady=4)
        self.dist_var = tk.StringVar(value=str(core.app_base_dir() / "dist"))
        ttk.Entry(self.opt_frame, textvariable=self.dist_var).grid(row=2, column=1, sticky="ew", pady=4)
        self.browse_dist_btn = ttk.Button(self.opt_frame, command=self.browse_dist)
        self.browse_dist_btn.grid(row=2, column=2, padx=6)

        flags = ttk.Frame(self.opt_frame)
        flags.grid(row=3, column=0, columnspan=3, sticky="w", padx=6, pady=4)
        self.onefile_var = tk.BooleanVar(value=True)
        self.windowed_var = tk.BooleanVar(value=False)  # False = 前台运行（默认）
        self.onefile_check = ttk.Checkbutton(flags, variable=self.onefile_var)
        self.onefile_check.pack(side="left")
        self.run_label = ttk.Label(flags)
        self.run_label.pack(side="left", padx=(16, 4))
        self.run_combo = ttk.Combobox(flags, state="readonly", width=26)
        self.run_combo.pack(side="left")
        self.run_combo.bind("<<ComboboxSelected>>", self._run_mode_changed)
        self.run_hint = ttk.Label(flags, foreground="#888")
        self.run_hint.pack(side="left", padx=8)

        self.icon_frame = ttk.LabelFrame(main)
        self.icon_frame.pack(fill="x", **pad)
        icon_btns = ttk.Frame(self.icon_frame)
        icon_btns.pack(fill="x", padx=6, pady=4)
        self.choose_icon_btn = ttk.Button(icon_btns, command=self.choose_images)
        self.choose_icon_btn.pack(side="left")
        self.clear_icon_btn = ttk.Button(icon_btns, command=self.clear_icon)
        self.clear_icon_btn.pack(side="left", padx=8)
        self.merge_var = tk.BooleanVar(value=False)
        self.merge_check = ttk.Checkbutton(icon_btns, variable=self.merge_var)
        self.merge_check.pack(side="left", padx=8)
        icon_body = ttk.Frame(self.icon_frame)
        icon_body.pack(fill="x", padx=6, pady=(0, 6))
        self.icon_list = tk.Listbox(icon_body, height=4, exportselection=False)
        self.icon_list.pack(side="left", fill="both", expand=True)
        self.icon_list.bind("<<ListboxSelect>>", lambda e: self.update_preview())
        right = ttk.Frame(icon_body)
        right.pack(side="left", padx=8)
        self.preview_label = ttk.Label(right, width=12, anchor="center")
        self.preview_label.pack()
        self.icon_status = ttk.Label(right, foreground="#666", wraplength=150, justify="center")
        self.icon_status.pack(pady=4)

        act = ttk.Frame(main)
        act.pack(fill="x", **pad)
        self.build_btn = ttk.Button(act, command=self.start_build)
        self.build_btn.pack(side="left")
        self.open_btn = ttk.Button(act, command=self.open_dist, state="disabled")
        self.open_btn.pack(side="left", padx=8)
        self.progress = ttk.Progressbar(act, mode="determinate", value=0, length=220)
        self.progress.pack(side="left", padx=8)
        self.status_var = tk.StringVar(value="")
        ttk.Label(act, textvariable=self.status_var).pack(side="left", padx=8)

        self.log_frame = ttk.LabelFrame(main)
        self.log_frame.pack(fill="both", expand=True, **pad)
        self.log_text = ScrolledText(self.log_frame, height=12, state="disabled",
                                     font=("Consolas", 9))
        self.log_text.pack(fill="both", expand=True, padx=6, pady=6)

    def _run_mode_changed(self, _evt=None):
        self.windowed_var.set(self.run_combo.current() == 1)

    # ------------------------------------------------------------ 主题
    def _toggle_theme(self):
        self.apply_theme()
        _save_prefs(self.dark_var.get(), self.lang)

    def apply_theme(self):
        p = PALETTES["dark" if self.dark_var.get() else "light"]
        self.palette = p
        self.root.configure(bg=p["bg"])
        s = ttk.Style()
        s.theme_use("clam")
        s.configure(".", background=p["bg"], foreground=p["fg"],
                    fieldbackground=p["field"], bordercolor=p["border"],
                    lightcolor=p["bg"], darkcolor=p["bg"],
                    troughcolor=p["field"], focuscolor=p["accent"], insertcolor=p["fg"])
        s.configure("TLabel", background=p["bg"], foreground=p["fg"])
        s.configure("TLabelframe", background=p["bg"], bordercolor=p["border"])
        s.configure("TLabelframe.Label", background=p["bg"], foreground=p["fg"])
        s.configure("TButton", background=p["btn"], foreground=p["fg"],
                    bordercolor=p["border"], focuscolor=p["btn"])
        s.map("TButton", background=[("active", p["btn_active"]), ("disabled", p["bg"])],
              foreground=[("disabled", p["muted"])])
        s.configure("TCheckbutton", background=p["bg"], foreground=p["fg"], focuscolor=p["bg"])
        s.map("TCheckbutton", background=[("active", p["bg"])],
              indicatorcolor=[("selected", p["accent"]), ("!selected", p["field"])])
        s.configure("TEntry", fieldbackground=p["field"], foreground=p["field_fg"],
                    insertcolor=p["fg"], bordercolor=p["border"])
        s.configure("TCombobox", fieldbackground=p["field"], foreground=p["field_fg"],
                    background=p["btn"], bordercolor=p["border"], arrowcolor=p["fg"])
        s.map("TCombobox", fieldbackground=[("readonly", p["field"])],
              foreground=[("readonly", p["field_fg"])],
              background=[("active", p["btn_active"])])
        self.root.option_add("*TCombobox*Listbox.background", p["field"])
        self.root.option_add("*TCombobox*Listbox.foreground", p["fg"])
        self.root.option_add("*TCombobox*Listbox.selectBackground", p["select"])
        self.root.option_add("*TCombobox*Listbox.selectForeground", p["select_fg"])
        s.configure("Treeview", background=p["field"], fieldbackground=p["field"],
                    foreground=p["fg"], bordercolor=p["border"])
        s.configure("Treeview.Heading", background=p["head"], foreground=p["fg"],
                    bordercolor=p["border"])
        s.map("Treeview", background=[("selected", p["select"])],
              foreground=[("selected", p["select_fg"])])
        s.map("Treeview.Heading", background=[("active", p["btn_active"])])
        s.configure("TProgressbar", background=p["accent"], troughcolor=p["field"],
                    bordercolor=p["border"])
        s.configure("TScrollbar", background=p["btn"], troughcolor=p["bg"],
                    bordercolor=p["border"], arrowcolor=p["fg"])
        s.map("TScrollbar", background=[("active", p["btn_active"])])
        self.icon_list.configure(bg=p["field"], fg=p["fg"],
                                 selectbackground=p["select"], selectforeground=p["select_fg"],
                                 highlightthickness=1, highlightbackground=p["border"],
                                 highlightcolor=p["accent"], relief="flat")
        self.log_text.configure(bg=p["log_bg"], fg=p["log_fg"], insertbackground=p["fg"],
                                selectbackground=p["select"], selectforeground=p["select_fg"],
                                highlightthickness=0, relief="flat")
        self.preview_label.configure(background=p["bg"], foreground=p["muted"])
        self.icon_status.configure(background=p["bg"], foreground=p["muted"])
        self.run_hint.configure(foreground=p["muted"])
        self.refresh_env()

    # ------------------------------------------------------------ 环境
    def refresh_env(self):
        self.env_tree.delete(*self.env_tree.get_children())
        items = core.check_environment()
        names = self.tr("env_names")
        for it in items:
            self.env_tree.insert("", "end", text=names.get(it["name"], it["name"]),
                                 values=("✔" if it["ok"] else "✘", it["detail"]))
        missing = core.missing_installable(items)
        sep = "、" if self.lang == "zh" else ", "
        if missing:
            self.env_summary.config(text=self.tr("env_missing") + sep.join(missing),
                                    foreground=self.palette["err"])
        elif core.blocking_problems(items):
            self.env_summary.config(text=self.tr("env_blocked"), foreground=self.palette["err"])
        else:
            self.env_summary.config(text=self.tr("env_ok"), foreground=self.palette["ok"])
        return items

    def install_missing(self):
        items = core.check_environment()
        missing = core.missing_installable(items)
        if not missing:
            messagebox.showinfo(self.tr("app_title"), self.tr("dlg_no_missing"))
            return
        if not messagebox.askyesno(self.tr("app_title"),
                                   self.tr("dlg_install_title") + "、".join(missing)
                                   + self.tr("dlg_install_ask")):
            return
        self._set_busy(True, self.tr("installing"))

        def worker():
            ok = core.install_packages(missing, log=self._log_async)
            self.msg_queue.put(("env_done", ok))

        threading.Thread(target=worker, daemon=True).start()

    # ------------------------------------------------------------ 文件选择
    def browse_script(self):
        path = filedialog.askopenfilename(
            parent=self.root, title=self.tr("dlg_pick_script"),
            filetypes=[(self.tr("ft_script"), "*.py *.pyw"), (self.tr("ft_all"), "*.*")])
        if path:
            self.script_var.set(path)
            if not self.name_var.get():
                self.name_var.set(Path(path).stem)

    def browse_dist(self):
        path = filedialog.askdirectory(parent=self.root, title=self.tr("dlg_pick_dist"))
        if path:
            self.dist_var.set(path)

    def choose_images(self) -> bool:
        paths = filedialog.askopenfilenames(
            parent=self.root, title=self.tr("dlg_pick_icon"),
            filetypes=ICON_FILETYPES_ZH if self.lang == "zh" else ICON_FILETYPES_EN)
        if not paths:
            return False
        self.selected_images = list(paths)
        self.icon_path = None
        self.icon_list.delete(0, "end")
        for p in self.selected_images:
            self.icon_list.insert("end", p)
        self.icon_list.selection_set(0)
        if len(self.selected_images) > 1:
            self.merge_var.set(True)
        self.update_preview()
        return True

    def clear_icon(self):
        self.selected_images = []
        self.icon_path = None
        self.merge_var.set(False)
        self.icon_list.delete(0, "end")
        self.preview_photo = None
        self.preview_label.config(image="", text=self.tr("no_preview"))
        self.icon_status.config(text=self.tr("no_icon"))

    def update_preview(self):
        sel = self.icon_list.curselection()
        if not sel:
            if not self.selected_images:
                self.icon_status.config(text=self.tr("no_icon"))
            return
        path = self.selected_images[sel[0]]
        try:
            from PIL import Image, ImageTk
            img = Image.open(path)
            img.thumbnail((72, 72))
            self.preview_photo = ImageTk.PhotoImage(img)
            self.preview_label.config(image=self.preview_photo, text="")
        except Exception:  # noqa: BLE001
            self.preview_label.config(image="", text=self.tr("preview_fail"))
        n = len(self.selected_images)
        mode = self.tr("mode_merge") if (self.merge_var.get() and n > 1) else self.tr("mode_single")
        self.icon_status.config(text=self.tr("icon_selected", n=n, mode=mode))

    def open_dist(self):
        if self.last_dist and self.last_dist.is_dir():
            os.startfile(str(self.last_dist))  # noqa: S606

    # ------------------------------------------------------------ 打包流程
    def start_build(self):
        if self.building:
            return
        script = self.script_var.get().strip()
        try:
            core.validate_script(script)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(self.tr("app_title"), str(e))
            return

        items = self.refresh_env()
        problems = core.blocking_problems(items)
        if problems:
            messagebox.showerror(self.tr("app_title"),
                                 self.tr("dlg_env_block") + "\n".join(problems))
            return
        missing = core.missing_installable(items)
        if missing and not messagebox.askyesno(
                self.tr("app_title"),
                self.tr("dlg_missing_ask") + "、".join(missing) + self.tr("dlg_missing_ask2")):
            return

        use_icon = bool(self.selected_images)
        if not use_icon:
            ans = messagebox.askyesnocancel(self.tr("app_title"), self.tr("dlg_icon_ask"))
            if ans is None:
                return
            if ans:
                if not self.choose_images():
                    messagebox.showinfo(self.tr("app_title"), self.tr("dlg_no_icon"))
                else:
                    use_icon = True

        dist = Path(self.dist_var.get().strip() or (core.app_base_dir() / "dist"))
        name = self.name_var.get().strip() or Path(script).stem
        merge = self.merge_var.get() and len(self.selected_images) > 1
        sel = self.icon_list.curselection()
        chosen = self.selected_images[sel[0]] if (sel and not merge) else None
        images = list(self.selected_images) if merge else ([chosen] if chosen else [])
        onefile = self.onefile_var.get()
        windowed = self.windowed_var.get()

        self._set_busy(True, self.tr("building"))
        self.log_text.config(state="normal")
        self.log_text.delete("1.0", "end")
        self.log_text.config(state="disabled")

        def worker():
            try:
                if missing and not core.install_packages(missing, log=self._log_async):
                    self.msg_queue.put(("build_done", (1, dist)))
                    return
                icon = None
                if use_icon and images:
                    if len(images) == 1 and Path(images[0]).suffix.lower() == ".ico":
                        icon = Path(images[0])
                        self._log_async(self.tr("log_ico_use") + str(icon))
                    else:
                        icon_dir = dist / "_icon_cache"
                        icon = core.make_ico(images, icon_dir / f"{name}.ico")
                        self._log_async(self.tr("log_ico_made") + str(icon))
                cmd = core.build_command(
                    script, onefile=onefile, windowed=windowed,
                    icon=icon, name=name,
                    distpath=dist, workpath=dist / "_build_tmp")
                code = core.run_build(cmd, log=self._log_async)
                self.msg_queue.put(("build_done", (code, dist)))
            except Exception as e:  # noqa: BLE001
                self._log_async(self.tr("log_error") + str(e))
                self.msg_queue.put(("build_done", (1, dist)))

        threading.Thread(target=worker, daemon=True).start()

    # ------------------------------------------------------------ 线程安全 UI
    def _log_async(self, line: str):
        self.msg_queue.put(("log", line))

    def _poll_queue(self):
        try:
            while True:
                kind, payload = self.msg_queue.get_nowait()
                if kind == "log":
                    payload = core.fix_mojibake(payload)
                    self.log_text.config(state="normal")
                    self.log_text.insert("end", payload + "\n")
                    self.log_text.see("end")
                    self.log_text.config(state="disabled")
                elif kind == "env_done":
                    self._set_busy(False, self.tr("ready"))
                    self.refresh_env()
                    messagebox.showinfo(self.tr("app_title"),
                                        self.tr("dlg_install_done") if payload
                                        else self.tr("dlg_install_fail"))
                elif kind == "build_done":
                    code, dist = payload
                    self._set_busy(False, self.tr("ready"))
                    self.last_dist = dist
                    if code == 0:
                        self.open_btn.config(state="normal")
                        self.status_var.set(self.tr("build_ok"))
                        messagebox.showinfo(self.tr("app_title"),
                                            self.tr("dlg_build_ok", dist=dist))
                    else:
                        self.status_var.set(self.tr("build_fail"))
                        messagebox.showerror(self.tr("app_title"), self.tr("dlg_build_fail"))
        except queue.Empty:
            pass
        self.root.after(100, self._poll_queue)

    def _set_busy(self, busy: bool, status: str):
        self.building = busy
        self.status_var.set(status)
        self.build_btn.config(state="disabled" if busy else "normal")
        if busy:
            self.progress.config(mode="indeterminate")
            self.progress.start(12)
        else:
            self.progress.stop()
            self.progress.config(mode="determinate", value=0)


def cli_test() -> int:
    """无界面自测：找 Python → 环境自检 →(缺组件自动安装)→ 图片转ICO → 真实打包 → 运行 EXE。
    结果写入 %TEMP%/packer_cli_test.log。"""
    import tempfile
    log_path = Path(tempfile.gettempdir()) / "packer_cli_test.log"
    lines: list[str] = []

    def log(s):
        lines.append(str(s))

    rc = 1
    try:
        py = core.get_build_python()
        log(f"build_python={py}")
        assert py, "未找到打包用 Python"
        items = core.check_environment(py)
        for it in items:
            log(f"env | {it['name']} | ok={it['ok']} | {it['detail']}")
        missing = core.missing_installable(items)
        if missing:
            assert core.install_packages(missing, log=log, python=py), "组件安装失败"
            items = core.check_environment(py)
        assert all(it["ok"] for it in items), "环境不完备"
        tmp = Path(tempfile.mkdtemp(prefix="EXE工具自测 "))
        script = tmp / "sample.py"
        script.write_text("print('FROZEN_TOOL_OK')\n", encoding="utf-8")
        from PIL import Image, ImageDraw
        png = tmp / "icon.png"
        img = Image.new("RGBA", (200, 200), (0, 0, 0, 0))
        ImageDraw.Draw(img).ellipse((10, 10, 190, 190), fill=(40, 120, 220, 255))
        img.save(png)
        ico = core.make_ico([png], tmp / "icon.ico")
        log(f"ico={ico}")
        dist = tmp / "dist"
        cmd = core.build_command(script, onefile=True, icon=ico, name="自测程序",
                                 distpath=dist, workpath=tmp / "build")
        code = core.run_build(cmd, log=log)
        assert code == 0, f"打包失败 code={code}"
        exe = dist / "自测程序.exe"
        assert exe.is_file(), "EXE 未生成"
        r = subprocess.run([str(exe)], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=90,
                           creationflags=core._CREATE_NO_WINDOW)
        assert "FROZEN_TOOL_OK" in r.stdout, f"EXE 输出异常：{r.stdout}"
        log("RESULT=PASS")
        rc = 0
    except Exception as e:  # noqa: BLE001
        log(f"RESULT=FAIL {e}")
    log_path.write_text("\n".join(lines), encoding="utf-8")
    return rc


def main():
    if "--cli-test" in sys.argv:
        sys.exit(cli_test())
    try:
        from ctypes import windll
        windll.shcore.SetProcessDpiAwareness(1)
    except Exception:  # noqa: BLE001
        pass
    root = tk.Tk()
    PackerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
