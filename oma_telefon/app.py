"""Orchestrator: wires the call monitor, SIP, TTS, STT and triggers together.

State machine
-------------
IDLE        nothing happening; a trigger starts an outbound call
RINGING     a call is incoming; announce caller, listen for her decision
IN_CALL     a call is connected; "auflegen" ends it

Run with:   python -m oma_telefon.app
On a dev machine (no FRITZ!Box / audio), it still starts: press ENTER to
simulate a trigger, or type a RING line to simulate an incoming call, e.g.
    ring 04930111111
"""

from __future__ import annotations

import logging
import sys
import threading

from .callmonitor import CallEvent, CallMonitor
from .config import Config
from .contacts import Contacts, normalise_number
from .messages import Messages
from .sip import SipClient
from .stt import STT, interpret
from .tts import TTS
from .wakeword import Button, WakeWord

log = logging.getLogger("app")

IDLE, RINGING, IN_CALL = "IDLE", "RINGING", "IN_CALL"


def to_dialable(canonical: str, country_prefix="+49", national_prefix="0") -> str:
    """Turn +49301234 into 0301234 for dialing through the FRITZ!Box."""
    if canonical.startswith(country_prefix):
        return national_prefix + canonical[len(country_prefix):]
    return canonical


def speak_number(number: str) -> str:
    """Render a number as separated digits so TTS reads them clearly."""
    return " ".join(ch for ch in number if ch.isdigit())


