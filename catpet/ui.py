"""tkinter 界面：今天要做什么（任务清单）+ 设置面板。

猫本体是纯 Win32 分层窗口，这里的窗口只作为"工具面板"存在，
用同一个 Tk 事件循环驱动（主循环里每帧调用 :meth:`UI.pump`）。
"""
from __future__ import annotations

import logging
import tkinter as tk
from dataclasses import replace
from tkinter import ttk

from .config import (DEFAULT_FAREWELL, FAREWELL_TOKENS, Config,
                     format_farewell)
from .tasks import TaskStore

log = logging.getLogger(__name__)

BG = "#f6f7fb"
CARD = "#ffffff"
TEXT = "#22252c"
MUTED = "#7a8091"
ACCENT = "#4c8bf5"
GREEN = "#37b26b"

FONT = ("Microsoft YaHei UI", 9)
FONT_BOLD = ("Microsoft YaHei UI", 10, "bold")
FONT_TITLE = ("Microsoft YaHei UI", 12, "bold")


def _center(win: tk.Toplevel, w: int, h: int) -> None:
    win.update_idletasks()
    sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
    win.geometry(f"{w}x{h}+{(sw - w) // 2}+{max(40, (sh - h) // 2 - 40)}")


class _Panel:
    """所有面板的共同外壳：置顶、居中、关闭即销毁。"""

    def __init__(self, root: tk.Tk, title: str, w: int, h: int):
        self.root = root
        self.top = tk.Toplevel(root)
        self.top.title(title)
        self.top.configure(bg=BG)
        self.top.attributes("-topmost", True)
        self.top.resizable(False, False)
        _center(self.top, w, h)

    def destroy(self) -> None:
        try:
            self.top.destroy()
        except tk.TclError:
            pass


class TaskPanel(_Panel):
    def __init__(self, root: tk.Tk, store: TaskStore, on_change, on_say):
        super().__init__(root, "今日任务", 420, 430)
        self.store = store
        self.on_change = on_change
        self.on_say = on_say
        self._build()

    def _build(self) -> None:
        head = tk.Frame(self.top, bg=BG)
        head.pack(fill="x", padx=16, pady=(14, 6))
        tk.Label(head, text="今天要做什么", font=FONT_TITLE, bg=BG, fg=TEXT).pack(side="left")
        self.summary = tk.Label(head, text="", font=FONT, bg=BG, fg=MUTED)
        self.summary.pack(side="right", pady=(6, 0))

        body = tk.Frame(self.top, bg=CARD, highlightbackground="#e3e6ef",
                        highlightthickness=1)
        body.pack(fill="both", expand=True, padx=16, pady=(0, 10))

        self.listbox = tk.Listbox(body, activestyle="none", font=FONT,
                                  bg=CARD, fg=TEXT, selectbackground="#e8f0ff",
                                  selectforeground=TEXT, borderwidth=0,
                                  highlightthickness=0, selectmode="browse")
        self.listbox.pack(fill="both", expand=True, padx=8, pady=8)
        self.listbox.bind("<Double-Button-1>", lambda e: self._toggle())
        self.listbox.bind("<space>", lambda e: self._toggle())
        self.listbox.bind("<Delete>", lambda e: self._remove())

        entry_row = tk.Frame(self.top, bg=BG)
        entry_row.pack(fill="x", padx=16, pady=(0, 8))
        self.entry = tk.Entry(entry_row, font=FONT, relief="flat",
                              bg=CARD, fg=TEXT, insertbackground=TEXT)
        self.entry.pack(side="left", fill="x", expand=True, ipady=5)
        self.entry.bind("<Return>", lambda e: self._add())
        ttk.Button(entry_row, text="添加", command=self._add, width=6).pack(
            side="left", padx=(8, 0))

        btns = tk.Frame(self.top, bg=BG)
        btns.pack(fill="x", padx=16, pady=(0, 14), side="bottom")
        ttk.Button(btns, text="关闭", command=self.destroy).pack(side="right")
        ttk.Button(btns, text="清空已完成", command=self._clear_done).pack(side="left")
        ttk.Button(btns, text="删除", command=self._remove).pack(side="left", padx=6)
        ttk.Button(btns, text="✓ 标记完成", command=self._toggle).pack(side="left")

        self.refresh()
        self.top.bind("<Escape>", lambda e: self.destroy())
        self.entry.focus_set()

    # ---------------------------------------------------------------- 数据
    def refresh(self) -> None:
        self.listbox.delete(0, "end")
        for item in self.store.items:
            mark = "✔" if item.done else "○"
            self.listbox.insert("end", f"  {mark}  {item.text}")
            if item.done:
                self.listbox.itemconfig("end", fg="#9aa0ae")
        stats = self.store.stats()
        self.summary.config(text=f"完成 {stats.done}/{stats.total}"
                                 f"（{stats.percent}%）")

    def _selected(self) -> int:
        sel = self.listbox.curselection()
        return int(sel[0]) if sel else -1

    def _add(self) -> None:
        text = self.entry.get().strip()
        if not text:
            return
        self.store.add(text)
        self.entry.delete(0, "end")
        self.store.save()
        self.refresh()
        self.on_change()
        self.listbox.selection_clear(0, "end")
        self.listbox.selection_set("end")

    def _toggle(self) -> None:
        index = self._selected()
        if index < 0:
            return
        self.store.toggle(index)
        item = self.store.items[index]
        self.store.save()
        self.refresh()
        self.listbox.selection_set(index)
        self.on_change()
        if item.done:
            stats = self.store.stats()
            if stats.all_done and stats.total:
                self.on_say("今天的任务全部完成啦，主人好厉害！", "主人，今天的任务全部完成了，好厉害")
            else:
                self.on_say("又完成一项，真棒！", "又完成一项，真棒")

    def _remove(self) -> None:
        index = self._selected()
        if index < 0:
            return
        self.store.remove(index)
        self.store.save()
        self.refresh()
        self.on_change()

    def _clear_done(self) -> None:
        self.store.clear_done()
        self.store.save()
        self.refresh()
        self.on_change()


