"""Text-to-speech. Primary: Piper (offline, natural German). Fallback: espeak-ng."""

from __future__ import annotations

import logging
import shutil
import subprocess
import tempfile
from pathlib import Path

log = logging.getLogger("tts")


class TTS:
    def __init__(self, cfg: dict, audio_output_device=None):
        self.engine = cfg.get("engine", "piper")
        self.piper_binary = cfg.get("piper_binary", "piper")
        self.piper_model = cfg.get("piper_model", "")
        self.espeak_voice = cfg.get("espeak_voice", "de")
        self.output_device = audio_output_device
        self._resolve_engine()

    def _resolve_engine(self) -> None:
        if self.engine == "piper":
            if not (shutil.which(self.piper_binary) and self.piper_model and Path(self.piper_model).exists()):
                log.warning("Piper not available (binary/model missing) – falling back to espeak.")
                self.engine = "espeak"
        if self.engine == "espeak" and not shutil.which("espeak-ng"):
            log.warning("espeak-ng not found – TTS will only log text.")
            self.engine = "none"
        log.info("TTS engine: %s", self.engine)

    def say(self, text: str) -> None:
        log.info("SAY: %s", text)
        if self.engine == "piper":
            self._say_piper(text)
        elif self.engine == "espeak":
            self._say_espeak(text)
        # engine == "none": text already logged

    def _aplay_cmd(self, wav_path: str) -> list[str]:
        cmd = ["aplay", "-q"]
        if self.output_device is not None:
            cmd += ["-D", str(self.output_device)]
        cmd.append(wav_path)
        return cmd

    def _say_piper(self, text: str) -> None:
        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=True) as tmp:
                subprocess.run(
                    [self.piper_binary, "--model", self.piper_model, "--output_file", tmp.name],
                    input=text.encode("utf-8"),
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                subprocess.run(self._aplay_cmd(tmp.name), check=True)
        except Exception:
            log.exception("Piper failed – trying espeak.")
            self._say_espeak(text)

    def _say_espeak(self, text: str) -> None:
        if not shutil.which("espeak-ng"):
            return
        try:
            subprocess.run(["espeak-ng", "-v", self.espeak_voice, text], check=True,
                           stderr=subprocess.DEVNULL)
        except Exception:
            log.exception("espeak failed.")