class OmaTelefon:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.dial_cfg = cfg["dialing"]
        self.audio_cfg = cfg["audio"]

        self.msg = Messages(cfg.get("language", "de"))
        self.tts = TTS(cfg["tts"], audio_output_device=self.audio_cfg.get("output_device"))
        self.stt = STT(cfg["stt"])
        self.contacts = Contacts.load(
            "contacts.yaml",
            country_prefix=self.dial_cfg["country_prefix"],
            national_prefix=self.dial_cfg["national_prefix"],
        )
        self.sip = SipClient(cfg["sip"]["ctrl_host"], cfg["sip"]["ctrl_port"],
                             on_event=self._on_sip_event)
        self.monitor = CallMonitor(cfg["fritzbox"]["host"], cfg["fritzbox"]["callmonitor_port"],
                                   on_event=self._on_call_event)

        self.state = IDLE
        self._lock = threading.Lock()
        self._ring_thread: threading.Thread | None = None

    # ---- startup -------------------------------------------------------
    def start(self) -> None:
        self.sip.connect()
        self.sip.start()
        self.monitor.start()

        Button(self.cfg["button"]["gpio_pin"], self.cfg["button"]["pull_up"],
               self._on_trigger).start() if self.cfg["button"]["enabled"] else None
        if self.cfg["wakeword"]["enabled"]:
            WakeWord(self.cfg["wakeword"].get("model_path"), self._on_trigger,
                     input_device=self.cfg["stt"].get("input_device"),
                     sample_rate=self.cfg["stt"].get("sample_rate", 16000)).start()

        self.tts.say(self.msg.get("ready"))
        log.info("Oma-Telefon started. State=%s", self.state)

    # ---- incoming calls ------------------------------------------------
    def _on_call_event(self, ev: CallEvent) -> None:
        if ev.kind == "RING":
            self._handle_ring(ev.caller or "")
        elif ev.kind == "DISCONNECT":
            self._reset_to_idle()

    def _handle_ring(self, caller: str) -> None:
        with self._lock:
            if self.state != IDLE:
                return
            self.state = RINGING
        name = self.contacts.name_for_number(
            caller, self.dial_cfg["country_prefix"], self.dial_cfg["national_prefix"]
        )
        if name:
            announce = self.msg.get("call_from", name=name)
        elif caller:
            announce = self.msg.get("call_unknown", digits=speak_number(caller))
        else:
            announce = self.msg.get("call_withheld")

        self._ring_thread = threading.Thread(
            target=self._ring_dialogue, args=(announce,), daemon=True)
        self._ring_thread.start()

    def _ring_dialogue(self, announce: str) -> None:
        repeats = int(self.audio_cfg.get("ring_announce_repeats", 2))
        timeout = float(self.audio_cfg.get("listen_timeout_s", 12))
        for i in range(repeats):
            if self.state != RINGING:
                return
            self.tts.say(announce)
            if i == 0:
                self.tts.say(self.msg.get("accept_or_reject"))
            heard = self.stt.listen_for_command(timeout_s=timeout)
            intent = interpret(heard)
            if intent.kind == "accept":
                self._accept_call()
                return
            if intent.kind == "reject":
                self._reject_call()
                return
            if intent.kind == "voicemail":
                self._to_voicemail()
                return
        # No clear answer after all repeats: leave it ringing for the FRITZ!Box
        # answering machine / other handsets; just drop back to idle locally.
        log.info("No decision heard; leaving call to the FRITZ!Box.")
        with self._lock:
            if self.state == RINGING:
                self.state = IDLE

    def _accept_call(self) -> None:
        self.tts.say(self.msg.get("connecting"))
        self.sip.accept()
        with self._lock:
            self.state = IN_CALL

    def _reject_call(self) -> None:
        self.tts.say(self.msg.get("rejected"))
        self.sip.hangup()
        self._reset_to_idle()

    def _to_voicemail(self) -> None:
        # The FRITZ!Box answering machine answers if we simply don't pick up.
        # If you prefer an immediate redirect, configure a *Rufumleitung* to the
        # AB in the FRITZ!Box and trigger it here.
        self.tts.say(self.msg.get("to_voicemail"))
        self._reset_to_idle()

    # ---- outbound (trigger -> "Ruf X an") ------------------------------
    def _on_trigger(self) -> None:
        with self._lock:
            state = self.state
        if state == RINGING:
            # A button press while ringing is the natural "pick up".
            self._accept_call()
            return
        if state == IN_CALL:
            self.tts.say(self.msg.get("ending_call"))
            self.sip.hangup()
            self._reset_to_idle()
            return
        # IDLE -> start an outbound dialogue
        threading.Thread(target=self._outbound_dialogue, daemon=True).start()

    def _outbound_dialogue(self) -> None:
        timeout = float(self.audio_cfg.get("listen_timeout_s", 12))
        self.tts.say(self.msg.get("who_to_call"))
        heard = self.stt.listen_for_command(timeout_s=timeout)
        intent = interpret(heard)
        target = intent.target if intent.kind == "call" else heard.strip()
        if not target:
            self.tts.say(self.msg.get("no_name"))
            return
        number = self.contacts.number_for_name(target)
        if not number:
            self.tts.say(self.msg.get("dont_know", name=target))
            return
        name = self.contacts.name_for_number(number) or target
        self.tts.say(self.msg.get("calling", name=name))
        self.sip.dial(to_dialable(number, self.dial_cfg["country_prefix"],
                                  self.dial_cfg["national_prefix"]))
        with self._lock:
            self.state = IN_CALL

    # ---- sip events ----------------------------------------------------
    def _on_sip_event(self, msg: dict) -> None:
        etype = msg.get("type", "")
        if etype in ("CALL_CLOSED", "CALL_HANGUP"):
            self.tts.say(self.msg.get("call_ended"))
            self._reset_to_idle()
        elif etype == "CALL_ESTABLISHED":
            with self._lock:
                self.state = IN_CALL

    def _reset_to_idle(self) -> None:
        with self._lock:
            self.state = IDLE
        log.info("State -> IDLE")

    # ---- dev console ---------------------------------------------------
    def dev_console(self) -> None:
        """Simulate triggers/rings from stdin when no hardware is present."""
        print("Dev console: [ENTER]=trigger | 'ring <nr>'=incoming | 'q'=quit")
        for line in sys.stdin:
            cmd = line.strip()
            if cmd == "q":
                break
            if cmd.startswith("ring"):
                parts = cmd.split(maxsplit=1)
                self.monitor.feed(f"00.00.00;RING;0;{parts[1] if len(parts) > 1 else ''};0;")
            else:
                self._on_trigger()


def main() -> None:
    cfg = Config.load("config.yaml")
    cfg.setup_logging()
    app = OmaTelefon(cfg)
    app.start()
    try:
        app.dev_console()
    except KeyboardInterrupt:
        pass
    finally:
        app.monitor.stop()
        app.sip.stop()
        log.info("Bye.")


if __name__ == "__main__":
    main()