class SettingsPanel(_Panel):
    def __init__(self, root: tk.Tk, cfg: Config, on_save, on_preview):
        super().__init__(root, "咪咪设置", 470, 620)
        self.cfg = replace(cfg)
        self.on_save = on_save
        self.on_preview = on_preview
        self._build()

    def _build(self) -> None:
        # 先占住底部按钮区，内容再滚动，避免按钮被挤出窗口
        btns = tk.Frame(self.top, bg=BG)
        btns.pack(fill="x", padx=16, pady=(0, 12), side="bottom")
        ttk.Button(btns, text="保存", command=self._save).pack(side="right")
        ttk.Button(btns, text="取消", command=self.destroy).pack(side="right", padx=6)

        canvas = tk.Canvas(self.top, bg=BG, highlightthickness=0)
        scroll = ttk.Scrollbar(self.top, orient="vertical", command=canvas.yview)
        frame = tk.Frame(canvas, bg=BG)
        frame.bind("<Configure>",
                   lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=frame, anchor="nw", width=440)
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side="left", fill="both", expand=True, padx=(12, 0), pady=10)
        scroll.pack(side="right", fill="y")

        def _wheel(event):
            canvas.yview_scroll(int(-event.delta / 120), "units")

        canvas.bind_all("<MouseWheel>", _wheel)
        self.top.bind("<Destroy>", lambda e: canvas.unbind_all("<MouseWheel>"))

        # —— 外观 ——
        box = self._group(frame, "外观")
        self.name_var = tk.StringVar(value=self.cfg.name)
        self._row_entry(box, "名字", self.name_var)
        self.scale_var = tk.IntVar(value=int(self.cfg.scale))
        self._row_scale(box, "大小", self.scale_var, 110, 210)
        self._hiq_var = tk.BooleanVar(value=int(self.cfg.supersample) > 1)
        self.topmost_var = tk.BooleanVar(value=self.cfg.topmost)
        self._row_check(box, "窗口始终置顶", self.topmost_var)
        self.shadow_var = tk.BooleanVar(value=self.cfg.shadow)
        self._row_check(box, "显示地面阴影", self.shadow_var)

        # —— 行为 ——
        box = self._group(frame, "行为")
        self.speed_var = tk.IntVar(value=int(self.cfg.walk_speed))
        self._row_scale(box, "走动速度", self.speed_var, 12, 80)
        self.curious_var = tk.IntVar(value=int(self.cfg.curious * 100))
        self._row_scale(box, "好奇心", self.curious_var, 0, 100)
        self.night_var = tk.BooleanVar(value=self.cfg.night_sleep)
        self._row_check(box, "深夜更爱睡觉", self.night_var)

        # —— 语音 ——
        box = self._group(frame, "语音")
        self.speech_var = tk.BooleanVar(value=self.cfg.speech_enabled)
        self._row_check(box, "开启语音", self.speech_var)
        self.greet_var = tk.BooleanVar(value=self.cfg.greet_on_start)
        self._row_check(box, "开机/启动时主动问好", self.greet_var)
        self.rate_var = tk.IntVar(value=self.cfg.speech_rate)
        self._row_scale(box, "语速", self.rate_var, -5, 6)
        self.vol_var = tk.IntVar(value=self.cfg.speech_volume)
        self._row_scale(box, "音量", self.vol_var, 0, 100)

        # —— 关机道别 ——
        box = self._group(frame, "关机道别")
        self.farewell_var = tk.BooleanVar(value=self.cfg.farewell_enabled)
        self._row_check(box, "关机时道别并播报任务完成情况", self.farewell_var)
        hint = ("可以说的话里可用这些占位符：\n"
                + "  ".join(FAREWELL_TOKENS)
                + "\n例如：今天完成了 {done} 项，还有 {pending} 项没做完")
        tk.Label(box, text=hint, font=("Microsoft YaHei UI", 8), bg=CARD,
                 fg=MUTED, justify="left").pack(anchor="w", padx=10)
        self.farewell_text = tk.Text(box, height=4, font=FONT, relief="flat",
                                     bg="#fbfcff", fg=TEXT, wrap="word",
                                     highlightbackground="#dfe3ee",
                                     highlightthickness=1, insertbackground=TEXT)
        self.farewell_text.pack(fill="x", padx=10, pady=(2, 6))
        self.farewell_text.insert("1.0", self.cfg.farewell_text)
        row = tk.Frame(box, bg=CARD)
        row.pack(fill="x", padx=10, pady=(0, 8))
        ttk.Button(row, text="试听", width=6,
                   command=self._preview_farewell).pack(side="left")
        ttk.Button(row, text="恢复默认", width=8,
                   command=self._reset_farewell).pack(side="left", padx=6)
        self.preview_label = tk.Label(row, text="", font=("Microsoft YaHei UI", 8),
                                      bg=CARD, fg=MUTED, wraplength=250,
                                      justify="left")
        self.preview_label.pack(side="left", fill="x", expand=True)

        # —— 系统 ——
        box = self._group(frame, "系统")
        self.autostart_var = tk.BooleanVar(value=self.cfg.autostart)
        self._row_check(box, "开机自动启动（推荐）", self.autostart_var)
        self._row_check(box, "高清画质（更细腻，帧率降低）",
                        self._hiq_var)

        self.top.bind("<Escape>", lambda e: self.destroy())

    # ---------------------------------------------------------------- 组件
    def _group(self, parent, title: str) -> tk.Frame:
        tk.Label(parent, text=title, font=FONT_BOLD, bg=BG, fg=TEXT).pack(
            anchor="w", padx=6, pady=(8, 4))
        box = tk.Frame(parent, bg=CARD, highlightbackground="#e3e6ef",
                       highlightthickness=1)
        box.pack(fill="x", padx=6, pady=(0, 4))
        return box

    def _row_entry(self, parent, label: str, var: tk.StringVar) -> None:
        row = tk.Frame(parent, bg=CARD)
        row.pack(fill="x", padx=10, pady=6)
        tk.Label(row, text=label, width=8, anchor="w", font=FONT, bg=CARD,
                 fg=TEXT).pack(side="left")
        tk.Entry(row, textvariable=var, font=FONT, relief="flat", bg="#fbfcff",
                 fg=TEXT, highlightbackground="#dfe3ee",
                 highlightthickness=1).pack(side="left", fill="x", expand=True,
                                             ipady=3)

    def _row_check(self, parent, label: str, var: tk.BooleanVar) -> None:
        tk.Checkbutton(parent, text=label, variable=var, font=FONT, bg=CARD,
                       fg=TEXT, activebackground=CARD, anchor="w",
                       selectcolor="#ffffff",
                       highlightthickness=0, bd=0).pack(fill="x", padx=10)

    def _row_scale(self, parent, label: str, var: tk.IntVar, lo: int, hi: int) -> None:
        row = tk.Frame(parent, bg=CARD)
        row.pack(fill="x", padx=10, pady=2)
        tk.Label(row, text=label, width=8, anchor="w", font=FONT, bg=CARD,
                 fg=TEXT).pack(side="left")
        ttk.Scale(row, from_=lo, to=hi, variable=var, orient="horizontal",
                  command=lambda v: var.set(int(float(v)))).pack(
            side="left", fill="x", expand=True, padx=(0, 8))
        value = tk.Label(row, textvariable=var, width=4, font=FONT, bg=CARD,
                         fg=ACCENT)
        value.pack(side="left")

    # ---------------------------------------------------------------- 动作
    def _collect(self) -> Config:
        cfg = replace(self.cfg)
        cfg.name = self.name_var.get().strip() or "咪咪"
        cfg.scale = float(self.scale_var.get())
        cfg.topmost = bool(self.topmost_var.get())
        cfg.shadow = bool(self.shadow_var.get())
        cfg.walk_speed = float(self.speed_var.get())
        cfg.curious = self.curious_var.get() / 100.0
        cfg.night_sleep = bool(self.night_var.get())
        cfg.speech_enabled = bool(self.speech_var.get())
        cfg.greet_on_start = bool(self.greet_var.get())
        cfg.speech_rate = int(self.rate_var.get())
        cfg.speech_volume = int(self.vol_var.get())
        cfg.farewell_enabled = bool(self.farewell_var.get())
        cfg.farewell_text = self.farewell_text.get("1.0", "end").strip() or DEFAULT_FAREWELL
        cfg.autostart = bool(self.autostart_var.get())
        cfg.supersample = 2 if self._hiq_var.get() else 1
        return cfg

    def _reset_farewell(self) -> None:
        self.farewell_text.delete("1.0", "end")
        self.farewell_text.insert("1.0", DEFAULT_FAREWELL)

    def _preview_farewell(self) -> None:
        cfg = self._collect()
        store = TaskStore.load()
        stats = store.stats()
        text = format_farewell(cfg.farewell_text, done=stats.done, total=stats.total,
                               name=cfg.name)
        self.preview_label.config(text=text[:60] + ("…" if len(text) > 60 else ""))
        self.on_preview(text)

    def _save(self) -> None:
        self.on_save(self._collect())
        self.destroy()


