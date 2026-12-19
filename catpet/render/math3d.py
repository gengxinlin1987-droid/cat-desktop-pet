"""三维数学工具：旋转矩阵、向量运算与插值。

坐标约定（模型空间）：
    +X 猫的右侧
    +Y 向上
    +Z 猫的正面（朝向观察者的方向）
相机位于 +Z 方向，略微俯视。
"""
from __future__ import annotations

import math

import numpy as np

TAU = math.pi * 2.0


def rot_x(angle: float) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[1.0, 0.0, 0.0], [0.0, c, -s], [0.0, s, c]])


def rot_y(angle: float) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[c, 0.0, s], [0.0, 1.0, 0.0], [-s, 0.0, c]])


def rot_z(angle: float) -> np.ndarray:
    c, s = math.cos(angle), math.sin(angle)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def rotation(pitch: float = 0.0, yaw: float = 0.0, roll: float = 0.0) -> np.ndarray:
    """欧拉旋转：先滚转、再俯仰、最后偏航。"""
    return rot_y(yaw) @ rot_x(pitch) @ rot_z(roll)


def vec(x: float = 0.0, y: float = 0.0, z: float = 0.0) -> np.ndarray:
    return np.array([x, y, z], dtype=np.float64)


def normalize(v: np.ndarray) -> np.ndarray:
    n = float(np.linalg.norm(v))
    if n < 1e-9:
        return np.array([0.0, 1.0, 0.0])
    return v / n


def align_y(direction: np.ndarray, roll: float = 0.0) -> np.ndarray:
    """构造把局部 +Y 轴对齐到 direction 的旋转矩阵。"""
    d = normalize(direction)
    up = np.array([0.0, 1.0, 0.0])
    if abs(float(np.dot(d, up))) > 0.9995:
        # 与 Y 轴几乎平行，改用 X 轴做参考，避免退化
        ref = np.array([1.0, 0.0, 0.0])
    else:
        ref = up
    x_axis = normalize(np.cross(ref, d))
    z_axis = normalize(np.cross(x_axis, d))
    base = np.column_stack([x_axis, d, z_axis])
    if roll:
        base = base @ rot_y(roll)
    return base


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def clamp(value: float, low: float, high: float) -> float:
    return low if value < low else high if value > high else value


def smoothstep(edge0: float, edge1: float, x: float) -> float:
    if edge1 - edge0 < 1e-9:
        return 0.0 if x < edge0 else 1.0
    t = clamp((x - edge0) / (edge1 - edge0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def ease_in_out(t: float) -> float:
    t = clamp(t, 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)
