"""猫的三维模型。

整只猫由几十个椭球组成：躯干用三个大椭球堆出胸、腹、臀的体积，
四肢各两段加爪子，尾巴 12 节，再加上头骨、脸颊、口鼻、耳朵、眼睛等。
所有部件都在真实的三维坐标系里，所以：

* 转身时看到的是不同侧面，轮廓、遮挡关系随之改变
* 抬头低头时脸会俯仰，耳朵后贴时会被头挡住一部分
* 走路时四条腿在三维空间里摆动，配合躯干起伏

毛色（白肚皮、虎斑、背部渐变）不是贴图，而是按表面法线与局部坐标
实时的程序化着色，因此从任何角度看上去都自然贴合。

姿态由 :class:`Pose` 里的几十个标量描述，姿态之间线性插值即可平滑过渡。
体型集中在 :data:`DIM` 里，便于统一调整。
"""
from __future__ import annotations

from dataclasses import dataclass, field, fields
from typing import Callable, Dict, List, Sequence, Tuple

import numpy as np

from .math3d import align_y, clamp, rotation, rot_x, rot_y, rot_z, vec
from .primitives import Ellipsoid, capsule

# ----------------------------------------------------------------- 配色
FUR = (243, 228, 205)          # 主体奶白
FUR_BACK = (221, 198, 170)     # 背部略深
STRIPE = (174, 124, 84)        # 虎斑条纹
WHITE = (254, 252, 248)        # 胸口、爪子、口鼻的白
PINK = (226, 148, 148)         # 鼻头、耳内
EYE_RIM = (64, 48, 41)         # 眼周深色
EYE_RIS = (198, 154, 78)       # 琥珀色虹膜
EYE_DARK = (30, 25, 23)        # 瞳孔
HIGHLIGHT = (255, 255, 255)

LEG_FRONT_LEFT, LEG_FRONT_RIGHT, LEG_HIND_LEFT, LEG_HIND_RIGHT = 0, 1, 2, 3

# ----------------------------------------------------------------- 体型
DIM = {
    "body_y": 0.500,          # 站立时躯干中心离地高度
    "head": (0.845, 0.345),   # 头部中心（世界 y、z）
    "neck": (0.160, 0.245),   # 相对躯干中心的 y 偏移、世界 z
    "head_r": 0.315,          # 头半径（实际会再乘 HEAD_SCALE）
    "front_hip": (0.132, -0.030, 0.198),
    "hind_hip": (0.146, -0.020, -0.205),
    "front_leg": (0.215, 0.225, 0.070, 0.056, 0.060),
    "hind_leg": (0.205, 0.235, 0.086, 0.060, 0.062),
    "tail_base": (0.0, 0.020, -0.315),
    "tail_segments": 9,
    "tail_len": 0.050,
}

#: 头部整体缩放：1.0 是"仓鼠脸"，0.8 更接近猫的比例
HEAD_SCALE = 0.80


# ----------------------------------------------------------------- 姿态参数
@dataclass
class Pose:
    """一帧的姿态。所有角度单位为弧度。"""

    body_height: float = DIM["body_y"]
    body_pitch: float = 0.0        # 躯干俯仰（正=头抬）
    body_roll: float = 0.0
    body_yaw: float = 0.0          # 躯干相对朝向的扭转
    body_shift: float = 0.0
    breath: float = 1.0            # 呼吸缩放 0.98~1.02
    head_yaw: float = 0.0
    head_pitch: float = 0.0
    head_roll: float = 0.0
    neck_pitch: float = 0.0
    eye_open: float = 1.0
    pupil_x: float = 0.0
    pupil_y: float = 0.0
    mouth_open: float = 0.0
    ear_l_swivel: float = 0.0
    ear_r_swivel: float = 0.0
    ear_l_flatten: float = 0.0     # 0=立起 1=后贴
    ear_r_flatten: float = 0.0
    tail_raise: float = 0.85       # 尾根与竖直方向的夹角，越大越向后
    tail_curl: float = 0.0         # 尾巴卷曲（正=向前钩）
    tail_sway: float = 0.0         # 左右摆
    hip: Tuple[float, float, float, float] = (0.05, 0.05, 0.10, 0.10)
    knee: Tuple[float, float, float, float] = (-0.10, -0.10, -0.30, -0.30)
    lift: Tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
    spread: Tuple[float, float, float, float] = (0.04, -0.04, 0.07, -0.07)

    def copy(self) -> "Pose":
        return Pose(**{f.name: getattr(self, f.name) for f in fields(self)})

    def blend(self, other: "Pose", t: float) -> "Pose":
        """把当前姿态朝 other 插值 t（0~1）。"""
        out = Pose()
        for f in fields(self):
            a, b = getattr(self, f.name), getattr(other, f.name)
            if isinstance(a, tuple):
                setattr(out, f.name, tuple(x + (y - x) * t for x, y in zip(a, b)))
            else:
                setattr(out, f.name, a + (b - a) * t)
        return out

    def with_legs(self, hip=None, knee=None, lift=None, spread=None) -> "Pose":
        out = self.copy()
        if hip is not None:
            out.hip = tuple(hip)
        if knee is not None:
            out.knee = tuple(knee)
        if lift is not None:
            out.lift = tuple(lift)
        if spread is not None:
            out.spread = tuple(spread)
        return out


