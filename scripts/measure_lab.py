"""Measure the single-worker simulator, without accounts, adapters, or a network."""
from __future__ import annotations

from collections import Counter
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter_ns
import json
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lab"))
from engine import ACCOUNT, Engine, Event, MockChannel, REPLIES


def require(ok: bool, message: str):
    if not ok:
        raise RuntimeError(message)


def replay(count: int = 1000):
    """One local delivery and one replay per ID. No customer text is read."""
    peers = ("guest-A", "guest-B")
    templates = tuple(REPLIES)
    timings = []
    with TemporaryDirectory(prefix="reply-lab-") as sandbox:
        path = Path(sandbox) / "simulation.sqlite"
        engine = Engine(path)
        channel = MockChannel()
        engine.set_online(True)
        try:
            for index in range(count):
                peer, text = peers[index % 2], templates[index % len(templates)]
                event = Event("fixture-" + str(index), peer=peer, text=text, received=index)
                before = perf_counter_ns()
                state = engine.receive(event, index)
                result = engine.dispatch(channel, index)
                timings.append(perf_counter_ns() - before)
                require(state == "pending" and result == ["confirmed"], "Invalid state")
                require(channel.receipts[-1] == (ACCOUNT, peer, event.mid, "【自动助手】" + REPLIES[text]),
                        "Incorrect simulated destination or template")
                require(engine.receive(event, index) == "duplicate", "Redelivery accepted")
                require(engine.dispatch(channel, index) == [], "Duplicate delivery")
            require(len(channel.receipts) == count, "Unexpected receipt count")
            require(Counter(row[2] for row in engine.states()) == {"confirmed": count},
                    "Unexpected persisted states")
        finally:
            engine.close()
        size = path.stat().st_size
    require(not path.parent.exists(), "Temporary database was not cleaned up")
    timings.sort()
    return {"unique": count, "duplicate_inputs": count, "local_receipts": len(channel.receipts),
            "db_bytes_after_close": size,
            "p50_ms": round(timings[ceil(count * .50) - 1] / 1e6, 3),
            "p95_ms": round(timings[ceil(count * .95) - 1] / 1e6, 3)}


def stop_probes():
    """Time the simulated stop call and verify which deliveries can still start."""
    measures = []
    for scope in ("all", "peer"):
        for point in ("idle", "queued", "in_flight"):
            with TemporaryDirectory(prefix="reply-stop-") as root:
                db = Path(root) / "stop.sqlite"
                e = Engine(db)
                e.set_online(True)
                before_stop = []
                after_stop = []
                elapsed = []

                def stop():
                    t0 = perf_counter_ns()
                    if scope == "all":
                        e.pause_all()
                    else:
                        e.pause_peer("guest-A")
                    elapsed.append(perf_counter_ns() - t0)
                    require(e.is_paused("guest-A"), "Target did not stop")
                    require(e.is_paused("guest-B") == (scope == "all"), "Scope drift")

                class Trap(MockChannel):
                    def deliver(self, account, peer, mid, body):
                        (after_stop if elapsed else before_stop).append((peer, mid))
                        if point == "in_flight" and not elapsed:
                            require((peer, mid, "sending") in e.states(), "In-flight record missing")
                            stop()
                        return super().deliver(account, peer, mid, body)

                chan = Trap()
                try:
                    if point == "idle":
                        stop()
                    e.receive(Event("a1"), 0)
                    e.receive(Event("a2"), 0)
                    e.receive(Event("b1", peer="guest-B"), 0)
                    if point == "queued":
                        stop()
                    e.dispatch(chan, 0)
                finally:
                    e.close()
                e = Engine(db)
                try:
                    e.set_online(True)
                    e.receive(Event("a3"), 0)
                    e.receive(Event("b2", peer="guest-B"), 0)
                    e.dispatch(chan, 0)
                    expected = [("guest-A", "a1")] if point == "in_flight" else []
                    require(before_stop == expected, "Incorrect in-flight set")
                    if expected:
                        require(("guest-A", "a1", "confirmed") in e.states(), "Lost in-flight outcome")
                    allowed = [] if scope == "all" else [("guest-B", "b1"), ("guest-B", "b2")]
                    require(after_stop == allowed, "Unexpected delivery after stop")
                    require(len(elapsed) == 1 and elapsed[0] <= 5_000_000_000, "Stop missed 5 s target")
                finally:
                    e.close()
                measures.append({"scope": scope, "point": point,
                                 "call_ms": round(elapsed[0] / 1e6, 3),
                                 "in_flight": len(before_stop), "unexpected_after": 0})
    return measures


if __name__ == "__main__":
    print(json.dumps({"synthetic_only": True, "replay": replay(), "stops": stop_probes()},
                     ensure_ascii=False, indent=2))
