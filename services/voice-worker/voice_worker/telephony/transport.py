"""Call transports: how a call reaches a phone line.

* `AsteriskTransport` (CALL_TRANSPORT=asterisk): dials out through ARI on the SIM Box; audio of every
  call (in and out) arrives on our AudioSocket server.
* `FakeTransport` (CALL_TRANSPORT=fake, default): no hardware. Calls "ring" until a test or the
  "simulate answer" endpoint answers them. Used by tests and local development.
"""

import logging
from abc import ABC, abstractmethod

from voice_worker.telephony.ari import AriClient, AriError
from voice_worker.telephony.audiosocket import AudioSocketServer
from voice_worker.telephony.config import TelephonySettings

log = logging.getLogger("nida.telephony")


class TransportError(Exception):
    pass


class CallTransport(ABC):
    name = "base"

    async def start(self, attach) -> None:  # noqa: B027 - optional hook
        """attach(call_id, link) is called when a call's audio connects."""

    async def stop(self) -> None:  # noqa: B027 - optional hook
        pass

    @abstractmethod
    async def originate(self, call_id: str, device: str, number: str) -> None: ...

    @abstractmethod
    async def state(self, call_id: str) -> str | None:
        """ "ringing", "dialing", "up" or None when the channel no longer exists."""

    @abstractmethod
    async def hangup(self, call_id: str) -> None: ...

    async def health(self) -> dict:
        return {"transport": self.name, "ok": True}


def format_number(number: str, fmt: str) -> str:
    n = "".join(ch for ch in number if ch.isdigit() or ch == "+")
    if fmt == "local" and n.startswith("+966"):
        return "0" + n[4:]
    return n


class AsteriskTransport(CallTransport):
    name = "asterisk"

    def __init__(self, settings: TelephonySettings, ari: AriClient | None = None):
        self.s = settings
        self.ari = ari or AriClient(settings.ari_url, settings.ari_user, settings.ari_password)
        self.server: AudioSocketServer | None = None

    async def start(self, attach) -> None:
        self.server = AudioSocketServer(attach, self.s.audiosocket_host, self.s.audiosocket_port)
        await self.server.start()

    async def stop(self) -> None:
        if self.server:
            await self.server.stop()
        await self.ari.close()

    async def originate(self, call_id: str, device: str, number: str) -> None:
        endpoint = self.s.dial_template.format(
            device=device, number=format_number(number, self.s.dial_format)
        )
        try:
            await self.ari.originate(
                channel_id=call_id,
                endpoint=endpoint,
                context=self.s.outbound_context,
                timeout=self.s.ring_timeout_seconds,
                variables={"NIDA_CALL_ID": call_id},
            )
        except AriError as exc:
            raise TransportError(str(exc)) from exc

    async def state(self, call_id: str) -> str | None:
        try:
            ch = await self.ari.channel(call_id)
        except AriError:
            return "unknown"  # SIM Box hiccup: keep waiting, the ring timeout still applies
        if ch is None:
            return None
        st = (ch.get("state") or "").lower()
        return {"ring": "ringing", "ringing": "ringing", "up": "up"}.get(st, "dialing")

    async def hangup(self, call_id: str) -> None:
        try:
            await self.ari.hangup(call_id)
        except AriError as exc:
            log.warning("hangup %s failed: %s", call_id, exc)

    async def health(self) -> dict:
        try:
            info = await self.ari.info()
            return {"transport": self.name, "ok": True, "asterisk": (info.get("system") or {}).get("version")}
        except AriError as exc:
            return {"transport": self.name, "ok": False, "error": str(exc)}


class FakeLink:
    def __init__(self):
        self.sent: list[bytes] = []
        self.closed = False

    async def send_audio(self, frame: bytes) -> None:
        if not self.closed:
            self.sent.append(frame)

    async def close(self) -> None:
        self.closed = True


class FakeTransport(CallTransport):
    name = "fake"

    def __init__(self):
        self.attach = None
        self.originated: list[dict] = []
        self.states: dict[str, str | None] = {}
        self.hung_up: list[str] = []
        self.fail_next: str | None = None

    async def start(self, attach) -> None:
        self.attach = attach

    async def originate(self, call_id: str, device: str, number: str) -> None:
        if self.fail_next:
            msg, self.fail_next = self.fail_next, None
            raise TransportError(msg)
        self.originated.append({"call_id": call_id, "device": device, "number": number})
        self.states[call_id] = "ringing"

    async def state(self, call_id: str) -> str | None:
        return self.states.get(call_id)

    async def hangup(self, call_id: str) -> None:
        self.hung_up.append(call_id)
        self.states[call_id] = None

    async def answer(self, call_id: str):
        """Simulate the customer picking up: returns (session, link) or (None, link) if refused."""
        link = FakeLink()
        self.states[call_id] = "up"
        session = await self.attach(call_id, link)
        return session, link

    def reject(self, call_id: str) -> None:
        """Simulate no answer / busy: the channel disappears."""
        self.states[call_id] = None


def make_transport(settings: TelephonySettings) -> CallTransport:
    if settings.transport == "asterisk":
        return AsteriskTransport(settings)
    return FakeTransport()
