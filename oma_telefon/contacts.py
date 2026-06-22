"""Contact lookup: map a phone number to a spoken name, and vice versa."""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Optional

import yaml

log = logging.getLogger("contacts")


def normalise_number(raw: str, country_prefix: str = "+49", national_prefix: str = "0") -> str:
    """Reduce a number to a comparable canonical form.

    "030 / 123-456" -> "+4930123456", "0171 999" -> "+49171999".
    Anything we cannot classify is returned digits-only.
    """
    s = raw.strip()
    s = re.sub(r"[^\d+]", "", s)            # keep digits and a leading +
    if s.startswith("00"):
        s = "+" + s[2:]
    if s.startswith("+"):
        return s
    if s.startswith(national_prefix):
        return country_prefix + s[len(national_prefix):]
    return s


class Contacts:
    def __init__(self, by_number: dict[str, str], by_name: dict[str, str]):
        self._by_number = by_number          # normalised number -> name
        self._by_name = by_name              # lowercased name -> primary number

    @classmethod
    def load(
        cls,
        path: str | Path = "contacts.yaml",
        country_prefix: str = "+49",
        national_prefix: str = "0",
    ) -> "Contacts":
        path = Path(path)
        by_number: dict[str, str] = {}
        by_name: dict[str, str] = {}
        if not path.exists():
            log.warning("%s not found – no contacts loaded.", path)
            return cls(by_number, by_name)

        data = yaml.safe_load(path.read_text()) or {}
        for entry in data.get("contacts", []):
            name = str(entry.get("name", "")).strip()
            numbers = entry.get("numbers", []) or []
            if not name or not numbers:
                continue
            for i, num in enumerate(numbers):
                canon = normalise_number(str(num), country_prefix, national_prefix)
                by_number[canon] = name
                if i == 0:
                    by_name[name.lower()] = canon
        log.info("Loaded %d contacts (%d numbers).", len(by_name), len(by_number))
        return cls(by_number, by_name)

    def name_for_number(self, number: str, country_prefix="+49", national_prefix="0") -> Optional[str]:
        canon = normalise_number(number, country_prefix, national_prefix)
        return self._by_number.get(canon)

    def number_for_name(self, spoken: str) -> Optional[str]:
        """Match a spoken name loosely (substring / contained tokens)."""
        spoken = spoken.lower().strip()
        if spoken in self._by_name:
            return self._by_name[spoken]
        # loose match: any contact name fully contained in what she said
        for name, number in self._by_name.items():
            if name in spoken or spoken in name:
                return number
        return None

    def all_names(self) -> list[str]:
        return list(self._by_name.keys())
