"""把"姿态"画成一帧可以交给窗口的像素：阴影 + 3D 猫 + 气泡/特效。

三层结构（都在预乘 alpha 下做 src-over）：
    1. 地面阴影（预生成软椭圆，随状态缩放）
    2. 三维猫（CatModel -> SceneRenderer -> 降采样）
    3. 对话气泡 / zzz / 爱心等二维贴片
"""
from __future__ import annotations

import logging
from typing import Optional

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .config import Config
from .render import compositor
from .render.cat_model import CatModel, Pose
from .render.math3d import rot_y
from .render.rasterizer import Camera, SceneRenderer

log = logging.getLogger(__name__)

FONT_CANDIDATES = (
    r"C:\Windows\Fonts\msyh.ttc",
    r"C:\Windows\Fonts\msyhbd.ttc",
    r"C:\Windows\Fonts\simhei.ttf",
    r"C:\Windows\Fonts\simsun.ttc",
)
CAMERA_PITCH = 13.0


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for path in FONT_CANDIDATES:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


class Bubble:
    """一段会淡出的对话气泡。"""

    def __init__(self, text: str, duration: float = 4.0, effect: str = ""):
        self.text = text
        self.effect = effect
        self.ttl = float(duration)
        self.age = 0.0

    @property
    def alive(self) -> bool:
        return self.age < self.ttl

    def tick(self, dt: float) -> bool:
        self.age += dt
        return self.alive

    @property
    def alpha(self) -> float:
        """开头 0.15s 淡入，最后 0.6s 淡出。"""
        fade_in = min(1.0, self.age / 0.15)
        fade_out = min(1.0, max(0.0, (self.ttl - self.age) / 0.6))
        return min(fade_in, fade_out)