# ----------------------------------------------------------------- 预设姿态
PORTRAITS: Dict[str, Pose] = {
    "stand": Pose(),
    "alert": Pose(body_height=0.455, head_pitch=0.12, neck_pitch=0.06,
                  ear_l_flatten=-0.05, ear_r_flatten=-0.05,
                  tail_raise=0.18, tail_sway=0.06,
                  hip=(0.03, 0.03, 0.08, 0.08),
                  knee=(-0.08, -0.08, -0.26, -0.26)),
    "sit": Pose(body_height=0.320, body_pitch=-0.40, head_pitch=0.30,
                neck_pitch=0.04, tail_raise=0.95, tail_curl=0.45,
                hip=(0.10, 0.10, 1.05, 1.05),
                knee=(-0.02, -0.02, -1.85, -1.85),
                spread=(0.04, -0.04, 0.34, -0.34)),
    "sleep": Pose(body_height=0.235, body_pitch=-0.05, head_pitch=-0.18,
                  head_roll=0.24, neck_pitch=-0.10, eye_open=0.04,
                  ear_l_flatten=0.18, ear_r_flatten=0.18,
                  tail_raise=1.45, tail_curl=1.1, tail_sway=-0.24,
                  hip=(1.00, 1.00, 0.95, 0.95),
                  knee=(-1.35, -1.35, -1.45, -1.45),
                  spread=(0.38, -0.38, 0.42, -0.42)),
    "stretch": Pose(body_height=0.400, body_pitch=-0.28, head_pitch=0.46,
                    neck_pitch=0.12, tail_raise=0.05, tail_sway=0.10,
                    hip=(1.05, 1.05, 0.04, 0.04),
                    knee=(0.02, 0.02, -0.16, -0.16)),
    "groom": Pose(body_height=0.325, body_pitch=-0.38, head_pitch=0.36,
                  head_roll=0.18, neck_pitch=0.08, eye_open=0.5,
                  tail_raise=0.85, tail_curl=0.4,
                  hip=(0.10, 1.45, 1.05, 1.05),
                  knee=(-0.02, -2.25, -1.85, -1.85),
                  lift=(0.0, 0.35, 0.0, 0.0),
                  spread=(0.04, -0.02, 0.34, -0.34)),
    "jump": Pose(body_height=0.500, body_pitch=0.10, head_pitch=0.20,
                 tail_raise=0.25,
                 hip=(0.50, 0.50, 0.60, 0.60),
                 knee=(-0.80, -0.80, -1.00, -1.00),
                 lift=(0.55, 0.55, 0.55, 0.55)),
}


# ----------------------------------------------------------------- 骨架输出
@dataclass
class CatFrame:
    parts: List[Ellipsoid]
    anchors: Dict[str, Tuple[float, float, float]] = field(default_factory=dict)


# ----------------------------------------------------------------- 程序化毛色
def _tri(value: np.ndarray, frequency: float) -> np.ndarray:
    """三角波（代替 sin，逐像素便宜很多）：返回 0~1。"""
    t = value * (frequency / 6.2831853) + 0.5
    t -= np.floor(t)
    return 1.0 - np.abs(t + t - 1.0)


def _ramp(value: np.ndarray, low: float, high: float) -> np.ndarray:
    if abs(high - low) < 1e-6:
        return (value >= high).astype(np.float32)
    t = np.clip((value - low) / (high - low), 0.0, 1.0)
    return (t * t * (3.0 - 2.0 * t)).astype(np.float32)


