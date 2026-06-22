"""Speech-to-text (offline German via Vosk) plus simple command parsing.

`listen_for_command(timeout)` records from the microphone and returns the
recognised lowercase text, or "" on timeout. `interpret(text)` maps that text
to a high-level intent.
"""

from __future__ import annotations

import json
import logging
import queue
import time
from dataclasses import dataclass
from typing import Optional

log = logging.getLogger("stt")

# German keyword sets for each intent.
ACCEPT_WORDS = {"annehmen", "ja", "abheben", "rangehen", "hallo", "abnehmen"}
REJECT_WORDS = {"ablehnen", "nein", "auflegen", "weg", "wegdrücken", "weglegen"}
VOICEMAIL_WORDS = {"mailbox", "anrufbeantworter", "nachricht", "voicemail"}
HANGUP_WORDS = {"auflegen", "schluss", "beenden", "tschüss"}
CALL_WORDS = {"ruf", "rufe", "anrufen", "telefoniere", "wähle", "wähl"}
# Filler particles to drop from a spoken name ("ruf Anna AN", "wähle BITTE …").
CALL_FILLERS = {"an", "mal", "bitte", "doch", "die", "den", "der"}


@dataclass
class Intent:
    kind: str               # accept | reject | voicemail | hangup | call | none
    target: Optional[str] = None   # for "call": the spoken name


def interpret(text: str) -> Intent:
    t = text.lower().strip()
    if not t:
        return Intent("none")
    words = set(t.split())
    if words & CALL_WORDS:
        # strip command words + filler particles; the rest is the contact name
        target = " ".join(
            w for w in t.split() if w not in CALL_WORDS and w not in CALL_FILLERS
        ).strip()
        return Intent("call", target=target or None)
    if words & VOICEMAIL_WORDS:
        return Intent("voicemail")
    if words & ACCEPT_WORDS:
        return Intent("accept")
    if words & (REJECT_WORDS | HANGUP_WORDS):
        return Intent("reject")
    return Intent("none")


class STT:
    def __init__(self, cfg: dict):
        self.model_path = cfg.get("vosk_model", "")
        self.device = cfg.get("input_device")
        self.sample_rate = int(cfg.get("sample_rate", 16000))
        self._model = None
        self._available = False
        self._init_model()

    def _init_model(self) -> None:
        try:
            from vosk import Model  # noqa: WPS433 (lazy import; optional dep)
            if not self.model_path:
                raise RuntimeError("no vosk_model path configured")
            self._model = Model(self.model_path)
            self._available = True
            log.info("Vosk model loaded: %s", self.model_path)
        except Exception as e:
            log.warning("STT unavailable (%s). Voice commands disabled.", e)

    @property
    def available(self) -> bool:
        return self._available

    def listen_for_command(self, timeout_s: float = 12.0) -> str:
        """Listen until a final result arrives or timeout. Returns recognised text."""
        if not self._available:
            return ""
        try:
            import sounddevice as sd  # noqa: WPS433
            from vosk import KaldiRecognizer
        except Exception as e:
            log.warning("sounddevice/vosk import failed: %s", e)
            return ""

        rec = KaldiRecognizer(self._model, self.sample_rate)
        q: "queue.Queue[bytes]" = queue.Queue()

        def _cb(indata, frames, time_info, status):  # noqa: ANN001
            if status:
                log.debug("audio status: %s", status)
            q.put(bytes(indata))

        deadline = time.monotonic() + timeout_s
        try:
            with sd.RawInputStream(
                samplerate=self.sample_rate,
                blocksize=8000,
                dtype="int16",
                channels=1,
                device=self.device,
                callback=_cb,
            ):
                while time.monotonic() < deadline:
                    try:
                        data = q.get(timeout=0.5)
                    except queue.Empty:
                        continue
                    if rec.AcceptWaveform(data):
                        text = json.loads(rec.Result()).get("text", "")
                        if text.strip():
                            log.info("HEARD: %s", text)
                            return text
                # timed out: return whatever partial we have
                final = json.loads(rec.FinalResult()).get("text", "")
                if final.strip():
                    log.info("HEARD (final): %s", final)
                return final
        except Exception:
            log.exception("Microphone capture failed.")
            return ""
