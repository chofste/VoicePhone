"""Hands-free triggers: a wake word AND a physical GPIO button.

Both call the same `on_trigger` callback so the app treats them identically.
Each part degrades gracefully: no GPIO library -> button disabled; no
openWakeWord model -> wake word disabled. On a dev machine you can also press
ENTER in the console to simulate a trigger (see app.py).
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Callable, Optional

log = logging.getLogger("wakeword")


class Button:
    def __init__(self, pin: int, pull_up: bool, on_trigger: Callable[[], None]):
        self.pin = pin
        self.pull_up = pull_up
        self.on_trigger = on_trigger
        self._device = None

    def start(self) -> bool:
        try:
            from gpiozero import Button as GpioButton  # noqa: WPS433
        except Exception as e:
            log.warning("GPIO unavailable (%s) – physical button disabled.", e)
            return False
        try:
            self._device = GpioButton(self.pin, pull_up=self.pull_up, bounce_time=0.1)
            self._device.when_pressed = self.on_trigger
            log.info("Physical button active on GPIO %d.", self.pin)
            return True
        except Exception:
            log.exception("Failed to set up GPIO button.")
            return False


class WakeWord(threading.Thread):
    def __init__(self, model_path: Optional[str], on_trigger: Callable[[], None],
                 input_device=None, sample_rate: int = 16000):
        super().__init__(daemon=True, name="wakeword")
        self.model_path = model_path
        self.on_trigger = on_trigger
        self.input_device = input_device
        self.sample_rate = sample_rate
        self._stop = threading.Event()
        self._ready = False

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        try:
            import numpy as np  # noqa: WPS433
            import sounddevice as sd  # noqa: WPS433
            from openwakeword.model import Model  # noqa: WPS433
        except Exception as e:
            log.warning("Wake word unavailable (%s) – use the button instead.", e)
            return

        try:
            model = Model(wakeword_models=[self.model_path]) if self.model_path else Model()
        except Exception:
            log.exception("Failed to load wake-word model.")
            return

        self._ready = True
        log.info("Wake word listening.")
        chunk = 1280  # 80 ms at 16 kHz, as openWakeWord expects
        try:
            with sd.InputStream(samplerate=self.sample_rate, channels=1,
                                dtype="int16", blocksize=chunk,
                                device=self.input_device) as stream:
                while not self._stop.is_set():
                    audio, _ = stream.read(chunk)
                    scores = model.predict(audio.flatten())
                    if any(score > 0.5 for score in scores.values()):
                        log.info("Wake word detected.")
                        self.on_trigger()
                        time.sleep(1.0)  # debounce
        except Exception:
            log.exception("Wake-word stream failed.")
