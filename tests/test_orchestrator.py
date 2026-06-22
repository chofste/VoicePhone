"""Integration tests for the call state machine, all in mock mode (no hardware).

The microphone is stubbed with a scripted list of phrases Oma "says"; TTS and
SIP commands are captured so we can assert on what the phone announced and did.
"""

import logging

import pytest

from oma_telefon.config import Config, DEFAULTS, _deep_merge
from oma_telefon import app as appmod

logging.disable(logging.CRITICAL)


class FakeContacts:
    def name_for_number(self, num, *a, **k):
        return "Anna" if num.endswith("111111") else None

    def number_for_name(self, spoken):
        return "+4930111111" if "anna" in spoken else None

    def all_names(self):
        return ["anna"]


@pytest.fixture
def phone():
    cfg = Config(_deep_merge(DEFAULTS, {
        "fritzbox": {"host": "mock"},
        "wakeword": {"enabled": False},
        "button": {"enabled": False},
    }))
    a = appmod.OmaTelefon(cfg)
    a.contacts = FakeContacts()
    a.sip.connect()  # no baresip -> mock mode

    a._said = []
    a._sip_cmds = []
    a._heard = []
    a.tts.say = lambda t: a._said.append(t)
    a.stt.listen_for_command = lambda timeout_s=12: a._heard.pop(0) if a._heard else ""
    a.sip.accept = lambda: a._sip_cmds.append("accept")
    a.sip.hangup = lambda: a._sip_cmds.append("hangup")
    a.sip.dial = lambda uri: a._sip_cmds.append(("dial", uri))
    return a


def test_known_caller_accept(phone):
    phone._heard[:] = ["annehmen"]
    phone._handle_ring("04930111111")
    phone._ring_thread.join(2)
    assert phone.state == "IN_CALL"
    assert "accept" in phone._sip_cmds
    assert any("Anna" in s for s in phone._said)


def test_unknown_caller_reject(phone):
    phone._heard[:] = ["ablehnen"]
    phone._handle_ring("04930999999")
    phone._ring_thread.join(2)
    assert "hangup" in phone._sip_cmds
    assert phone.state == "IDLE"
    assert any("unbekannte" in s.lower() for s in phone._said)


def test_button_while_ringing_picks_up(phone):
    phone.state = "RINGING"
    phone._on_trigger()
    assert "accept" in phone._sip_cmds
    assert phone.state == "IN_CALL"


def test_outbound_by_name(phone):
    phone._heard[:] = ["ruf anna an"]
    phone._outbound_dialogue()
    assert ("dial", "030111111") in phone._sip_cmds
    assert any("Anna" in s for s in phone._said)


def test_outbound_unknown_name(phone):
    phone._heard[:] = ["ruf bürgermeister an"]
    phone._outbound_dialogue()
    assert phone._sip_cmds == []
    assert any("kenne" in s.lower() for s in phone._said)