class UI:
    """Tk 事件循环 + 面板管理。所有方法都在主线程调用。"""

    def __init__(self, cfg: Config):
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title("CatPet")
        try:
            ttk.Style().theme_use("clam")
        except tk.TclError:
            pass
        self._tasks: TaskPanel | None = None
        self._settings: SettingsPanel | None = None

    # ------------------------------------------------------------------
    def pump(self) -> None:
        """非阻塞处理 Tk 事件（每帧调用）。"""
        try:
            self.root.update()
        except tk.TclError:
            pass

    def has_open_panels(self) -> bool:
        return bool((self._tasks and self._tasks.top.winfo_exists())
                    or (self._settings and self._settings.top.winfo_exists()))

    def close_all(self) -> None:
        for panel in (self._tasks, self._settings):
            if panel:
                panel.destroy()
        self._tasks = self._settings = None

    def quit(self) -> None:
        try:
            self.root.quit()
        except tk.TclError:
            pass

    # ------------------------------------------------------------------
    def open_tasks(self, store: TaskStore, on_change, on_say) -> None:
        if self._tasks and self._tasks.top.winfo_exists():
            self._tasks.top.lift()
            self._tasks.top.focus_force()
            return
        self._tasks = TaskPanel(self.root, store, on_change, on_say)

    def open_settings(self, cfg: Config, on_save, on_preview) -> None:
        if self._settings and self._settings.top.winfo_exists():
            self._settings.top.lift()
            self._settings.top.focus_force()
            return
        self._settings = SettingsPanel(self.root, cfg, on_save, on_preview)
