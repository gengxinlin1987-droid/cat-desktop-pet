"""CatApp：把窗口、大脑、画笔、语音、任务、设置面板粘在一起。

主循环是"手动消息泵 + 固定步长渲染"：
    pump 窗口消息 -> pump Tk 事件 -> 到点就 update/render/blit
这样一只猫和它弹出的面板共享同一个线程，不需要任何跨线程调用。
"""
from __future__ import annotations

import datetime as _dt
import logging
import math
import random
import time

import ctypes

from . import autostart
from .brain import Brain
from .config import LOG_PATH, Config, format_farewell
from .layered_window import (LayeredWindow, cursor_pos, enable_dpi_awareness,
                             work_area)
from .painter import Bubble, Painter
from .speech import Speaker
from .tasks import TaskStore
from .ui import UI

log = logging.getLogger("catpet")

CMD_TASKS = 101
CMD_SETTINGS = 102
CMD_SLEEP = 103
CMD_WANDER = 104
CMD_QUIT = 105

MENU = [
    (CMD_TASKS, "今日任务…", False),
    (CMD_SETTINGS, "设置…", False),
    (0, "-", False),
    (CMD_SLEEP, "让它睡觉 / 叫醒它", False),
    (CMD_WANDER, "换个位置", False),
    (0, "-", False),
    (CMD_QUIT, "退出", False),
]


def setup_logging() -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.FileHandler(LOG_PATH, encoding="utf-8")],
    )


def single_instance() -> bool:
    """同一时间只允许一只猫在桌面上。"""
    kernel32 = ctypes.windll.kernel32
    handle = kernel32.CreateMutexW(None, False, "Global\\CatPetSingleton")
    if not handle:
        return True
    return kernel32.GetLastError() != 183          # ERROR_ALREADY_EXISTS