def _palette(base: Sequence[float]):
    """把配色预先算成"基准色 + 差值"，供逐像素着色时直接叠加。"""
    b = np.asarray(base, dtype=np.float32)
    return b, (np.asarray(WHITE, dtype=np.float32) - b), \
        (np.asarray(STRIPE, dtype=np.float32) - b), \
        (np.asarray(FUR_BACK, dtype=np.float32) - b)


def _torso_pattern(rot: np.ndarray, origin: np.ndarray) -> Callable:
    """躯干毛色：背部偏深 + 白肚皮 + 前胸白 + 柔和虎斑。

    全部在躯干局部坐标里计算，所以猫蹲下、转身时花纹不会滑动。
    """
    fur, d_white, d_stripe, d_back = _palette(FUR)

    def pattern(points: np.ndarray, normals: np.ndarray) -> np.ndarray:
        local = (points - origin) @ rot          # (R^T v) 的批量写法
        nl = normals @ rot
        y = local[:, 1]
        z = local[:, 2]
        ny = nl[:, 1]

        back = _ramp(ny, 0.05, 0.85) * 0.85
        belly = _ramp(-ny, 0.10, 0.65) * _ramp(0.10 - y, -0.02, 0.06)
        chest = _ramp(z, 0.10, 0.24) * _ramp(-y, -0.08, 0.06)
        white_m = np.clip(belly + chest, 0.0, 1.0)
        stripe_m = _tri(z, 13.0)
        stripe_m = _ramp(stripe_m, 0.55, 0.95) * _ramp(ny, 0.35, 0.90) * 0.34

        col = fur + back[:, None] * d_back
        col += white_m[:, None] * d_white
        col += stripe_m[:, None] * d_stripe
        return col

    return pattern


def _head_pattern(rot: np.ndarray, origin: np.ndarray) -> Callable:
    """头部毛色：额头虎斑 + 头顶略深。"""
    fur, _, d_stripe, d_back = _palette(FUR)

    def pattern(points: np.ndarray, normals: np.ndarray) -> np.ndarray:
        local = (points - origin) @ rot
        nl = normals @ rot
        y = local[:, 1]
        z = local[:, 2]
        back = _ramp(nl[:, 1], 0.20, 0.95) * 0.55
        stripe_m = _ramp(_tri(z, 26.0), 0.55, 0.95) * _ramp(y, 0.06, 0.20) * 0.42
        col = fur + back[:, None] * d_back
        col += stripe_m[:, None] * d_stripe
        return col

    return pattern


def _tail_color(index: int) -> np.ndarray:
    """尾巴按节给色：每隔两节一道条纹，尾尖略深。"""
    fur = np.asarray(FUR, dtype=np.float32)
    stripe = np.asarray(STRIPE, dtype=np.float32)
    t = 0.5 + 0.5 * np.cos(index * 1.05)
    mix = 0.46 * t + (0.18 if index > 9 else 0.0)
    mix = min(1.0, mix)
    return fur * (1.0 - mix) + stripe * mix


