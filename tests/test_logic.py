"""Pure-logic unit tests (no hardware, no optional deps needed except PyYAML)."""

from oma_telefon.callmonitor import parse_line
from oma_telefon.contacts import normalise_number
from oma_telefon.stt import interpret
from oma_telefon.sip import _netstring_encode, _NetstringReader
from oma_telefon.app import to_dialable, speak_number
from oma_telefon.messages import Messages


def test_callmonitor_ring():
    ev = parse_line("17.06.26 10:11:12;RING;0;04930111111;04930222222;SIP0;")
    assert ev.kind == "RING"
    assert ev.caller == "04930111111"
    assert ev.called == "04930222222"


def test_callmonitor_other_and_garbage():
    assert parse_line("x;DISCONNECT;0;35;").kind == "DISCONNECT"
    assert parse_line("x;CONNECT;0;3;049;").kind == "CONNECT"
    assert parse_line("garbage") is None
    assert parse_line("") is None


def test_normalise_number():
    assert normalise_number("030 / 123-456") == "+4930123456"
    assert normalise_number("0171 999") == "+49171999"
    assert normalise_number("+49 151 222") == "+49151222"
    assert normalise_number("0049 30 1") == "+49301"


def test_intent_accept_reject_voicemail():
    assert interpret("annehmen").kind == "accept"
    assert interpret("ja bitte").kind == "accept"
    assert interpret("nein danke").kind == "reject"
    assert interpret("auflegen").kind == "reject"
    assert interpret("anrufbeantworter bitte").kind == "voicemail"
    assert interpret("").kind == "none"
    assert interpret("das wetter ist schoen").kind == "none"


def test_intent_call_target_extraction():
    assert interpret("ruf anna an").target == "anna"
    assert interpret("rufe doktor müller an").target == "doktor müller"
    assert interpret("wähle mal die anna an").target == "anna"


def test_netstring_roundtrip():
    reader = _NetstringReader()
    blob = _netstring_encode('{"command":"accept"}') + _netstring_encode('{"a":1}')
    assert reader.feed(blob) == ['{"command":"accept"}', '{"a":1}']


def test_netstring_partial_feed():
    reader = _NetstringReader()
    blob = _netstring_encode('{"command":"accept"}')
    assert reader.feed(blob[:3]) == []
    assert reader.feed(blob[3:]) == ['{"command":"accept"}']


def test_dialing_helpers():
    assert to_dialable("+4930123") == "030123"
    assert to_dialable("030123") == "030123"
    assert speak_number("0171/99 88") == "0 1 7 1 9 9 8 8"


def test_messages_languages():
    de = Messages("de")
    en = Messages("en")
    assert de.get("call_from", name="Anna") == "Anruf von Anna."
    assert en.get("call_from", name="Anna") == "Call from Anna."
    # unknown language falls back to German
    assert Messages("xx").language == "de"
    # missing key returns the key itself instead of raising
    assert de.get("nonexistent") == "nonexistent"
