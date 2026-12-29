#!/usr/bin/env python3
"""Desktop front end for the OMSI 2 DDU/BCP installer (Python and Tk only)."""

import json
import os
from pathlib import Path
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.font import nametofont

import install_ddu_bcp


HERE = Path(__file__).resolve().parent
ASSETS = HERE / "assets"
INK, MUTED, BLUE = "#142f4c", "#506782", "#105fbe"
WHITE, SKY, MIST, LINE = "#ffffff", "#eaf5ff", "#f4f8fc", "#cedae6"
FONT = {"win32": "Segoe UI", "darwin": "Helvetica Neue"}.get(sys.platform, "DejaVu Sans")
BODY = (FONT, -15)
BOLD = (FONT, -15, "bold")


def folder(value):
    return Path(value.strip().strip('"')).expanduser().resolve()


def run_cli(args, events):
    """Send log lines, the backup Path and a final exit code to the Tk thread."""
    try:
        code = install_ddu_bcp.main(args, log=lambda line: events.put(line + "\n"),
                                    on_backup=events.put)
    except SystemExit:
        events.put("[ERROR] Invalid installer options. Check the advanced settings.\n")
        code = 1
    except Exception as exc:
        events.put(f"[ERROR] {type(exc).__name__}: {exc}\n")
        code = 1
    events.put(code)


def load_backup(path):
    manifest = json.loads((path / "backup_manifest.json").read_text(encoding="utf-8"))
    bus = Path(manifest["bus_dir"])
    originals, created = manifest["backed_up"], manifest["created"]
    if not bus.is_absolute() or not bus.is_dir() or not isinstance(created, list):
        raise ValueError(bus)
    if not isinstance(originals, dict) or not (originals or created):
        raise ValueError(path)
    for filename in originals.values():
        source = (path / filename).resolve()
        if path not in source.parents or not source.is_file():
            raise ValueError(source)
    for target in [*originals, *created]:
        dest = Path(target)
        resolved = dest.resolve()
        shared = bus.parent / "GX7767Electronics"
        is_image = resolved.suffix.lower() in (".bmp", ".tga", ".png") and any(
            shared / name in resolved.parents for name in ("GX7767_bcpddu", "GX7767_DDUDestination"))
        is_font = resolved.parent.name.lower() == "fonts" and resolved.suffix.lower() in (".bmp", ".oft")
        if not dest.is_absolute() or not (bus in resolved.parents or is_image or is_font):
            raise ValueError(dest)
    return bus, len(originals), len(created)


def setup_style(root):
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=WHITE, foreground=INK, font=BODY)
    style.configure("TButton", padding=(14, 8), font=BOLD, borderwidth=1,
                    background=WHITE, bordercolor=LINE, lightcolor=WHITE, darkcolor=WHITE)
    style.map("TButton", background=[("active", MIST)], bordercolor=[("focus", BLUE), ("active", BLUE)],
              foreground=[("disabled", "#889aae")])
    style.configure("Primary.TButton", foreground=WHITE, background=BLUE, focuscolor=WHITE,
                    bordercolor=BLUE, lightcolor=BLUE, darkcolor=BLUE)
    for key in ("background", "bordercolor", "lightcolor", "darkcolor"):
        style.map("Primary.TButton", **{key: [("disabled", "#91aed0"), ("active", "#084d9d")]})
    style.map("Primary.TButton", foreground=[("disabled", WHITE)])
    for name, color in (("Link", BLUE), ("Quiet", MUTED)):
        name += ".TButton"
        style.configure(name, padding=(3, 5), foreground=color, borderwidth=0, bordercolor=WHITE)
        style.map(name, bordercolor=[("focus", BLUE), ("!focus", WHITE)],
                  foreground=[("disabled", MUTED), ("active", "#084d9d")])
    style.configure("TCheckbutton", padding=4)
    style.map("TCheckbutton", background=[("active", MIST)])
    style.configure("Horizontal.TProgressbar", background=BLUE, troughcolor=MIST, borderwidth=0)
    style.configure("Vertical.TScrollbar", troughcolor=MIST, background=LINE, bordercolor=MIST,
                    lightcolor=LINE, darkcolor=LINE, arrowcolor=MUTED, arrowsize=13)