# ----------------------------------------------------------------- 建模
class CatModel:
    """把 Pose 变成一堆椭球。"""

    def build(self, pose: Pose) -> CatFrame:
        parts: List[Ellipsoid] = []
        anchors: Dict[str, Tuple[float, float, float]] = {}

        body_rot = rotation(pose.body_pitch, pose.body_yaw, pose.body_roll)
        body_origin = vec(0.0, pose.body_height, 0.0)
        breath = pose.breath
        torso_pattern = _torso_pattern(body_rot, body_origin)

        def body_point(local: np.ndarray) -> np.ndarray:
            return body_origin + body_rot @ (np.asarray(local, dtype=np.float64) * breath)

        # ---------------- 躯干 ----------------
        parts.append(Ellipsoid(body_point(vec(0.0, 0.0, 0.0)),
                               np.array([0.218, 0.232, 0.300]) * breath,
                               body_rot, FUR, 0.05, 1.0, torso_pattern))

        # ---------------- 脖子 ----------------
        neck_local = vec(0.0, DIM["neck"][0], DIM["neck"][1])
        parts.append(Ellipsoid(body_point(neck_local),
                               np.array([0.160, 0.165, 0.150]) * breath,
                               body_rot @ rotation(pose.neck_pitch * 0.4, 0.0, 0.0),
                               FUR, 0.05, 1.0, torso_pattern))

        # ---------------- 头 ----------------
        head_rot = body_rot @ rotation(pose.head_pitch + pose.neck_pitch,
                                       pose.head_yaw, pose.head_roll)
        head_centre = body_point(vec(0.0, DIM["head"][0] - DIM["body_y"],
                                     DIM["head"][1]))
        anchors["head"] = tuple(head_centre)
        R = DIM["head_r"]
        head_pattern = _head_pattern(head_rot, head_centre)

        def head_part(local, radii, colour, gloss=0.06, pattern=None, rot=None):
            return Ellipsoid(
                head_centre + head_rot @ (np.asarray(local, dtype=np.float64)
                                          * HEAD_SCALE),
                np.array(radii, dtype=np.float64) * HEAD_SCALE,
                head_rot if rot is None else head_rot @ rot,
                colour, gloss, 1.0, pattern)

        parts.append(head_part(vec(0.0, 0.0, 0.0), (R, R * 0.92, R * 0.95), FUR,
                               0.06, head_pattern))
        # 下颌与两腮
        parts.append(head_part(vec(0.0, -0.100, 0.075),
                               (0.230, 0.155, 0.215), FUR, 0.05, head_pattern))
        for s in (-1, 1):
            parts.append(head_part(vec(0.190 * s, -0.055, 0.035),
                                   (0.115, 0.125, 0.145), FUR, 0.05))
        # 口鼻
        parts.append(head_part(vec(0.0, -0.082, 0.245),
                               (0.115, 0.090, 0.115), WHITE, 0.09))
        parts.append(head_part(vec(0.0, -0.178, 0.185),
                               (0.084, 0.056, 0.084), WHITE, 0.07))
        for s in (-1, 1):
            parts.append(head_part(vec(0.086 * s, -0.140, 0.196),
                                   (0.062, 0.052, 0.062), WHITE, 0.07))
        # 鼻头
        parts.append(head_part(vec(0.0, -0.038, 0.338),
                               (0.047, 0.036, 0.032), PINK, 0.45))
        # 嘴
        for s in (-1, 1):
            parts.append(head_part(vec(0.032 * s, -0.112, 0.300),
                                   (0.033, 0.009 + 0.026 * pose.mouth_open, 0.020),
                                   (108, 80, 72), 0.15))
        # 眼睛：深色眼周包住琥珀虹膜，向前略凸，随头部一起转
        eye_open = float(clamp(pose.eye_open, 0.04, 1.0))
        for s in (-1, 1):
            tilt = rotation(0.0, 0.24 * s, 0.10 * s)
            ex = 0.124 * s
            parts.append(head_part(vec(ex, 0.040, 0.200),
                                   (0.082, 0.090 * eye_open + 0.012, 0.080),
                                   EYE_RIM, 0.30, rot=tilt))
            parts.append(head_part(vec(ex + pose.pupil_x * 0.016,
                                       0.036 + pose.pupil_y * 0.016, 0.238),
                                   (0.058, 0.064 * eye_open + 0.008, 0.056),
                                   EYE_RIS, 0.85, rot=tilt))
            parts.append(head_part(vec(ex + pose.pupil_x * 0.024,
                                       0.034 + pose.pupil_y * 0.020, 0.266),
                                   (0.027, 0.046 * eye_open + 0.006, 0.028),
                                   EYE_DARK, 0.30, rot=tilt))
            parts.append(head_part(vec(ex - 0.021 * s + pose.pupil_x * 0.020,
                                       0.070, 0.260),
                                   (0.016, 0.018 * eye_open + 0.005, 0.016),
                                   HIGHLIGHT, 1.0, rot=tilt))
        # 耳朵：三角形，向外张开
        for s, swivel, flatten in ((-1, pose.ear_l_swivel, pose.ear_l_flatten),
                                   (1, pose.ear_r_swivel, pose.ear_r_flatten)):
            tilt = 0.34 * s + swivel * 0.30
            ear_rot = rotation(-0.08 - flatten * 0.95, tilt * 0.40, -tilt)
            parts.append(head_part(vec(0.150 * s, 0.250, -0.020),
                                   (0.104, 0.186, 0.048), FUR, 0.05,
                                   None, ear_rot))
            parts.append(head_part(vec(0.148 * s, 0.238, 0.020),
                                   (0.058, 0.124, 0.026), PINK, 0.04, None,
                                   ear_rot))
            anchors["ear_l" if s < 0 else "ear_r"] = tuple(
                head_centre + head_rot @ (ear_rot @ vec(0.0, 0.170, 0.0)
                                          + vec(0.150 * s, 0.250, -0.020)))
        anchors["nose"] = tuple(head_centre + head_rot @ vec(0.0, -0.048, 0.340))
        anchors["eye_l"] = tuple(head_centre + head_rot @ vec(-0.124, 0.040, 0.268))
        anchors["eye_r"] = tuple(head_centre + head_rot @ vec(0.124, 0.040, 0.268))
        anchors["mouth"] = tuple(head_centre + head_rot @ vec(0.0, -0.150, 0.268))

        # ---------------- 四肢 ----------------
        legs = (
            (vec(-DIM["front_hip"][0], DIM["front_hip"][1], DIM["front_hip"][2]),
             DIM["front_leg"], True),
            (vec(DIM["front_hip"][0], DIM["front_hip"][1], DIM["front_hip"][2]),
             DIM["front_leg"], True),
            (vec(-DIM["hind_hip"][0], DIM["hind_hip"][1], DIM["hind_hip"][2]),
             DIM["hind_leg"], False),
            (vec(DIM["hind_hip"][0], DIM["hind_hip"][1], DIM["hind_hip"][2]),
             DIM["hind_leg"], False),
        )
        for index, (hip_local, geo, is_front) in enumerate(legs):
            l1, l2, r1, r2, paw_r = geo
            hip_world = body_point(hip_local)
            hip_angle = pose.hip[index]
            knee_angle = pose.knee[index]
            spread = pose.spread[index]
            lift = pose.lift[index]
            d1 = rot_z(spread * 0.30) @ (rot_x(-hip_angle) @ vec(0.0, -1.0, 0.0))
            d1 = d1 / np.linalg.norm(d1)
            d2 = rot_z(spread * 0.30) @ (rot_x(-(hip_angle + knee_angle))
                                         @ vec(0.0, -1.0, 0.0))
            d2 = d2 / np.linalg.norm(d2)
            knee_pos = hip_world + d1 * l1
            ankle = knee_pos + d2 * l2 + vec(0.0, lift * 0.070, 0.0)
            parts.append(capsule(hip_world + d1 * 0.02, knee_pos, r1, r2,
                                 FUR, 0.05, None, align_y(d1)))
            parts.append(capsule(knee_pos - d2 * 0.015, ankle, r2, paw_r * 0.94,
                                 FUR, 0.05, None, align_y(d2)))
            parts.append(Ellipsoid(ankle - d2 * (paw_r * 0.30)
                                   + vec(0.0, -paw_r * 0.10, paw_r * 0.34),
                                   np.array([paw_r, paw_r * 0.74, paw_r * 1.22]),
                                   align_y(d2), WHITE, 0.10))
            if not is_front:
                parts.append(Ellipsoid(hip_world + d1 * (l1 * 0.42),
                                       np.array([r1 * 1.10, l1 * 0.66, r1 * 1.14]),
                                       align_y(d1), FUR_BACK, 0.05, 0.97))

        # ---------------- 尾巴 ----------------
        tail_base = body_point(vec(*DIM["tail_base"]))
        points = [tail_base]
        base_theta = pose.tail_raise
        for i in range(DIM["tail_segments"]):
            # 二次曲线：先向后扬，尾尖再向前勾，形成 S 形
            theta = (base_theta + 0.045 * i - 0.0105 * i * i
                     - pose.tail_curl * 0.11 * i)
            sway = pose.tail_sway * np.sin(i * 0.36) * 0.12
            direction = rot_y(sway) @ vec(0.0, np.cos(theta), -np.sin(theta))
            direction = direction / np.linalg.norm(direction)
            points.append(points[-1] + direction * DIM["tail_len"])
        tail_rot = body_rot
        for i, p in enumerate(points[1:], start=1):
            r = max(0.030, 0.078 - i * 0.0046)
            parts.append(Ellipsoid(p, np.array([r, r * 1.02, r]),
                                   np.eye(3), _tail_color(i), 0.05, 0.98))
        anchors["tail_tip"] = tuple(points[-1])
        anchors["body"] = tuple(body_origin)
        anchors["ground"] = (float(body_origin[0]), 0.0, float(body_origin[2]))

        return CatFrame(parts=parts, anchors=anchors)
