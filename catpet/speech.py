"""语音播报：优先 SAPI（系统自带，零依赖），失败时退回 PowerShell System.Speech。

对外只暴露 :class:`Speaker`：``say()`` 永不阻塞界面线程。
"""
from __future__ import annotations

import base64
import logging
import queue
import subprocess
import threading

log = logging.getLogger(__name__)

_PURGE = 3          # SpeechVoiceSpeakFlags: 3 = Async | PurgeBeforeSpeak
_SYNC = 0
_ASYNC = 1


class Speaker:
    """串行念稿的语音通道。同一时刻只有一句话在念，后来的排队等。"""

    def __init__(self, enabled: bool = True, rate: int = 0, volume: int = 90,
                 voice_name: str = ""):
        self.enabled = enabled
        self.rate = rate
        self.volume = volume
        self.voice_name = voice_name
        self._queue: "queue.Queue[str]" = queue.Queue()
        self._voice = None
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._backend = "sapi"
        self._closed = False
        self._speaking = False

    # ------------------------------------------------------------------ 公共
    def say(self, text: str, *, interrupt: bool = False) -> None:
        """把一句话交给后台线程朗读。"""
        text = (text or "").strip()
        if not self.enabled or not text or self._closed:
            return
        if interrupt:
            self.stop()
        self._ensure_thread()
        # 队列太满时丢掉旧消息，避免猫话痨堵住
        while self._queue.qsize() > 6:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break
        self._queue.put(text)

    def say_blocking(self, text: str, timeout: float = 6.0) -> None:
        """同步朗读（关机道别用，能等就等一会儿）。"""
        text = (text or "").strip()
        if not self.enabled or not text:
            return
        done = threading.Event()
        self._ensure_thread()
        self._queue.put(text)
        timer = threading.Timer(timeout, done.set)
        timer.daemon = True
        timer.start()
        # 等队列被消费掉（轮询，避免持有锁）
        while not self._queue.empty() and not done.is_set():
            done.wait(0.1)
        done.wait(0.2)
        timer.cancel()

    def stop(self) -> None:
        while True:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                break
        if self._voice is not None:
            try:
                self._voice.Speak("", _PURGE)
            except Exception:                                   # noqa: BLE001
                pass

    def busy(self) -> bool:
        """还有话没说完（关机道别时用来等它念完）。"""
        return self._speaking or not self._queue.empty()

    def close(self) -> None:
        self._closed = True
        self.stop()

    def apply_settings(self, *, enabled: bool, rate: int, volume: int,
                       voice_name: str = "") -> None:
        self.enabled = enabled
        self.rate = max(-10, min(10, int(rate)))
        self.volume = max(0, min(100, int(volume)))
        if voice_name != self.voice_name:
            self.voice_name = voice_name
            with self._lock:
                self._voice = None          # 下次朗读时重新挑声音

    # ------------------------------------------------------------------ 内部
    def _ensure_thread(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run, name="catpet-voice",
                                        daemon=True)
        self._thread.start()

    def _run(self) -> None:
        try:
            import pythoncom
            pythoncom.CoInitialize()
        except Exception:                                       # noqa: BLE001
            pass
        while not self._closed:
            try:
                text = self._queue.get(timeout=0.5)
            except queue.Empty:
                continue
            self._speaking = True
            try:
                self._speak_now(text)
            except Exception:                                   # noqa: BLE001
                log.exception("SAPI 朗读失败，改用 PowerShell")
                self._backend = "powershell"
                try:
                    self._speak_powershell(text)
                except Exception:                               # noqa: BLE001
                    log.exception("后备语音也失败，静音运行")
            finally:
                self._speaking = False

    def _get_voice(self):
        with self._lock:
            if self._voice is not None:
                return self._voice
            import win32com.client
            voice = win32com.client.Dispatch("SAPI.SpVoice")
            tokens = voice.GetVoices()
            chosen = None
            want = (self.voice_name or "").strip()
            for i in range(tokens.Count):
                tok = tokens.Item(i)
                desc = tok.GetDescription()
                if want and want.lower() in desc.lower():
                    chosen = tok
                    break
                if not want and chosen is None:
                    if "Chinese" in desc or "中文" in desc:
                        chosen = tok
            if chosen is not None:
                try:
                    voice.Voice = chosen
                except Exception:                               # noqa: BLE001
                    pass
            self._voice = voice
            return voice

    def _speak_now(self, text: str) -> None:
        voice = self._get_voice()
        voice.Rate = max(-10, min(10, int(self.rate)))
        voice.Volume = max(0, min(100, int(self.volume)))
        # 用同步朗读：本来就在后台线程里，念完才继续取下一条，
        # busy() 才能准确反映"还有话没说完"。
        voice.Speak(text, _SYNC)

    @staticmethod
    def _speak_powershell(text: str) -> None:
        safe = text.replace("'", "''")
        script = (
            "Add-Type -AssemblyName System.Speech;"
            "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
            f"$s.Speak('{safe}')"
        )
        encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
        flags = 0x08000000 if hasattr(subprocess, "CREATE_NO_WINDOW") else 0
        subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
            creationflags=flags, timeout=20,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
