"""Load configuration from config.yaml with sane defaults."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import yaml

DEFAULTS: dict[str, Any] = {
    "language": "de",  # spoken language (see oma_telefon/messages.py)
    "fritzbox": {"host": "192.168.178.1", "callmonitor_port": 1012},
    "sip": {"ctrl_host": "127.0.0.1", "ctrl_port": 4444},
    "tts": {
        "engine": "piper",
        "piper_binary": "piper",
        "piper_model": "",
        "espeak_voice": "de",
    },
    "stt": {"vosk_model": "", "input_device": None, "sample_rate": 16000},
    "wakeword": {"enabled": True, "phrase": "hey telefon", "model_path": None},
    "button": {"enabled": True, "gpio_pin": 17, "pull_up": True},
    "audio": {
        "output_device": None,
        "ring_announce_repeats": 2,
        "listen_timeout_s": 12,
    },
    "dialing": {"country_prefix": "+49", "national_prefix": "0"},
    "logging": {"level": "INFO"},
}


def _deep_merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


class Config:
    def __init__(self, data: dict[str, Any]):
        self._data = data

    def __getitem__(self, key: str) -> Any:
        return self._data[key]

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, default)

    @classmethod
    def load(cls, path: str | Path = "config.yaml") -> "Config":
        path = Path(path)
        user = {}
        if path.exists():
            user = yaml.safe_load(path.read_text()) or {}
        else:
            logging.warning("%s not found – using defaults.", path)
        return cls(_deep_merge(DEFAULTS, user))

    def setup_logging(self) -> None:
        level = getattr(logging, str(self["logging"]["level"]).upper(), logging.INFO)
        logging.basicConfig(
            level=level,
            format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
            datefmt="%H:%M:%S",
        )