class Painter:
    """一帧画面的生产者。所有静态资源在这里只算一次。"""

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.model = CatModel()
        self.renderer: Optional[SceneRenderer] = None
        self._canvas = None
        self._shadow = self._make_shadow()
        self._bubble_cache: dict[tuple[str, float], np.ndarray] = {}
        self._effect_cache: dict[str, np.ndarray] = {}
        self._font_body = _load_font(13)
        self._font_effect = _load_font(20)
        self._last_head = None
        self.configure(cfg)

    # ---------------------------------------------------------------- 配置
    def configure(self, cfg: Config) -> None:
        self.cfg = cfg
        w, h = int(cfg.width), int(cfg.height)
        if (self.renderer is None or self.renderer.width != w
                or self.renderer.height != h
                or self.renderer.ss != int(cfg.supersample)):
            self.renderer = SceneRenderer(w, h, supersample=int(cfg.supersample))
            self._bubble_cache.clear()
        if self._canvas is None or self._canvas.shape[:2] != (cfg.win_height, cfg.win_width):
            self._canvas = np.zeros((cfg.win_height, cfg.win_width, 4), np.float32)

    @property
    def canvas_size(self) -> tuple[int, int]:
        return self.cfg.win_width, self.cfg.win_height

    # ---------------------------------------------------------------- 静态资源
    def _make_shadow(self, w: int = 190, h: int = 54) -> np.ndarray:
        """椭圆软阴影，预乘好的 float32。"""
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        cx, cy = w / 2.0, h / 2.0
        rx, ry = w * 0.46, h * 0.42
        d = np.sqrt(((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2)
        a = np.clip(1.0 - d, 0.0, 1.0) ** 1.6 * 92.0        # 最深处约 36% 不透明
        out = np.zeros((h, w, 4), np.float32)
        out[..., 3] = a
        return out

    def _bubble_sprite(self, text: str, scale: float) -> tuple[np.ndarray, int, int]:
        key = (text, round(scale, 2))
        cached = self._bubble_cache.get(key)
        if cached is not None:
            return cached
        max_w = max(120, int(self.cfg.width * 0.94))
        font = self._font_body
        lines = self._wrap(text, font, max_w - 18)
        if len(lines) > 3:
            lines = lines[:3]
            lines[-1] = lines[-1][: max(0, len(lines[-1]) - 1)] + "…"
        widths = [font.getlength(line) for line in lines] or [10.0]
        line_h = 17
        pad_x, pad_y = 9, 6
        bw = int(max(widths) + pad_x * 2) + 2
        bh = line_h * len(lines) + pad_y * 2 + 7          # 7px 留给小尾巴
        img = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle([0, 0, bw - 1, bh - 8], radius=10,
                               fill=(255, 255, 252, 242),
                               outline=(126, 130, 142, 235), width=1)
        tip_x = bw * 0.5
        draw.polygon([(tip_x - 6, bh - 10), (tip_x + 6, bh - 10), (tip_x + 1, bh - 1)],
                     fill=(255, 255, 252, 242))
        draw.line([(tip_x - 6, bh - 9), (tip_x + 1, bh - 1)], fill=(126, 130, 142, 235))
        draw.line([(tip_x + 6, bh - 9), (tip_x + 1, bh - 1)], fill=(126, 130, 142, 235))
        for i, line in enumerate(lines):
            draw.text((pad_x, pad_y - 1 + i * line_h), line, font=font,
                      fill=(38, 40, 48, 255))
        sprite = compositor.from_pil(img)
        if len(self._bubble_cache) > 40:
            self._bubble_cache.clear()
        self._bubble_cache[key] = (sprite, bw, bh)
        return sprite, bw, bh

    def _effect_sprite(self, kind: str) -> tuple[np.ndarray, int, int]:
        cached = self._effect_cache.get(kind)
        if cached is not None:
            return cached
        text, color = {
            "zzz": ("z Z z", (120, 150, 225, 255)),
            "heart": ("♥", (238, 96, 122, 255)),
            "note": ("♪", (120, 190, 150, 255)),
            "bang": ("!", (238, 168, 72, 255)),
        }.get(kind, ("z", (150, 150, 160, 255)))
        w, h = 74, 44
        img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        draw.text((14, 8), text, font=self._font_effect, fill=color,
                  stroke_width=1, stroke_fill=(255, 255, 255, 190))
        sprite = compositor.from_pil(img)
        self._effect_cache[kind] = (sprite, w, h)
        return sprite, w, h

    @staticmethod
    def _wrap(text: str, font, max_w: float) -> list[str]:
        """中英混排按像素宽度折行。"""
        lines: list[str] = []
        current = ""
        for ch in text:
            if ch == "\n":
                lines.append(current)
                current = ""
                continue
            if font.getlength(current + ch) > max_w and current:
                lines.append(current)
                current = ch
            else:
                current += ch
        if current:
            lines.append(current)
        return lines or [""]

    # ---------------------------------------------------------------- 主流程
    def compose(self, pose: Pose, yaw: float, *, bubble: Optional[Bubble] = None,
                effect: str = "", effect_phase: float = 0.0,
                squash: float = 1.0) -> bytes:
        """渲染一帧并返回窗口要的 BGRA 字节串（预乘 alpha）。"""
        cfg = self.cfg
        canvas = self._canvas
        canvas.fill(0)

        ground = cfg.ground_y
        # —— 1. 地面阴影（先画，猫随后"站"在它上面）——
        if cfg.shadow:
            self._stamp_shadow(canvas, ground, squash)

        # —— 2. 三维猫 ——
        frame = self.model.build(pose)
        parts = frame.parts
        if abs(yaw) > 1e-4:
            m = rot_y(yaw)
            parts = [type(p)(center=m @ p.center, radii=p.radii,
                             rotation=m @ p.rotation, color=p.color,
                             gloss=p.gloss, ao=p.ao, pattern=p.pattern)
                     for p in parts]
        camera = Camera(scale=cfg.scale, ox=cfg.width * 0.5 + self._center_offset(parts, cfg),
                        oy=cfg.height * 0.90, pitch_deg=CAMERA_PITCH)
        buf = self.renderer.render(parts, camera)
        cat = self.renderer.downsample(buf)
        y0 = int(cfg.headroom)
        # 用 src-over 而不是直接赋值，否则会把脚底阴影盖掉
        compositor.over_inplace(canvas[y0:y0 + cfg.height, :, :],
                                cat.astype(np.float32))
        self._last_head = frame.anchors.get("head")

        # —— 3. 气泡与特效 ——
        if bubble is not None and bubble.alive:
            self._stamp_bubble(canvas, bubble)
        if effect:
            self._stamp_effect(canvas, effect, effect_phase, ground)

        return np.ascontiguousarray(
            canvas[..., [2, 1, 0, 3]].astype(np.uint8)).tobytes()

    # ---------------------------------------------------------------- 贴片
    @staticmethod
    def _center_offset(parts, cfg: Config) -> float:
        """猫不是圆的：转身后头尾不对称，需要按包围盒把整只猫摆正。"""
        lo = hi = None
        for p in parts:
            r = float(max(p.radii))
            x = float(p.center[0])
            lo = x - r if lo is None else min(lo, x - r)
            hi = x + r if hi is None else max(hi, x + r)
        if lo is None:
            return 0.0
        shift = -(lo + hi) * 0.5 * cfg.scale
        limit = cfg.width * 0.16
        return max(-limit, min(limit, shift))

    def _stamp_shadow(self, canvas: np.ndarray, ground: float, squash: float) -> None:
        sx = 1.0 + 0.18 * (1.0 - squash)
        sprite = self._shadow
        h, w = sprite.shape[:2]
        nw = max(24, int(w * sx))
        if nw != w:
            idx = (np.arange(nw) * w / nw).astype(np.int32)
            sprite = sprite[:, idx]
            h, w = sprite.shape[:2]
        x = int(self.cfg.width * 0.5 - w * 0.5)
        y = int(ground - h * 0.52)
        self._paste(canvas, sprite, x, y, alpha=1.0)

    def _stamp_bubble(self, canvas: np.ndarray, bubble: Bubble) -> None:
        sprite, bw, bh = self._bubble_sprite(bubble.text, 1.0)
        x = int((self.cfg.win_width - bw) * 0.5)
        # 气泡跟着脑袋走：贴在头顶上方，而不是永远钉在窗口顶端
        y = 4
        head = self._last_head
        if head is not None:
            head_y = (self.cfg.headroom + self.cfg.height * 0.90
                      - float(head[1]) * self.cfg.scale)
            y = int(head_y - bh - 10)
        y = max(2, min(self.cfg.win_height - bh - 2, y))
        self._paste(canvas, sprite, x, y, alpha=bubble.alpha)

    def _stamp_effect(self, canvas: np.ndarray, kind: str, phase: float,
                      ground: float) -> None:
        sprite, w, h = self._effect_sprite(kind)
        x = int(self.cfg.width * 0.5 + 8)
        y = int(self.cfg.headroom * 0.42 + np.sin(phase * 2.2) * 5)
        self._paste(canvas, sprite, x, y, alpha=0.95)

    def _paste(self, canvas: np.ndarray, sprite: np.ndarray, x: int, y: int,
               alpha: float = 1.0) -> None:
        """把预乘贴片按 src-over 叠到画布上，自动裁剪越界部分。"""
        H, W = canvas.shape[:2]
        sh, sw = sprite.shape[:2]
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(W, x + sw), min(H, y + sh)
        if x1 <= x0 or y1 <= y0:
            return
        part = sprite[y0 - y:y1 - y, x0 - x:x1 - x]
        if alpha < 0.999:
            part = part * alpha
        compositor.over_inplace(canvas[y0:y1, x0:x1], part)
