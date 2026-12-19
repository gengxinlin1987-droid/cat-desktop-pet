"""行为大脑：决定猫此刻在做什么、身体怎么动。

一个带权重的状态机 + 每帧的姿态调制。所有状态共享同一套 Pose 插值，
因此切换时不会有"跳帧感"。渲染层完全不知道这些状态的存在。
"""
from __future__ import annotations

import datetime as _dt
import math
import random
from dataclasses import dataclass
from typing import List, Optional

from .config import Config
from .render.cat_model import PORTRAITS, Pose

WALK, IDLE, LOOK, SIT, GROOM, SLEEP, STRETCH, HELD = (
    "walk", "idle", "look", "sit", "groom", "sleep", "stretch", "held")

#: 状态 -> (最短持续, 最长持续) 秒
DURATIONS = {
    WALK: (2.2, 5.5),
    IDLE: (1.8, 4.6),
    LOOK: (1.4, 3.0),
    SIT: (3.5, 8.0),
    GROOM: (2.6, 5.0),
    SLEEP: (16.0, 46.0),
    STRETCH: (1.4, 1.9),
}

#: 白天权重
WEIGHTS_DAY = {WALK: 3.4, IDLE: 3.0, LOOK: 1.8, SIT: 1.7, GROOM: 1.1,
               STRETCH: 0.7, SLEEP: 0.35}
#: 深夜权重
WEIGHTS_NIGHT = {WALK: 1.0, IDLE: 1.8, LOOK: 0.6, SIT: 2.2, GROOM: 0.5,
                 STRETCH: 0.3, SLEEP: 5.0}

TURN_RATE = math.radians(250.0)     # 转身角速度


@dataclass
class Message:
    """一条要说的话：气泡 + 语音（可不念）。"""
    text: str
    speech: str = ""
    duration: float = 4.0


