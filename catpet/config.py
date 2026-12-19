"""用户配置：读写 %APPDATA%\\CatPet\\config.json，缺字段自动补齐。

设计原则
--------
* 任何一项读坏了都不能让程序起不来，一律回落到默认值。
* 新增字段只需在 ``Config`` 上加一行默认值，旧配置文件会自动兼容。
"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path

APP_NAME = "CatPet"

#: 设置 CATPET_HOME 可以把配置/任务/日志放到别处（便携模式或自检脚本用）
APP_DIR = Path(os.environ.get("CATPET_HOME")
               or (Path(os.environ.get("APPDATA") or Path.home()) / APP_NAME))
CONFIG_PATH = APP_DIR / "config.json"
LOG_PATH = APP_DIR / "catpet.log"

DEFAULT_FAREWELL = (
    "主人，今天辛苦了。今天的任务完成了 {done} 项，一共 {total} 项，"
    "还有 {pending} 项没有完成哦。我先睡啦，晚安，明天见！"
)
DEFAULT_GREETING = "主人{period}好！我是{name}，今天也一起加油吧！"

#: 关机提示语里可用的占位符说明（设置界面也会显示）
FAREWELL_TOKENS = ("{done}", "{total}", "{pending}", "{percent}", "{name}", "{date}")


@dataclass
class Config:
    """全部可调项。单位：像素 / 百分比 / 每秒次。"""

    # —— 外观 ——
    name: str = "咪咪"
    width: int = 264            # 猫本体渲染区域宽（不含气泡留白）
    height: int = 300           # 猫本体渲染区域高
    scale: float = 150.0        # 3D 相机缩放：越大猫越大
    supersample: int = 1        # 1=流畅(约30fps) 2=高清抗锯齿(约15fps)
    headroom: int = 74          # 窗口顶部留给气泡的高度
    topmost: bool = True        # 始终置顶
    shadow: bool = True         # 地面投影

    # —— 行为 ——
    walk_speed: float = 34.0    # 走动速度 px/s
    active_fps: int = 26        # 走动/互动时帧率
    idle_fps: int = 12          # 静止待机帧率
    curious: float = 0.75       # 好奇心：跟随鼠标观察的意愿 0~1
    night_sleep: bool = True    # 深夜更爱睡觉

    # —— 语音 ——
    speech_enabled: bool = True
    voice_name: str = ""        # 空=自动挑中文女声
    speech_rate: int = 1        # -10 ~ 10
    speech_volume: int = 90     # 0 ~ 100
    greet_on_start: bool = True
    farewell_enabled: bool = True
    farewell_text: str = DEFAULT_FAREWELL

    # —— 系统 ——
    autostart: bool = True
    pos_x: int = -1             # -1 表示首次运行时自动摆到右下角
    pos_y: int = -1

    # —— 当日任务 ——
    task_title: str = "今日任务"

    def save(self) -> None:
        APP_DIR.mkdir(parents=True, exist_ok=True)
        tmp = CONFIG_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2),
                       encoding="utf-8")
        tmp.replace(CONFIG_PATH)

    @classmethod
    def load(cls) -> "Config":
        cfg = cls()
        try:
            raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cfg
        if not isinstance(raw, dict):
            return cfg
        valid = {f.name: f.type for f in fields(cls)}
        for key, value in raw.items():
            if key not in valid:
                continue
            default = getattr(cfg, key)
            if isinstance(default, bool):
                setattr(cfg, key, bool(value))
            elif isinstance(default, int):
                try:
                    setattr(cfg, key, int(value))
                except (TypeError, ValueError):
                    pass
            elif isinstance(default, float):
                try:
                    setattr(cfg, key, float(value))
                except (TypeError, ValueError):
                    pass
            elif isinstance(default, str):
                setattr(cfg, key, str(value))
        return cfg

    # —— 尺寸换算 ——
    @property
    def win_width(self) -> int:
        return int(self.width)

    @property
    def win_height(self) -> int:
        return int(self.height + self.headroom)

    @property
    def ground_y(self) -> float:
        """猫脚底在窗口坐标系里的 y（渲染相机原点）。"""
        return float(self.headroom + self.height * 0.90)


def format_farewell(template: str, *, done: int, total: int, name: str = "",
                    date_text: str = "") -> str:
    """把用户自定义提示语里的占位符替换成真实数字。"""
    pending = max(0, total - done)
    percent = int(round(done / total * 100)) if total else 100
    text = template or DEFAULT_FAREWELL
    table = {
        "{done}": str(done),
        "{total}": str(total),
        "{pending}": str(pending),
        "{percent}": str(percent),
        "{name}": name,
        "{date}": date_text,
    }
    for key, value in table.items():
        text = text.replace(key, value)
    return text
