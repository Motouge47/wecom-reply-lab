"""V17 synthetic checks. No network timing or external service is measured."""
from concurrent.futures import ThreadPoolExecutor
import sqlite3
from threading import Event as Signal
from time import perf_counter
import unittest
from unittest.mock import patch

if __package__:
    from . import engine
else:
    import engine

Engine, Event, MockChannel = engine.Engine, engine.Event, engine.MockChannel
A, B = "guest-A", "guest-B"


class ControlTests(unittest.TestCase):
    def online_db(self):
        db = Engine()
        self.addCleanup(db.close)
        self.assertFalse(db.is_paused())
        db.set_online(True)
        return db

    def check_persistence(self, db, global_stop):
        db.set_online(False)
        db.set_online(True)
        self.assertEqual(db.is_paused(), global_stop)
        self.assertTrue(db.is_paused(A))
        self.assertEqual(db.is_paused(B), global_stop)
        self.assertEqual(db.receive(Event("after-reconnect"), 2), "paused")
        # Exercise the startup path with a copy of the committed database.
        snapshot = sqlite3.connect(":memory:", isolation_level=None)
        self.addCleanup(snapshot.close)
        db.con.backup(snapshot)
        with patch.object(engine.sqlite3, "connect", return_value=snapshot):
            restarted = Engine()
        self.assertFalse(restarted.online)
        self.assertEqual(restarted.is_paused(), global_stop)
        self.assertTrue(restarted.is_paused(A))
        self.assertEqual(restarted.is_paused(B), global_stop)
        restarted.set_online(True)
        self.assertEqual(restarted.receive(Event("new"), 3), "paused")
        self.assertEqual(restarted.receive(Event("new", peer=B), 3),
                         "paused" if global_stop else "pending")
        inbox = MockChannel()
        restarted.dispatch(inbox, 3)
        self.assertEqual([(p, m) for _, p, m, _ in inbox.receipts],
                         [] if global_stop else [(B, "new")])

    def test_global_idle(self):
        db = self.online_db()
        db.pause_all()
        db.pause_all()
        self.assertTrue(db.online)
        self.assertEqual(db.receive(Event("first"), 0), "paused")
        self.assertEqual(db.receive(Event("other", peer=B), 0), "paused")
        self.check_persistence(db, True)
        self.assertFalse(self.online_db().is_paused(A))

    def test_peer_idle(self):
        db = self.online_db()
        for invalid in ("guest-other", "", None):
            with self.assertRaises(ValueError):
                db.pause_peer(invalid)
        self.assertFalse(db.is_paused(A))
        db.set_online(False)
        db.pause_peer(A)
        db.pause_peer(A)
        self.assertFalse(db.online)
        self.check_persistence(db, False)

    def test_global_queued(self):
        db = self.online_db()
        db.receive(Event("m"), 0)
        self.assertEqual(db.receive(Event("m", peer=B, text="转人工"), 0), "handoff")
        db.pause_all()
        self.assertEqual(db.dispatch(MockChannel(), 1), [])
        self.assertEqual(db.states(), [(A, "m", "cancelled"), (B, "m", "cancelled")])
        self.check_persistence(db, True)

    def test_peer_queued(self):
        db = self.online_db()
        self.assertEqual(db.receive(Event("m", text="转人工"), 0), "handoff")
        db.receive(Event("m", peer=B), 0)
        db.pause_peer(A)
        self.assertEqual(db.dispatch(MockChannel(), 1), ["confirmed"])
        self.assertEqual(db.states(), [(A, "m", "cancelled"), (B, "m", "confirmed")])
        self.check_persistence(db, False)

    def check_submitted(self, global_stop, lose_ack):
        db = self.online_db()
        for msg in (Event("sent"), Event("next"), Event("next", peer=B)):
            db.receive(msg, 0)
        observed = []

        class PauseInsideDelivery(MockChannel):
            def deliver(self, account, peer, mid, body):
                super().deliver(account, peer, mid, body)
                if mid == "sent":
                    if global_stop:
                        db.pause_all()
                    else:
                        db.pause_peer(A)
                    observed.append((db.states()[0], db.dispatch(self, 1)))
                    if lose_ack:
                        raise TimeoutError("simulated loss after stop")
                return True

        inbox = PauseInsideDelivery()
        first = "uncertain" if lose_ack else "confirmed"
        self.assertEqual(db.dispatch(inbox, 1), [first] + ([] if global_stop else ["confirmed"]))
        self.assertEqual(observed, [((A, "sent", "sending"), [])])
        self.assertEqual(db.states(), [(A, "sent", first), (A, "next", "cancelled"),
                                       (B, "next", "cancelled" if global_stop else "confirmed")])
        self.assertEqual(db.receive(Event("sent"), 2), "duplicate")
        self.assertEqual(db.dispatch(inbox, 2), [])
        self.assertEqual([r[1] for r in inbox.receipts], [A] if global_stop else [A, B])
        self.check_persistence(db, global_stop)

    def test_global_submitted(self):
        for lose_ack in (False, True):
            with self.subTest(lose_ack=lose_ack):
                self.check_submitted(True, lose_ack)

    def test_peer_submitted(self):
        for lose_ack in (False, True):
            with self.subTest(lose_ack=lose_ack):
                self.check_submitted(False, lose_ack)

    def check_blocked_delivery(self, global_stop, lose_ack):
        db = self.online_db()
        for msg in (Event("sent"), Event("next"), Event("next", peer=B)):
            db.receive(msg, 0)
        entered, release, expired = Signal(), Signal(), Signal()

        class BlockedChannel(MockChannel):
            def deliver(self, account, peer, mid, body):
                super().deliver(account, peer, mid, body)
                if mid == "sent":
                    entered.set()
                    if not release.wait(timeout=10):
                        expired.set()
                        raise TimeoutError("test did not release the adapter")
                    if lose_ack:
                        raise TimeoutError("simulated lost acknowledgement")
                return True

        inbox = BlockedChannel()
        # The test thread acts as the controller. The worker cannot finish
        # the outstanding submission until the controller releases it.
        with ThreadPoolExecutor(max_workers=1) as worker:
            pending = worker.submit(db.dispatch, inbox, 1)
            try:
                self.assertTrue(entered.wait(timeout=5))
                self.assertEqual(db.states()[0], (A, "sent", "sending"))
                start = perf_counter()
                if global_stop:
                    db.pause_all()
                else:
                    db.pause_peer(A)
                self.assertEqual(db.is_paused(), global_stop)
                self.assertTrue(db.is_paused(A))
                self.assertEqual(db.is_paused(B), global_stop)
                self.assertEqual(db.states(), [(A, "sent", "sending"),
                                               (A, "next", "cancelled"),
                                               (B, "next", "cancelled" if global_stop else "pending")])
                elapsed = perf_counter() - start
                self.assertLess(elapsed, 5)
                self.assertFalse(pending.done())
            finally:
                release.set()
            first = "uncertain" if lose_ack else "confirmed"
            self.assertEqual(pending.result(timeout=5),
                             [first] + ([] if global_stop else ["confirmed"]))
        self.assertFalse(expired.is_set())
        self.assertEqual(db.states()[0], (A, "sent", first))
        self.assertEqual(db.receive(Event("later"), 2), "paused")
        self.assertEqual(db.dispatch(inbox, 2), [])
        self.assertEqual([(p, m) for _, p, m, _ in inbox.receipts],
                         [(A, "sent")] + ([] if global_stop else [(B, "next")]))
        return elapsed

    def test_global_while_adapter_blocked(self):
        for lose_ack in (False, True):
            with self.subTest(lose_ack=lose_ack):
                self.check_blocked_delivery(True, lose_ack)

    def test_peer_while_adapter_blocked(self):
        for lose_ack in (False, True):
            with self.subTest(lose_ack=lose_ack):
                self.check_blocked_delivery(False, lose_ack)


if __name__ == "__main__":
    unittest.main()
