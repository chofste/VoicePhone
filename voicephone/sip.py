"""Drive baresip over its ctrl_tcp module (netstring-framed JSON).

baresip setup (~/.baresip/config), enable:
    module    ctrl_tcp.so
    ctrl_tcp_listen   127.0.0.1:4444

Commands are sent as netstrings:  "<len>:<json>,"
We use: accept (answer), hangup, and dial <uri>.
Events (incoming call, established, closed) arrive the same way.

If baresip is not reachable, SipClient runs in MOCK mode and just logs –
so the rest of the app can be developed without telephony hardware.
"""

from __future__ import annotations

import json
import logging
import socket
import threading
from typing import Callable, Optional

log = logging.getLogger("sip")


def _netstring_encode(payload: str) -> bytes:
    raw = payload.encode("utf-8")
    return f"{len(raw)}:".encode() + raw + b","


class _NetstringReader:
    """Incrementally decode netstrings from a byte stream."""

    def __init__(self):
        self.buf = b""

    def feed(self, data: bytes):
        self.buf += data
        out = []
        while True:
            if b":" not in self.buf:
                break
            length_str, rest = self.buf.split(b":", 1)
            if not length_str.isdigit():
                # desync; drop a byte and retry
                self.buf = self.buf[1:]
                continue
            length = int(length_str)
            if len(rest) < length + 1:
                break  # wait for more
            payload = rest[:length]
            self.buf = rest[length + 1:]  # skip trailing comma
            out.append(payload.decode("utf-8", errors="replace"))
        return out


class SipClient(threading.Thread):
    def __init__(self, host: str, port: int, on_event: Optional[Callable[[dict], None]] = None):
        super().__init__(daemon=True, name="sip")
        self.host = host
        self.port = port
        self.on_event = on_event
        self._sock: Optional[socket.socket] = None
        self._reader = _NetstringReader()
        self._stop = threading.Event()
        self.mock = False
        self.current_peer: Optional[str] = None  # caller number of active/incoming call

    # ---- lifecycle -----------------------------------------------------
    def connect(self) -> None:
        try:
            self._sock = socket.create_connection((self.host, self.port), timeout=5)
            self._sock.settimeout(1.0)
            log.info("baresip control connected at %s:%s", self.host, self.port)
        except OSError as e:
            log.warning("baresip not reachable (%s) – SIP in MOCK mode.", e)
            self.mock = True

    def stop(self) -> None:
        self._stop.set()
        if self._sock:
            try:
                self._sock.close()
            except OSError:
                pass

    def run(self) -> None:
        if self.mock or self._sock is None:
            while not self._stop.is_set():
                self._stop.wait(0.2)
            return
        while not self._stop.is_set():
            try:
                data = self._sock.recv(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            if not data:
                break
            for payload in self._reader.feed(data):
                self._handle_payload(payload)

    def _handle_payload(self, payload: str) -> None:
        try:
            msg = json.loads(payload)
        except json.JSONDecodeError:
            return
        if msg.get("event"):
            etype = msg.get("type", "")
            peer = msg.get("peeruri") or msg.get("peer")
            log.debug("sip event %s peer=%s", etype, peer)
            if etype == "CALL_INCOMING" and peer:
                self.current_peer = peer
            if etype in ("CALL_CLOSED", "CALL_HANGUP"):
                self.current_peer = None
            if self.on_event:
                self.on_event(msg)

    # ---- commands ------------------------------------------------------
    def _send(self, command: str, params: str = "") -> None:
        body = {"command": command}
        if params:
            body["params"] = params
        if self.mock or self._sock is None:
            log.info("[MOCK SIP] %s %s", command, params)
            return
        try:
            self._sock.sendall(_netstring_encode(json.dumps(body)))
            log.info("SIP cmd: %s %s", command, params)
        except OSError:
            log.exception("Failed to send SIP command %s", command)

    def accept(self) -> None:
        self._send("accept")

    def hangup(self) -> None:
        self._send("hangup")
        self.current_peer = None

    def dial(self, uri: str) -> None:
        self._send("dial", uri)
