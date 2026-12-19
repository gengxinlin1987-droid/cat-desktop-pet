"""当日任务清单：一个能记住完成情况的轻量待办，用于关机时的“任务是否完成”提示。

数据文件：``%APPDATA%\\CatPet\\tasks.json``
换日逻辑：过零点自动结算——做完的归档进历史，没做完的带到新的一天继续。
"""
from __future__ import annotations

import datetime as _dt
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

from .config import APP_DIR

TASKS_PATH = APP_DIR / "tasks.json"


@dataclass
class TaskItem:
    text: str
    done: bool = False

    def to_dict(self) -> dict:
        return {"text": self.text, "done": self.done}

    @classmethod
    def from_dict(cls, raw) -> "TaskItem | None":
        if isinstance(raw, str):
            return cls(text=raw)
        if not isinstance(raw, dict):
            return None
        text = str(raw.get("text", "")).strip()
        if not text:
            return None
        return cls(text=text, done=bool(raw.get("done", False)))


@dataclass
class Stats:
    done: int = 0
    total: int = 0

    @property
    def pending(self) -> int:
        return max(0, self.total - self.done)

    @property
    def percent(self) -> int:
        return int(round(self.done / self.total * 100)) if self.total else 100

    @property
    def all_done(self) -> bool:
        return self.total > 0 and self.done >= self.total


@dataclass
class TaskStore:
    date: str = ""
    items: List[TaskItem] = field(default_factory=list)
    history: List[dict] = field(default_factory=list)

    # ------------------------------------------------------------------ 读写
    @classmethod
    def load(cls, path: Path = TASKS_PATH) -> "TaskStore":
        store = cls(date=cls.today())
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return store
        if not isinstance(raw, dict):
            return store
        store.date = str(raw.get("date") or cls.today())
        store.items = [t for t in (TaskItem.from_dict(x) for x in raw.get("items", []))
                       if t is not None]
        history = raw.get("history", [])
        if isinstance(history, list):
            store.history = [h for h in history if isinstance(h, dict)][-60:]
        return store

    def save(self, path: Path = TASKS_PATH) -> None:
        APP_DIR.mkdir(parents=True, exist_ok=True)
        payload = {
            "date": self.date,
            "items": [i.to_dict() for i in self.items],
            "history": self.history[-60:],
        }
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2),
                       encoding="utf-8")
        tmp.replace(path)

    # ------------------------------------------------------------------ 日期
    @staticmethod
    def today() -> str:
        return _dt.date.today().isoformat()

    def rollover(self) -> bool:
        """跨天检查。返回 True 表示发生了结算（调用方可以顺手 save）。"""
        today = self.today()
        if self.date == today:
            return False
        stats = self.stats()
        self.history.append({
            "date": self.date or today,
            "done": stats.done,
            "total": stats.total,
        })
        self.items = [TaskItem(text=i.text, done=False) for i in self.items if not i.done]
        self.date = today
        return True

    # ------------------------------------------------------------------ 操作
    def add(self, text: str) -> None:
        text = (text or "").strip()
        if text:
            self.items.append(TaskItem(text=text))

    def toggle(self, index: int) -> None:
        if 0 <= index < len(self.items):
            self.items[index].done = not self.items[index].done

    def remove(self, index: int) -> None:
        if 0 <= index < len(self.items):
            del self.items[index]

    def clear_done(self) -> None:
        self.items = [i for i in self.items if not i.done]

    def stats(self) -> Stats:
        return Stats(done=sum(1 for i in self.items if i.done), total=len(self.items))

    def summary_line(self) -> str:
        s = self.stats()
        if s.total == 0:
            return "今天还没安排任务"
        if s.all_done:
            return f"今天 {s.total} 项任务全部完成，太棒了"
        return f"完成 {s.done}/{s.total} 项，还有 {s.pending} 项"
