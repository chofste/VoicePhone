"""Spoken phrases, separated from logic so the voice language is configurable.

The phone speaks whatever ``language`` is set in config.yaml (default ``de`` so
it works for German users out of the box). Add a new language by adding a dict
below — but remember the speech *recognition* (Vosk) model and the command
keywords in ``stt.py`` must match the same language.
"""

from __future__ import annotations

import logging

log = logging.getLogger("messages")

MESSAGES: dict[str, dict[str, str]] = {
    "de": {
        "ready": "Das Telefon ist bereit.",
        "call_from": "Anruf von {name}.",
        "call_unknown": "Anruf von einer unbekannten Nummer. {digits}.",
        "call_withheld": "Anruf von einer unterdrückten Nummer.",
        "accept_or_reject": "Möchten Sie annehmen oder ablehnen?",
        "connecting": "Ich verbinde Sie.",
        "rejected": "Anruf abgelehnt.",
        "to_voicemail": "Ich leite zur Mailbox weiter.",
        "ending_call": "Gespräch wird beendet.",
        "call_ended": "Das Gespräch ist beendet.",
        "who_to_call": "Wen möchten Sie anrufen?",
        "no_name": "Ich habe keinen Namen verstanden.",
        "dont_know": "Ich kenne {name} nicht.",
        "calling": "Ich rufe {name} an.",
    },
    "en": {
        "ready": "The phone is ready.",
        "call_from": "Call from {name}.",
        "call_unknown": "Call from an unknown number. {digits}.",
        "call_withheld": "Call from a withheld number.",
        "accept_or_reject": "Would you like to answer or decline?",
        "connecting": "Connecting you now.",
        "rejected": "Call declined.",
        "to_voicemail": "Forwarding to voicemail.",
        "ending_call": "Ending the call.",
        "call_ended": "The call has ended.",
        "who_to_call": "Who would you like to call?",
        "no_name": "I did not catch a name.",
        "dont_know": "I do not know {name}.",
        "calling": "Calling {name}.",
    },
}


class Messages:
    def __init__(self, language: str = "de"):
        self.language = language if language in MESSAGES else "de"
        if language not in MESSAGES:
            log.warning("Language '%s' not available – using 'de'.", language)
        self._table = MESSAGES[self.language]

    def get(self, key: str, **kwargs) -> str:
        template = self._table.get(key, key)
        try:
            return template.format(**kwargs)
        except (KeyError, IndexError):
            return template
