"""FRITZ!Box call monitor client (TCP port 1012).

Enable once by dialing #96*5* on a connected phone.

Event lines look like (fields separated by ';'):
  17.06.26 10:11:12;RING;0;04930111111;04930222222;SIP0;
  17.06.26 10:11:20;CONNECT;0;3;04930111111;
  17.06.26 10:11:55;DISCONNECT;0;35;
  17.06.26 10:12:00;CALL;1;3;04930222222;04930333333;SIP0;   (outgoing)
"""

from __future__ import annotations

import logging
import socket
import threading
import time
from dataclasses import dataclass
from typing import Callable, Optional

log = logging.getLogger("callmonitor")


@dataclass
class CallEvent:
    kind: str                     # RING | CONNECT | DISCONNECT | CALL
    connection_id: str
    caller: Optional[str] = None  # for RING: the calling number
    called: Optional[str] = None  # for RING: which of our numbers was dialed
    raw: str = ""


def parse_line(line: str) -> Optional[CallEvent]:
    parts = line.strip().split(";")
    if len(parts) < 3:
        return None
    kind = parts[1]
    cid = parts[2]
    if kind == "RING":
        # date;RING;cid;caller;called;...
        return CallEvent("RING", cid, caller=parts[3] or None,
                         called=parts[4] if len(parts) > 4 else None, raw=line)
    if kind in ("CONNECT", "DISCONNECT", "CALL"):
        return CallEvent(kind, cid, raw=line)
    return None


class CallMonitor(threading.Thread):
    """Connects to the FRITZ!Box and pushes parsed CallEvents to a callback.

    Reconnects automatically. Set host="mock" to feed events manually in tests.
    """

    def __init__(self, host: str, port: int, on_event: Callable[[CallEvent], None]):
        super().__init__(daemon=True, name="callmonitor")
        self.host = host
        self.port = port
        self.on_event = on_event
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def feed(self, line: str) -> None:
        """Test helper: inject a raw event line as if it came from the box."""
        ev = parse_line(line)
        if ev:
            self.on_event(ev)

    def run(self) -> None:
        if self.host == "mock":
            log.info("Call monitor in MOCK mode (no FRITZ!Box connection).")
            while not self._stop.is_set():
                time.sleep(0.2)
            return

        while not self._stop.is_set():
            try:
                log.info("Connecting to call monitor %s:%s …", self.host, self.port)
                with socket.create_connection((self.host, self.port), timeout=10) as sock:
                    sock.settimeout(1.0)
                    log.info("Call monitor connected.")
                    buf = ""
                    while not self._stop.is_set():
                        try:
                            data = sock.recv(4096)
                        except socket.timeout:
                            continue
                        if not data:
                            break  # box closed connection
                        buf += data.decode("latin-1", errors="replace")
                        while "\n" in buf:
                            line, buf = buf.split("\n", 1)
                            ev = parse_line(line)
                            if ev:
                                log.debug("event: %s", ev)
                                try:
                                    self.on_event(ev)
                                except Exception:
                                    log.exception("on_event handler failed")
            except OSError as e:
                log.warning("Call monitor connection failed: %s", e)
            if not self._stop.is_set():
                time.sleep(5)  # back off before reconnecting