class Installer(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("OMSI 2  •  DDU / BCP Installer")
        self.configure(bg=WHITE)
        self.protocol("WM_DELETE_WINDOW", self.close)
        setup_style(self)
        self.art = tk.PhotoImage(file=ASSETS / "harbour.png")
        self.logo = tk.PhotoImage(file=ASSETS / "octopus.png")
        self.window_icon = tk.PhotoImage(file=ASSETS / "octopus-icon.png")
        self.iconphoto(True, self.window_icon)
        sprite = tk.PhotoImage(file=ASSETS / "icons.png")
        self.icons = {}
        for x, name in enumerate("folder install restore globe settings copy preview shield log check".split()):
            for y, color in enumerate((MUTED, BLUE, WHITE)):
                img = tk.PhotoImage(width=20, height=20)
                self.tk.call(img, "copy", sprite, "-from", x * 20, y * 20, x * 20 + 20, y * 20 + 20)
                self.icons[name, color] = img

        self.zh = False
        self.restore = False
        self.logs = {}
        self.busy = False
        self.events = queue.Queue()
        self.mod, self.bus, self.backup = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.options = {}
        self.variants = ()
        self.bus.trace_add("write", self.bus_changed)
        self.build()
        self.update_idletasks()
        self.minsize(670, self.winfo_reqheight())
        width = 814
        height = max(self.winfo_reqheight(), min(705, self.winfo_screenheight() - 90))
        self.geometry(f"{width}x{height}+{max(0, (self.winfo_screenwidth()-width)//2)}"
                      f"+{max(0, (self.winfo_screenheight()-height)//2-25)}")

    def t(self, en, zh):
        return zh if self.zh else en

    def button(self, parent, text, command, icon=None, style="TButton", width=None):
        options = {}
        if icon:
            color = {"Primary.TButton": WHITE, "Link.TButton": BLUE}.get(style, MUTED)
            options.update(image=self.icons[icon, color], compound="left")
            text = " " + text
        if width:
            options["width"] = width
        return ttk.Button(parent, text=text, command=command, style=style, **options)

    def build(self):
        t = self.t
        for child in self.winfo_children():
            child.destroy()
        self.controls = []
        banner = tk.Frame(self, height=136, bg=SKY)
        banner.pack(fill="x")
        art = tk.Label(banner, image=self.art, bd=0, bg=SKY)
        banner.bind("<Configure>", lambda e: art.place(x=max(480, e.width - self.art.width())))
        tk.Label(banner, image=self.logo, bd=0, bg=SKY).place(x=30, rely=.5, anchor="w")
        tk.Label(banner, text=t("DDU / BCP Installer", "DDU / BCP 安裝工具"),
                 font=(FONT, -33, "bold"), fg=INK, bg=SKY).place(x=170, y=28)
        tk.Label(banner, text=t("KMB Octopus fare system for OMSI 2", "OMSI 2 九巴八達通收費系統"),
                 font=(FONT, -16), fg="#315777", bg=SKY).place(x=172, y=79)

        tabs = ttk.Frame(self, padding=(28, 7, 28, 0))
        tabs.pack(fill="x")
        for mode, label, icon in ((False, t("Install", "安裝"), "install"),
                                  (True, t("Restore backup", "還原備份"), "restore")):
            tab = ttk.Frame(tabs)
            tab.pack(side="left", padx=(0, 22))
            active = mode == self.restore
            btn = self.button(tab, label, lambda m=mode: self.switch(m), icon,
                              "Link.TButton" if active else "Quiet.TButton")
            btn.pack(ipadx=4, ipady=4)
            self.controls.append(btn)
            tk.Frame(tab, background=BLUE if active else WHITE, height=3).pack(fill="x")
        lang = self.button(tabs, t("繁體中文", "English"), self.language, "globe", "Quiet.TButton")
        lang.pack(side="right", pady=(0, 4))
        self.controls.append(lang)
        tk.Frame(self, bg=LINE, height=1).pack(fill="x")

        form = ttk.Frame(self, padding=(30, 19, 30, 0))
        form.pack(fill="x")
        if self.restore:
            self.path_field(form, t("Backup folder", "備份資料夾"), self.backup,
                            t("Choose a _ddu_bcp_backup_… folder", "選擇 _ddu_bcp_backup_… 資料夾"))
            ttk.Label(form, foreground=MUTED, wraplength=600, text=t(
                "Choose a backup you trust. Restoring it overwrites changed files and removes "
                "files added by that installation.",
                "請選擇可信的備份。還原會覆寫已變更的檔案，並刪除該次安裝新增的檔案。")).pack(anchor="w")
        else:
            self.path_field(form, t("Mod package", "模組套件"), self.mod,
                            t("Select the DDU_BCP_Remake_V.1 ZIP or folder", "選擇 DDU_BCP_Remake_V.1 ZIP 或資料夾"))
            self.path_field(form, t("Bus folder", "巴士資料夾"), self.bus,
                            t("Select a bus inside OMSI 2 › Vehicles", "選擇 OMSI 2 › Vehicles 內的巴士資料夾"))
            self.settings = self.button(form, "", self.advanced, "settings", "Link.TButton")
            self.settings.pack(anchor="w")
            self.controls.append(self.settings)
            self.settings_label()

        footer = ttk.Frame(self, padding=(30, 16))
        footer.pack(side="bottom", fill="x")
        tk.Frame(self, bg=LINE, height=1).pack(side="bottom", fill="x")
        if self.restore:
            go = self.button(footer, t("Restore backup", "還原備份"), self.rollback, "restore", "Primary.TButton")
        else:
            ttk.Label(footer, image=self.icons["shield", MUTED], compound="left", foreground=MUTED,
                      text=t("  Automatic backup before install", "  安裝前自動備份")).pack(side="left")
            go = self.button(footer, t("Install", "安裝"), lambda: self.preview(True),
                             "install", "Primary.TButton", 12)
            preview = self.button(footer, t("Preview", "預覽"), self.preview, "preview", width=12)
            self.controls.append(preview)
        go.pack(side="right", ipady=2)
        self.controls.append(go)
        if not self.restore:
            preview.pack(side="right", padx=12, ipady=2)

        output = ttk.Frame(self, padding=(30, 14, 30, 20))
        output.pack(fill="both", expand=True)
        row = ttk.Frame(output)
        row.pack(fill="x", pady=(0, 6))
        self.status = ttk.Label(row, text=t("Activity log", "操作記錄"), font=BOLD)
        self.status.pack(side="left")
        self.copy = self.button(row, t("Copy log", "複製記錄"), self.copy_log, "copy", "Quiet.TButton")
        self.copy.pack(side="right")
        self.progress = ttk.Progressbar(row, mode="indeterminate")
        panel = tk.Frame(output, bg=MIST, highlightthickness=1, highlightbackground=LINE)
        panel.pack(fill="both", expand=True)
        mono = "Consolas" if sys.platform == "win32" else nametofont("TkFixedFont").actual("family")
        self.log = tk.Text(panel, height=3, width=1, padx=14, pady=12, font=(mono, -14),
                           wrap="word", bg=MIST, fg=INK, relief="flat", highlightthickness=0)
        scroll = ttk.Scrollbar(panel, command=self.log.yview)
        self.log.configure(yscrollcommand=scroll.set, state="disabled")
        scroll.pack(side="right", fill="y")
        self.log.pack(fill="both", expand=True)
        self.log.tag_configure("error", foreground="#ae2435")
        self.log.tag_configure("warn", foreground="#985500")
        self.log.tag_configure("ok", foreground="#12724c")
        self.idle_message = ttk.Label(panel, image=self.icons["log", MUTED], compound="left",
                                      background=MIST, foreground=MUTED, text="  " + (
            t("Select a backup folder to restore your bus.", "選擇備份資料夾以還原巴士。") if self.restore else
            t("Preview checks your setup without changing any files.", "預覽會檢查安裝設定，不會更改任何檔案。")))
        self.idle_message.place(x=14, y=12)
        self.copy.state(["disabled"])
        if self.restore in self.logs:
            self.append(self.logs[self.restore])

    def switch(self, mode):
        if self.restore != mode:
            self.logs[self.restore] = self.log.get("1.0", "end-1c")
            self.restore = mode
            self.build()

    def language(self):
        self.logs[self.restore] = self.log.get("1.0", "end-1c")
        self.zh = not self.zh
        self.build()

    def bus_changed(self, *_):
        self.variants = ()
        self.backup.set("")
        if not self.restore and hasattr(self, "settings"):
            self.settings_label()

    def settings_label(self):
        count = len(self.options) + bool(self.variants)
        label = self.t(" Advanced settings", " 進階設定")
        self.settings.configure(text=label + (f" ({count})" if count else ""))

    def path_field(self, parent, title, variable, hint):
        ttk.Label(parent, text=title, font=BOLD).pack(anchor="w", pady=(0, 6))
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=(0, 16))
        frame = tk.Frame(row, bg=WHITE, highlightbackground=LINE, highlightthickness=1)
        frame.pack(side="left", fill="both", expand=True, padx=(0, 10))
        ttk.Label(frame, image=self.icons["folder", MUTED]).pack(side="left", padx=(11, 8))
        entry = tk.Entry(frame, textvariable=variable, relief="flat", bd=0, width=1,
                         font=BODY, fg=INK, bg=WHITE, disabledbackground=MIST)
        entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        placeholder = tk.Label(entry, text=hint, fg="#607692", bg=WHITE, font=BODY, bd=0)
        placeholder.bind("<Button-1>", lambda _: entry.focus_set())

        def focus(focused):
            frame.configure(highlightbackground=BLUE if focused else LINE)
            if focused or variable.get():
                placeholder.place_forget()
            else:
                placeholder.place(x=0, rely=.5, anchor="w")

        def browse(archive=False):
            initial = variable.get() or (self.bus.get() if variable == self.backup else "")
            if initial and Path(initial).is_file():
                initial = str(Path(initial).parent)
            options = dict(parent=parent.winfo_toplevel(), title=title, initialdir=initial or None)
            if archive:
                path = filedialog.askopenfilename(**options, filetypes=[("ZIP", "*.zip")])
            else:
                path = filedialog.askdirectory(**options, mustexist=True)
            if path:
                variable.set(os.path.normpath(path))
                focus(False)
                entry.xview_moveto(1)

        entry.bind("<FocusIn>", lambda _: focus(True))
        entry.bind("<FocusOut>", lambda _: focus(False))
        focus(False)
        label = self.t("Folder…", "資料夾…") if variable == self.mod else self.t("Browse…", "瀏覽…")
        btn = self.button(row, label, browse, width=9)
        btn.pack(side="right", ipady=1)
        if variable == self.mod:
            zip_btn = self.button(row, "ZIP…", lambda: browse(True))
            zip_btn.pack(side="right", ipady=1, padx=(0, 8))
            self.controls.append(zip_btn)
        if parent.winfo_toplevel() == self:
            self.controls.extend((entry, btn))

    def advanced(self):
        t = self.t
        dialog = tk.Toplevel(self)
        dialog.withdraw()
        dialog.title(t("Advanced settings", "進階設定"))
        dialog.transient(self)
        dialog.resizable(False, False)
        form = ttk.Frame(dialog, padding=24)
        form.pack(fill="both", expand=True)
        omsi = tk.StringVar(value=self.options.get("--omsi", ""))
        self.path_field(form, t("OMSI root folder", "OMSI 主資料夾"), omsi,
                        t("Detect from bus folder", "從巴士資料夾自動偵測"))
        variants = self.variants
        row = ttk.Frame(form)
        row.pack(fill="x", pady=(0, 14))
        ttk.Label(row, text=t("Bus variants", "巴士版本"), font=BOLD).pack(side="left")
        selected = ttk.Label(row, foreground=MUTED)
        selected.pack(side="left", padx=12)

        def show_variants():
            selected.configure(text=t(f"{len(variants)} selected", f"已選 {len(variants)} 個")
                               if variants else t("All active .bus files", "所有有效的 .bus 檔案"))
            if variants:
                clear.pack(side="right", padx=4)
            else:
                clear.pack_forget()

        def clear_variants():
            nonlocal variants
            variants = ()
            show_variants()

        def choose():
            nonlocal variants
            if not self.bus.get().strip() or not folder(self.bus.get()).is_dir():
                messagebox.showerror(dialog.title(), t("Select the bus folder first.", "請先選擇巴士資料夾。"),
                                     parent=dialog)
                return
            bus = folder(self.bus.get())
            paths = filedialog.askopenfilenames(parent=dialog, initialdir=bus, filetypes=[("OMSI", "*.bus")])
            if paths:
                if any(folder(p).parent != bus or Path(p).suffix.lower() != ".bus" for p in paths):
                    messagebox.showerror(dialog.title(), t("Select .bus files in the chosen bus folder.",
                                                          "請在巴士資料夾內選擇 .bus 檔案。"), parent=dialog)
                    return
                variants = tuple(Path(p).name for p in paths)
                show_variants()

        self.button(row, t("Choose…", "選擇…"), choose).pack(side="right")
        clear = self.button(row, t("Clear", "清除"), clear_variants, style="Link.TButton")
        show_variants()
        checks = {}
        for flag, label in (
            ("--b7rle", t("Volvo B7RLE sound setup", "使用 Volvo B7RLE 音效設定")),
            ("--allow-scale", t("Scale devices to fit the old screens", "按舊螢幕尺寸縮放裝置")),
            ("--no-keep-mounts", t("Remove the original mounting brackets", "移除原有支架")),
            ("--engine-interlock", t("Require DDU login to start the engine (B9TL)", "B9TL 引擎啟動前須登入 DDU")),
        ):
            checks[flag] = tk.BooleanVar(value=flag in self.options)
            ttk.Checkbutton(form, text=label, variable=checks[flag]).pack(anchor="w")
        ttk.Label(form, text=t("Brightness", "亮度"), font=BOLD).pack(anchor="w", pady=(14, 4))
        ttk.Label(form, text=t("Leave blank to keep the mod’s original values.", "留空以保留模組原有亮度。"),
                  foreground=MUTED).pack(anchor="w")
        numbers = {}
        row = ttk.Frame(form)
        row.pack(fill="x", pady=(8, 22))
        for flag, label in (("--emissive", t("Screen", "螢幕")), ("--arrow-emissive", t("Arrow", "箭嘴"))):
            numbers[flag] = tk.StringVar(value=self.options.get(flag, ""))
            ttk.Label(row, text=label).pack(side="left", padx=(0, 8))
            ttk.Entry(row, textvariable=numbers[flag], width=9, font=BODY).pack(side="left", padx=(0, 26), ipady=4)

        def reset():
            clear_variants()
            omsi.set("")
            for var in checks.values():
                var.set(False)
            for var in numbers.values():
                var.set("")

        def save():
            options = {flag: True for flag, var in checks.items() if var.get()}
            if omsi.get().strip():
                options["--omsi"] = omsi.get().strip()
            for flag, var in numbers.items():
                raw = var.get().strip()
                if raw:
                    try:
                        if not 0 <= float(raw) <= 3.4028234e38:
                            raise ValueError
                    except ValueError:
                        messagebox.showerror(dialog.title(), t("Enter a non-negative brightness, such as 0.75.",
                                                              "請輸入非負數亮度，例如 0.75。"), parent=dialog)
                        return
                    options[flag] = raw
            self.options, self.variants = options, variants
            self.settings_label()
            dialog.destroy()

        row = ttk.Frame(form)
        row.pack(fill="x")
        self.button(row, t("Reset defaults", "重設為預設值"), reset, style="Link.TButton").pack(side="left")
        self.button(row, t("Apply", "套用"), save, style="Primary.TButton", width=8).pack(side="right")
        self.button(row, t("Cancel", "取消"), dialog.destroy).pack(side="right", padx=10)
        dialog.bind("<Escape>", lambda _: dialog.destroy())
        dialog.update_idletasks()
        dialog.geometry(f"520x{dialog.winfo_reqheight()}+{self.winfo_rootx()+(self.winfo_width()-520)//2}"
                        f"+{self.winfo_rooty()+(self.winfo_height()-dialog.winfo_reqheight())//2}")
        dialog.deiconify()
        dialog.wait_visibility()
        dialog.grab_set()

    def install_args(self):
        t = self.t
        mod = folder(self.mod.get())
        if not self.mod.get().strip() or not (mod.is_dir() or (mod.is_file() and mod.suffix.lower() == ".zip")):
            raise ValueError(t("Choose the DDU_BCP_Remake_V.1 ZIP or extracted folder.",
                               "請選擇 DDU_BCP_Remake_V.1 ZIP 或已解壓的資料夾。"))
        bus = folder(self.bus.get())
        if not self.bus.get().strip() or not bus.is_dir() or not any(bus.glob("*.bus")):
            raise ValueError(t("Choose a vehicle folder containing .bus files.", "請選擇含有 .bus 檔案的巴士資料夾。"))
        args = ["--mod", str(mod), "--bus", str(bus)]
        if self.variants:
            args.extend(["--bus-files", *self.variants])
        for flag, value in self.options.items():
            args.append(flag)
            if flag == "--omsi":
                if not folder(value).is_dir():
                    raise ValueError(t("Check the OMSI root in Advanced settings.", "請檢查進階設定內的 OMSI 主資料夾。"))
                args.append(str(folder(value)))
            elif value is not True:
                args.append(value)
        return args

    def preview(self, install=False):
        try:
            args = self.install_args()
        except (ValueError, OSError, RuntimeError) as exc:
            self.show_error(str(exc))
            return
        self.start("check" if install else "preview", [*args, "--dry-run"])

    def rollback(self):
        t = self.t
        try:
            if not self.backup.get().strip():
                raise ValueError
            path = folder(self.backup.get())
            bus, originals, created = load_backup(path)
        except (KeyError, TypeError, ValueError, OSError, RuntimeError) as exc:
            self.show_error(t("Select a complete backup folder containing backup_manifest.json.",
                              "請選擇含有 backup_manifest.json 的完整備份資料夾。") + f"\n{exc}")
            return
        if messagebox.askyesno(t("Restore backup", "還原備份"), t(
                f"Restore {originals} files and remove up to {created} files added by the installer?\n\n"
                f"Bus: {bus}\n\nLater edits to these files will be lost. Only restore a backup you trust.",
                f"還原 {originals} 個檔案，並刪除最多 {created} 個安裝時新增的檔案？\n\n"
                f"巴士：{bus}\n\n這些檔案之後的變更會遺失。請只使用可信的備份。"),
                parent=self, icon="warning", default="no"):
            self.start("restore", ["--rollback", str(path)])

    def show_error(self, message):
        self.clear_log()
        self.status.configure(text=self.t("Check your folders", "請檢查資料夾"), foreground="#ae2435")
        self.append("[ERROR] " + message)

    def start(self, action, args):
        self.busy = True
        self.clear_log()
        for control in self.controls:
            control.configure(state="disabled")
        t = self.t
        title = {"install": t("Installing…", "正在安裝…"), "restore": t("Restoring…", "正在還原…")}.get(
            action, t("Checking setup…", "正在檢查設定…"))
        self.status.configure(text=title, foreground=BLUE)
        self.progress.pack(side="right", padx=14)
        self.progress.start()
        threading.Thread(target=run_cli, args=(args, self.events), daemon=True).start()
        self.after(40, self.poll, action, args)

    def poll(self, action, args):
        lines = []
        while not self.events.empty():
            event = self.events.get_nowait()
            if isinstance(event, int):
                self.append("".join(lines))
                self.finished(action, args, event)
                return
            if isinstance(event, Path):
                self.backup.set(str(event))
            else:
                lines.append(event)
        self.append("".join(lines))
        self.after(40, self.poll, action, args)

    def finished(self, action, args, code):
        self.busy = False
        self.progress.stop()
        self.progress.pack_forget()
        for control in self.controls:
            control.configure(state="normal")
        t = self.t
        if code:
            if action == "install" and code == 2:
                title = t("Validation failed · See log or restore backup", "驗證失敗，請查看記錄或還原備份")
            elif action in ("install", "restore"):
                title = t("Stopped · Files may have changed", "操作中斷，部分檔案可能已變更")
            else:
                title = t("Preview failed · No files changed", "預覽失敗，未更改任何檔案")
            self.status.configure(text=title, foreground="#ae2435")
            return
        title = {"install": t("Installed and validated", "已安裝並通過驗證"),
                 "restore": t("Backup restored", "已還原備份")}.get(
                     action, t("Preview complete · No files changed", "預覽完成，未更改任何檔案"))
        self.status.configure(text=title, foreground="#12724c")
        if action == "check":
            root = folder(self.options["--omsi"]) if "--omsi" in self.options else folder(self.bus.get()).parent.parent
            variants = ", ".join(self.variants) or t("All active .bus files", "所有有效的 .bus 檔案")
            if len(variants) > 240:
                variants = t(f"{len(self.variants)} selected files", f"已選 {len(self.variants)} 個檔案")
            if messagebox.askyesno(t("Install DDU / BCP", "安裝 DDU / BCP"), t(
                    "Install the Octopus system? Close OMSI first. This will update the bus and may change shared files.",
                    "確定安裝八達通系統？請先關閉 OMSI。此操作會修改巴士檔案，亦可能更新共用檔案。")
                    + f"\n\n{folder(self.bus.get())}\n{variants}\n\nOMSI: {root}", parent=self, default="no"):
                self.start("install", args[:-1])

    def clear_log(self):
        self.idle_message.place_forget()
        self.log.configure(state="normal")
        self.log.delete("1.0", "end")
        self.log.configure(state="disabled")
        self.copy.state(["disabled"])

    def append(self, text):
        if not text:
            return
        self.idle_message.place_forget()
        self.log.configure(state="normal")
        for line in text.splitlines(keepends=True):
            tag = ""
            if "[ERROR]" in line or "[VALIDATION FAILED]" in line:
                tag = "error"
            elif "[WARN]" in line:
                tag = "warn"
            elif line.startswith(("[VALIDATION PASSED]", "[DRY-RUN COMPLETE]", "[ROLLBACK]")):
                tag = "ok"
            self.log.insert("end", line, tag)
        self.log.configure(state="disabled")
        self.log.see("end-2c")
        self.copy.state(["!disabled"])

    def copy_log(self):
        self.clipboard_clear()
        self.clipboard_append(self.log.get("1.0", "end-1c"))

    def close(self):
        if self.busy:
            messagebox.showinfo(self.title(), self.t("Wait for the current operation to finish before closing.",
                                                      "請等待操作完成再關閉視窗。"), parent=self)
        else:
            self.destroy()


if __name__ == "__main__":
    Installer().mainloop()
