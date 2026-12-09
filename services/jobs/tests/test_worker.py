import asyncio

from jobs.worker import HEARTBEAT_KEY, WorkerSettings, echo, heartbeat


class FakeRedis:
    def __init__(self):
        self.data = {}

    async def set(self, key, value, ex=None):
        self.data[key] = value


def test_heartbeat_writes_timestamp():
    r = FakeRedis()
    ts = asyncio.run(heartbeat({"redis": r}))
    assert r.data[HEARTBEAT_KEY] == ts


def test_echo():
    assert asyncio.run(echo({}, {"a": 1})) == {"ok": True, "payload": {"a": 1}}


def test_worker_registers_functions():
    names = {f.__name__ for f in WorkerSettings.functions}
    assert {"echo", "heartbeat"} <= names