class Brain:
    def __init__(self, cfg: Config, screen: tuple[int, int],
                 origin: tuple[int, int] | None = None,
                 rng: random.Random | None = None):
        self.cfg = cfg
        self.rng = rng or random.Random()
        self.screen_w, self.screen_h = screen
        self.win_w = cfg.win_width
        self.win_h = cfg.win_height

        x, y = origin or self.default_origin()
        self.x = float(x)
        self.y = float(y)
        self.facing = -1               # +1 朝右，-1 朝左
        self.vx = 0.0
        self.body_yaw = self.facing * math.radians(75.0)
        self.jump = 0.0                # 窗口的额外上跳量（像素）
        self._jump_v = 0.0

        self.pose: Pose = PORTRAITS["stand"].copy()
        self.state = IDLE
        self.timer = self.rng.uniform(*DURATIONS[IDLE])
        self.clock = 0.0
        self.walking = False
        self.effect = ""
        self.held = False

        self._blink = 0.0
        self._blink_wait = self.rng.uniform(2.0, 5.0)
        self._ear = 0.0
        self._ear_wait = self.rng.uniform(1.5, 4.0)
        self._gait = 0.0
        self._look_target = 0.0
        self.outbox: List[Message] = []
        self._mood = 0.0               # 被抚摸后的好心情，衰减
        self._z_phase = 0.0

    # ------------------------------------------------------------------ 工具
    def default_origin(self) -> tuple[int, int]:
        """默认蹲在屏幕右下角、任务栏上方。"""
        return (self.screen_w - self.win_w - 40,
                self.screen_h - self.win_h - 10)

    def say(self, text: str, speech: str = "", duration: float = 4.0) -> None:
        if text or speech:
            self.outbox.append(Message(text, speech, duration))

    def set_bounds(self, screen: tuple[int, int]) -> None:
        self.screen_w, self.screen_h = screen
        self.x = min(self.x, self.screen_w - self.win_w)

    # ------------------------------------------------------------------ 交互
    def pet(self) -> None:
        """被点了一下 / 被摸头。"""
        self._mood = 1.0
        self._set_state(LOOK, duration=1.6)
        self._jump_v = 92.0
        lines = ["喵~", "呼噜呼噜…", "摸摸头最舒服了", "喵呜～", "再摸一下嘛"]
        self.say(self.rng.choice(lines), "喵")
        self.effect = "heart"

    def poke(self) -> None:
        """点到尾巴/被逗。"""
        self._set_state(LOOK, duration=1.2)
        self.say(self.rng.choice(["喵？！", "别戳我啦", "嗯？"]), "喵")

    def attract(self) -> None:
        """把注意力放到主人身上（启动问好、设置保存等时刻调用）。"""
        self._set_state(LOOK, duration=2.8)
        self.facing = 1 if self.x < self.screen_w * 0.5 else -1
        self.effect = "note"

    def greet(self, text: str, speech: str = "") -> None:
        self._set_state(LOOK, duration=2.6)
        self.facing = 1 if self.x < self.screen_w * 0.5 else -1
        self.say(text, speech, duration=6.0)
        self.effect = "note"

    def start_drag(self) -> None:
        self.held = True
        self.vx = 0.0
        self._set_state(HELD, duration=999.0)

    def end_drag(self) -> None:
        self.held = False
        self.y = min(self.y, self.screen_h - self.win_h - 4)
        self._set_state(IDLE, duration=0.9)
        self.say(self.rng.choice(["呼…", "站稳了", "喵～"]), "")

    def wake(self) -> None:
        if self.state == SLEEP:
            self._set_state(STRETCH, duration=1.6)
            self.say("唔…睡饱了", "")

    def sleep_now(self) -> None:
        self._set_state(SLEEP, duration=90.0)

    # ------------------------------------------------------------------ 状态
    def _set_state(self, state: str, duration: float | None = None) -> None:
        self.state = state
        if duration is None:
            lo, hi = DURATIONS.get(state, (2.0, 4.0))
            duration = self.rng.uniform(lo, hi)
        self.timer = duration
        if state != SLEEP:
            self.effect = ""

    def _pick_state(self) -> str:
        hour = _dt.datetime.now().hour
        night = hour >= 23 or hour < 6
        weights = dict(WEIGHTS_NIGHT if (night and self.cfg.night_sleep)
                       else WEIGHTS_DAY)
        if self.state in weights and len(weights) > 2:
            weights.pop(self.state)          # 避免同一状态连着来
        if self.state == SLEEP:
            weights.pop(SLEEP, None)
        if self._mood > 0.6:
            weights[LOOK] = weights.get(LOOK, 1.0) + 1.2
        total = sum(weights.values())
        roll = self.rng.random() * total
        upto = 0.0
        for state, weight in weights.items():
            upto += weight
            if roll <= upto:
                return state
        return IDLE

    # ------------------------------------------------------------------ 每帧
    def update(self, dt: float, mouse: tuple[int, int] | None = None) -> None:
        dt = max(0.0, min(dt, 0.12))
        self.clock += dt
        self._mood = max(0.0, self._mood - dt * 0.18)

        if not self.held:
            self.timer -= dt
            if self.timer <= 0:
                self._set_state(self._pick_state())

        self._update_motion(dt)
        self._update_jump(dt)
        self._update_blink(dt)
        self._update_ear(dt)
        self._update_pose(dt, mouse)
        self._update_effect(dt)

    # —— 位移 ——
    def _update_motion(self, dt: float) -> None:
        self.walking = self.state == WALK and not self.held
        if self.walking:
            speed = self.cfg.walk_speed * (0.82 + 0.36 * self._wave(0.35))
            self.vx = self.facing * speed
        else:
            self.vx *= max(0.0, 1.0 - dt * 8.0)
        if self.held:
            return
        self.x += self.vx * dt
        right = self.screen_w - self.win_w
        if self.x < 4:
            self.x = 4.0
            if self.facing < 0:
                self._turn(1)
        elif self.x > right - 4:
            self.x = float(right - 4)
            if self.facing > 0:
                self._turn(-1)

    def _turn(self, direction: int) -> None:
        self.facing = direction
        if self.state == WALK:
            self.vx = 0.0

    # —— 跳跃 ——
    def _update_jump(self, dt: float) -> None:
        if self._jump_v > 0.0:
            self.jump += self._jump_v * dt
            self._jump_v -= 620.0 * dt
            if self._jump_v <= 0.0:
                self._jump_v = -320.0
        elif self.jump > 0.0:
            self.jump = max(0.0, self.jump + self._jump_v * dt)
            self._jump_v = 0.0

    # —— 微动作 ——
    def _update_blink(self, dt: float) -> None:
        if self._blink > 0.0:
            self._blink -= dt
            return
        self._blink_wait -= dt
        if self._blink_wait <= 0.0:
            self._blink = 0.14
            self._blink_wait = self.rng.uniform(2.2, 6.0)

    def _update_ear(self, dt: float) -> None:
        if self._ear > 0.0:
            self._ear -= dt
            return
        self._ear_wait -= dt
        if self._ear_wait <= 0.0:
            self._ear = 0.22
            self._ear_wait = self.rng.uniform(1.8, 5.5)

    def _wave(self, speed: float) -> float:
        return math.sin(self.clock * speed * math.tau)

    # —— 姿态 ——
    def _base_pose(self) -> Pose:
        state = self.state
        if state == SIT:
            return PORTRAITS["sit"].copy()
        if state == SLEEP:
            return PORTRAITS["sleep"].copy()
        if state == GROOM:
            return PORTRAITS["groom"].copy()
        if state == STRETCH:
            return PORTRAITS["stretch"].copy()
        if state == LOOK:
            return PORTRAITS["alert"].copy()
        if state == HELD:
            p = PORTRAITS["alert"].copy()
            p.body_pitch = -0.22
            p.head_pitch = -0.10
            p.tail_raise = 1.5
            p.tail_curl = 0.5
            p.hip = (-0.18, -0.18, 0.30, 0.30)
            p.knee = (-0.10, -0.10, -0.75, -0.75)
            p.lift = (0.10, 0.10, 0.05, 0.05)
            p.eye_open = 1.25
            return p
        if state == WALK:
            return PORTRAITS["stand"].copy()
        return PORTRAITS["stand"].copy()

    def _update_pose(self, dt: float, mouse: tuple[int, int] | None) -> None:
        target = self._base_pose()
        t = self.clock
        state = self.state

        # 呼吸
        breath_speed = 0.62 if state == SLEEP else 1.65
        amp = 0.006 if state == SLEEP else 0.011
        target.breath = 1.0 + math.sin(t * breath_speed * math.tau) * amp

        # 尾巴：日常慢摆，睡觉垂在地上一动不动
        if state == SLEEP:
            target.tail_sway = target.tail_sway * 0.7
        elif state == SIT:
            target.tail_sway = 0.35 + 0.22 * math.sin(t * 0.55)
            target.tail_curl = 0.5 + 0.18 * math.sin(t * 0.4 + 1.1)
        else:
            target.tail_sway = 0.22 * math.sin(t * 0.9) + 0.1 * math.sin(t * 2.3)
            target.tail_raise += 0.05 * math.sin(t * 0.6)

        # 眼睛
        eye = target.eye_open
        if self._blink > 0.0:
            eye *= 0.08
        elif state == SLEEP:
            eye = 0.03
        elif self._mood > 0.3:
            eye = min(eye, 0.42)          # 被摸时眯眼
        target.eye_open = eye

        # 耳朵抽动
        if self._ear > 0.0:
            target.ear_l_swivel = 0.34
            target.ear_r_swivel = -0.28

        # 看鼠标 / 东张西望
        head_yaw, pupil = self._gaze(mouse)
        if state in (LOOK, IDLE, SIT, GROOM) and abs(head_yaw) > 0.01:
            target.head_yaw += head_yaw * 0.85
            target.head_roll += -head_yaw * 0.12
            target.pupil_x = max(-1.0, min(1.0, pupil))
        elif state == WALK:
            target.head_yaw += 0.06 * math.sin(t * 1.4)
            target.pupil_x = 0.3 * self.facing
        if state == GROOM:
            target.head_pitch -= 0.10 * (0.5 + 0.5 * math.sin(t * 3.2))

        # 步态：四腿对角相位（左前/右后同相）
        if self.walking:
            self._gait += dt * 3.1
            phase = self._gait * math.tau
            amp_h = 0.34
            lift_amp = 0.055
            target.hip = (0.05 + amp_h * math.sin(phase),
                          0.05 + amp_h * math.sin(phase + math.pi),
                          0.10 + 0.30 * math.sin(phase + math.pi * 0.5),
                          0.10 + 0.30 * math.sin(phase + math.pi * 1.5))
            target.knee = (-0.10 - 0.10 * math.sin(phase),
                           -0.10 - 0.10 * math.sin(phase + math.pi),
                           -0.30 - 0.12 * math.sin(phase + math.pi * 0.5),
                           -0.30 - 0.12 * math.sin(phase + math.pi * 1.5))
            target.lift = tuple(max(0.0, math.sin(phase + off)) * lift_amp
                                for off in (0, math.pi, math.pi * 0.5,
                                            math.pi * 1.5))
            target.body_height += 0.012 * math.sin(phase * 2.0)
            target.body_roll = 0.03 * math.sin(phase)
            self._gait %= 1.0

        # 姿态平滑：走动时腿脚直接给（保持步频），其余部分慢慢过渡
        self.body_yaw += (self.facing * math.radians(75.0) - self.body_yaw) * min(
            1.0, dt * 9.0)
        k = 1.0 - math.exp(-dt * 9.0)
        if self.walking:
            legs = (target.hip, target.knee, target.lift)
            self.pose = self.pose.blend(target, k)
            self.pose.hip, self.pose.knee, self.pose.lift = legs
        else:
            self.pose = self.pose.blend(target, k)

    def _gaze(self, mouse: tuple[int, int] | None) -> tuple[float, float]:
        """返回（头部相对身体的偏航, 瞳孔横移）。"""
        if mouse is None:
            return 0.0, 0.0
        mx, my = mouse
        cx = self.x + self.win_w * 0.5
        cy = self.y + self.cfg.headroom + self.cfg.height * 0.35
        dx = mx - cx
        dist = math.hypot(dx, my - cy)
        interest = self.cfg.curious * max(0.0, 1.0 - dist / 620.0)
        if interest <= 0.01 and not dist < 160:
            return 0.0, 0.0
        world = math.atan2(dx, 260.0)                # 屏幕前方 260px 处的注视角
        delta = world - self._body_world()
        delta = max(-0.85, min(0.85, delta)) * (0.55 + 0.45 * interest)
        pupil = max(-1.0, min(1.0, dx / 320.0))
        return delta, pupil

    def _body_world(self) -> float:
        """身体朝向在屏幕上的角度（0 = 面向观众，正 = 偏右）。"""
        return self.body_yaw

    def _update_effect(self, dt: float) -> None:
        if self.state == SLEEP:
            self.effect = "zzz"
            self._z_phase += dt
        elif self._mood > 0.5:
            self.effect = "heart"
        elif self.effect == "zzz":
            self.effect = ""

    # ------------------------------------------------------------------ 只读
    @property
    def effect_phase(self) -> float:
        return self._z_phase

    @property
    def window_pos(self) -> tuple[int, int]:
        return int(self.x), int(self.y - self.jump)

    @property
    def yaw(self) -> float:
        return self.body_yaw

    @property
    def squash(self) -> float:
        """地面阴影的压缩系数：坐下/趴下时影子更扁更宽。"""
        if self.state == SLEEP:
            return 0.62
        if self.state == SIT:
            return 0.82
        return 1.0

    def drain_messages(self) -> List[Message]:
        out, self.outbox = self.outbox, []
        return out

    def dock(self, x: int, y: int) -> None:
        self.x, self.y = float(x), float(y)