class CatApp:
    def __init__(self) -> None:
        setup_logging()
        enable_dpi_awareness()
        self.cfg = Config.load()
        self.tasks = TaskStore.load()
        if self.tasks.rollover():
            self.tasks.save()

        wa_left, wa_top, wa_right, wa_bottom = work_area()
        self.origin = (wa_left, wa_top)
        self.area = (wa_right - wa_left, wa_bottom - wa_top)

        self.painter = Painter(self.cfg)
        self.brain = Brain(self.cfg, self.area, origin=self._initial_origin())
        self.speaker = Speaker(enabled=self.cfg.speech_enabled,
                               rate=self.cfg.speech_rate,
                               volume=self.cfg.speech_volume,
                               voice_name=self.cfg.voice_name)
        self.window = LayeredWindow(self.cfg.win_width, self.cfg.win_height,
                                    topmost=self.cfg.topmost)
        self.window.create(*self._screen_pos())

        self.ui = UI(self.cfg)
        self.bubbles: list[Bubble] = []
        self.running = True
        self._dragging = False
        self._drag_anchor = (0, 0)
        self._last_boot_check = time.time()
        self._wire()

    # ------------------------------------------------------------------ 初始化
    def _initial_origin(self) -> tuple[int, int]:
        if self.cfg.pos_x >= 0 and self.cfg.pos_y >= 0:
            return (self.cfg.pos_x - self.origin[0], self.cfg.pos_y - self.origin[1])
        return self.brain_default_origin()

    def brain_default_origin(self) -> tuple[int, int]:
        return (self.area[0] - self.cfg.win_width - 40,
                max(0, self.area[1] - self.cfg.win_height))

    def _screen_pos(self) -> tuple[int, int]:
        bx, by = self.brain.window_pos
        return self.origin[0] + bx, self.origin[1] + by

    def _wire(self) -> None:
        self.window.on_click = self._on_click
        self.window.on_double_click = self._on_double_click
        self.window.on_drag_start = self._on_drag_start
        self.window.on_drag_move = self._on_drag_move
        self.window.on_drag_end = self._on_drag_end
        self.window.on_right_click = self._on_right_click
        self.window.on_query_end_session = self._on_query_end
        self.window.on_end_session = self._on_end_session
        self.window.on_display_change = self._on_display_change

    # ------------------------------------------------------------------ 交互
    def _on_click(self, x: int, y: int) -> None:
        head_y = self.cfg.headroom + self.cfg.height * 0.42
        if y > self.cfg.headroom and y < head_y:
            self.brain.pet()
        else:
            self.brain.poke()

    def _on_double_click(self, x: int, y: int) -> None:
        self.open_tasks()

    def _on_drag_start(self) -> None:
        self._dragging = True
        self._drag_anchor = self._screen_pos()
        self.brain.start_drag()

    def _on_drag_move(self, dx: int, dy: int) -> None:
        if not self._dragging:
            return
        nx = self._drag_anchor[0] + dx
        ny = self._drag_anchor[1] + dy
        self.window.move(nx, ny)

    def _on_drag_end(self) -> None:
        self._dragging = False
        sx, sy = self.window.position()
        self.brain.dock(sx - self.origin[0], sy - self.origin[1])
        self.brain.end_drag()
        self.cfg.pos_x, self.cfg.pos_y = sx, sy
        self.cfg.save()

    def _on_right_click(self) -> None:
        stats = self.tasks.stats()
        items = [(cmd, label, False) for cmd, label, _ in MENU]
        items[0] = (CMD_TASKS, f"今日任务…（{stats.done}/{stats.total}）", False)
        cmd = self.window.show_menu(items)
        if cmd == CMD_TASKS:
            self.open_tasks()
        elif cmd == CMD_SETTINGS:
            self.open_settings()
        elif cmd == CMD_SLEEP:
            if self.brain.state == "sleep":
                self.brain.wake()
            else:
                self.brain.sleep_now()
        elif cmd == CMD_WANDER:
            self._wander()
        elif cmd == CMD_QUIT:
            self.request_quit()

    def _wander(self) -> None:
        right = max(0, self.area[0] - self.cfg.win_width)
        self.brain.dock(random.randint(0, right),
                        max(0, self.area[1] - self.cfg.win_height))
        self.brain.pet()

    def _on_display_change(self) -> None:
        wa_left, wa_top, wa_right, wa_bottom = work_area()
        self.origin = (wa_left, wa_top)
        self.area = (wa_right - wa_left, wa_bottom - wa_top)
        self.brain.set_bounds(self.area)

    # ------------------------------------------------------------------ 面板
    def open_tasks(self) -> None:
        self.ui.open_tasks(self.tasks, self._on_tasks_changed, self._on_task_say)

    def _on_tasks_changed(self) -> None:
        self.tasks.save()

    def _on_task_say(self, bubble: str, speech: str) -> None:
        self.show_bubble(bubble)
        if speech:
            self.speaker.say(speech)

    def open_settings(self) -> None:
        self.ui.open_settings(self.cfg, self._apply_settings,
                              lambda text: self.speaker.say(text))

    def _apply_settings(self, new_cfg: Config) -> None:
        old = self.cfg
        self.cfg = new_cfg
        self.painter.configure(new_cfg)
        self.window.resize(new_cfg.win_width, new_cfg.win_height)
        self.window.set_topmost(new_cfg.topmost)
        self.speaker.apply_settings(enabled=new_cfg.speech_enabled,
                                    rate=new_cfg.speech_rate,
                                    volume=new_cfg.speech_volume,
                                    voice_name=new_cfg.voice_name)
        self.brain.cfg = new_cfg
        self.brain.win_w = new_cfg.win_width
        self.brain.win_h = new_cfg.win_height
        if new_cfg.autostart != autostart.is_enabled():
            autostart.apply(new_cfg.autostart)
        new_cfg.save()
        if old.scale != new_cfg.scale:
            pass
        self.show_bubble("设置好了~")
        self.speaker.say("设置已经保存啦")

    # ------------------------------------------------------------------ 语音文案
    def _period(self) -> str:
        hour = _dt.datetime.now().hour
        if 5 <= hour < 11:
            return "早上"
        if 11 <= hour < 13:
            return "中午"
        if 13 <= hour < 18:
            return "下午"
        if 18 <= hour < 23:
            return "晚上"
        return "夜深了，"

    def greet(self) -> None:
        stats = self.tasks.stats()
        period = self._period()
        name = self.cfg.name
        if period.endswith("​"):
            bubble = f"{period}主人…我是{name}，还在这儿陪你。"
            speech = f"夜深了主人，我是{name}，还在这儿陪你"
        else:
            bubble = f"主人{period}好！我是{name}，今天也一起加油吧！"
            speech = f"主人{period}好，我是{name}，今天也一起加油吧"
        if stats.total:
            tail = f"今天有 {stats.total} 项任务" + (
                f"，已经完成 {stats.done} 项" if stats.done else "，还没开始呢")
            bubble = bubble[:-1] + "\n" + tail
        self.brain.attract()
        self.show_bubble(bubble, duration=7.0, speak=False)
        if self.cfg.speech_enabled:
            self.speaker.say(speech)

    def _farewell_text(self) -> str:
        stats = self.tasks.stats()
        return format_farewell(self.cfg.farewell_text, done=stats.done,
                               total=stats.total, name=self.cfg.name,
                               date_text=self.tasks.date)

    def _on_query_end(self) -> bool:
        """收到关机通知：先把道别的话说出来，再让系统继续关机。"""
        if not self.cfg.farewell_enabled:
            return True
        text = self._farewell_text()
        try:
            self.show_bubble(text, duration=8.0, speak=False)
            self.push_frame()
            self.speaker.say(text)
        except Exception:                                   # noqa: BLE001
            log.exception("关机道别失败")
        self.tasks.save()
        self.cfg.save()
        return True

    def _on_end_session(self) -> None:
        # 系统已经决定关机，给语音留一点时间，然后收摊
        deadline = time.time() + 3.0
        while time.time() < deadline and self.speaker_busy():
            time.sleep(0.1)
        self.shutdown()

    def speaker_busy(self) -> bool:
        return self.speaker.busy()

    def request_quit(self) -> None:
        log.info("用户请求退出")
        self.shutdown()

    # ------------------------------------------------------------------ 输出
    def show_bubble(self, text: str, duration: float = 4.0, speak: bool = False) -> None:
        if not text:
            return
        self.bubbles = [Bubble(text, duration)]
        if speak and self.cfg.speech_enabled:
            self.speaker.say(text)

    def push_frame(self, dt: float = 0.05) -> None:
        """渲染并推到桌面。dt 用于推进气泡的淡入淡出。"""
        bubble = None
        alive = []
        for b in self.bubbles:
            if b.tick(dt):
                alive.append(b)
            if b.age < b.ttl and (bubble is None or b.age < bubble.age):
                bubble = b
        self.bubbles = alive
        data = self.painter.compose(
            self.brain.pose, self.brain.yaw, bubble=bubble,
            effect=self.brain.effect, effect_phase=self.brain.effect_phase,
            squash=self.brain.squash)
        if self._dragging:
            self.window.blit(data)
        else:
            x, y = self._screen_pos()
            self.window.blit(data, x, y)

    # ------------------------------------------------------------------ 主循环
    def run(self) -> None:
        log.info("启动：%s", self.cfg)
        self.window.show(True)
        if autostart.is_enabled() != self.cfg.autostart:
            autostart.apply(self.cfg.autostart)
        if self.cfg.greet_on_start:
            self.greet()
        else:
            self.show_bubble("我在这儿呢~")

        last = time.perf_counter()
        next_frame = last
        while self.running:
            self.window.pump()
            self.ui.pump()
            now = time.perf_counter()
            if now >= next_frame:
                dt = now - last
                last = now
                self.brain.update(dt, self._local_mouse())
                for msg in self.brain.drain_messages():
                    self.show_bubble(msg.text or msg.speech, msg.duration)
                    if msg.speech and self.cfg.speech_enabled:
                        self.speaker.say(msg.speech)
                self.push_frame(dt)
                busy = self.brain.walking or self.brain.state in ("look", "stretch")
                fps = self.cfg.active_fps if busy else self.cfg.idle_fps
                next_frame = now + 1.0 / max(6, fps)
            time.sleep(0.004)
        self.shutdown()

    def _local_mouse(self) -> tuple[int, int]:
        mx, my = cursor_pos()
        return mx - self.origin[0], my - self.origin[1]

    def shutdown(self) -> None:
        if not self.running:
            return
        self.running = False
        sx, sy = self.window.position()
        self.cfg.pos_x, self.cfg.pos_y = sx, sy
        self.cfg.save()
        self.tasks.save()
        try:
            self.ui.close_all()
            self.ui.quit()
        except Exception:                                   # noqa: BLE001
            pass
        self.speaker.close()
        self.window.destroy()
        log.info("已退出")


def main() -> int:
    if not single_instance():
        return 0
    app = CatApp()
    try:
        app.run()
    except Exception:                                       # noqa: BLE001
        log.exception("主循环异常")
        raise
    return 0
