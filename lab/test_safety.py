"""Delivery boundary tests using only synthetic events and in-memory SQLite."""
import sqlite3
import unittest
from unittest.mock import patch

if __package__:
    from . import engine
else:
    import engine

Engine, Event, MockChannel = engine.Engine, engine.Event, engine.MockChannel
A, B = "guest-A", "guest-B"


class SafetyTests(unittest.TestCase):
    def setUp(self):
        self.db = Engine()
        self.db.set_online(True)
        self.addCleanup(self.db.close)
        self.inbox = MockChannel()

    def test_offline_stop_remains_in_force_after_reconnect(self):
        self.db.set_online(False)
        self.assertEqual(self.db.receive(Event("stop", text="退订"), 0), "paused")
        self.db.set_online(True)
        self.assertEqual(self.db.receive(Event("later"), 1), "paused")
        self.assertEqual(self.db.dispatch(self.inbox, 1), [])

    def test_late_stop_cancels_only_its_own_chat(self):
        for peer in (A, B):
            self.db.receive(Event("same", peer=peer, received=180), 180)
        stop = Event("stop", text="停止跟进！", received=0)
        self.assertEqual(self.db.receive(stop, 180), "paused")
        self.assertEqual(self.db.receive(stop, 181), "duplicate")
        self.assertEqual(self.db.dispatch(self.inbox, 181), ["confirmed"])
        self.assertEqual([r[1] for r in self.inbox.receipts], [B])
        self.assertIn((A, "same", "cancelled"), self.db.states())

    def test_stop_cancels_pending_handoff(self):
        unknown = Event("unknown", text="有特殊优惠吗？")
        self.assertEqual(self.db.receive(unknown, 0), "handoff")
        self.assertEqual(self.db.receive(Event("stop", text="不用再发了"), 1), "paused")
        self.assertIn((A, "unknown", "cancelled"), self.db.states())
        self.assertEqual(self.db.dispatch(self.inbox, 1), [])
        self.assertFalse(self.inbox.receipts)

    def test_replayed_id_cannot_hide_a_stop_request(self):
        self.db.receive(Event("reused"), 0)
        self.assertEqual(self.db.receive(Event("reused", text="退订"), 1), "duplicate")
        self.assertEqual(self.db.receive(Event("later"), 2), "paused")
        self.assertEqual(self.db.dispatch(self.inbox, 2), [])

    def test_only_in_scope_customer_text_can_pause(self):
        self.db.receive(Event("normal"), 0)
        for kwargs in ({"kind": "echo"}, {"kind": "friend"}, {"kind": "read"},
                       {"scope": "group"}, {"account": "other"}, {"peer": "other"}):
            event = Event("stop", text="退订", **kwargs)
            self.assertIn(self.db.receive(event, 1), {"outside", "notice"})
        self.assertEqual(self.db.dispatch(self.inbox, 1), ["confirmed"])
        self.assertEqual(self.inbox.receipts[0][1], A)

    def test_restart_preserves_opt_out_and_discards_backlog(self):
        self.db.receive(Event("stop", text="退订"), 0)
        self.db.receive(Event("queued", peer=B), 0)
        # Reopen a copy using the normal startup path, without disk fixtures.
        snapshot = sqlite3.connect(":memory:", isolation_level=None)
        self.addCleanup(snapshot.close)
        self.db.con.backup(snapshot)
        with patch.object(engine.sqlite3, "connect", return_value=snapshot):
            restarted = Engine()
        self.assertFalse(restarted.online)
        restarted.set_online(True)
        self.assertIn((B, "queued", "cancelled"), restarted.states())
        self.assertEqual(restarted.receive(Event("q"), 1), "paused")
        self.assertEqual(restarted.receive(Event("q", peer=B), 1), "pending")
        self.assertEqual(restarted.dispatch(self.inbox, 1), ["confirmed"])
        self.assertEqual([r[1] for r in self.inbox.receipts], [B])

    def test_staff_takeover_preserves_submitted_result(self):
        db = self.db

        class Takeover(MockChannel):
            def deliver(self, account, peer, mid, body):
                db.receive(Event("staff", kind="staff", peer=peer), 1)
                return super().deliver(account, peer, mid, body)

        db.receive(Event("first"), 0)
        db.receive(Event("second"), 0)
        inbox = Takeover()
        self.assertEqual(db.dispatch(inbox, 1), ["confirmed"])
        self.assertEqual(db.states(), [(A, "first", "confirmed"), (A, "second", "cancelled")])
        self.assertEqual(db.receive(Event("later"), 2), "paused")
        self.assertEqual(len(inbox.receipts), 1)

    def test_nested_dispatch_cannot_race_a_lost_ack(self):
        db, nested = self.db, MockChannel()

        class Reentrant(MockChannel):
            def deliver(self, *args):
                db.dispatch(nested, 1)
                return super().deliver(*args)

        db.receive(Event("first"), 0)
        db.receive(Event("second"), 0)
        inbox = Reentrant(lose_ack=True)
        self.assertEqual(db.dispatch(inbox, 1), ["uncertain"])
        self.assertEqual(db.states(), [(A, "first", "uncertain"), (A, "second", "cancelled")])
        self.assertFalse(nested.receipts)
        self.assertEqual(len(inbox.receipts), 1)

    def test_invalid_metadata_cannot_trigger_an_ack(self):
        for event in (Event(3), Event("a", text=None), Event("b", text=" "),
                      Event("c", kind=[]), Event("d", received=True), Event("e", received=2**64)):
            self.assertEqual(self.db.receive(event, 0), "malformed")
        self.assertEqual(self.db.receive(Event("f", peer=[]), 0), "outside")
        self.assertFalse(self.db.states())
        self.db.receive(Event("valid"), 1)
        self.assertEqual(self.db.receive(Event("", text="退订"), 1), "malformed")
        self.assertEqual(self.db.receive(Event("later"), 2), "paused")
        self.db.receive(Event("queued", peer=B), 1)
        self.assertEqual(self.db.receive(Event("\ud800", peer=B, kind="staff"), 2), "malformed")
        self.assertEqual(self.db.receive(Event("later", peer=B), 2), "paused")
        self.assertEqual(self.db.dispatch(self.inbox, 2), [])

    def test_unknown_router_result_suppresses_automatic_delivery(self):
        self.db.receive(Event("first"), 0)
        with patch.object(engine, "classify", return_value="UNEXPECTED"):
            self.assertEqual(self.db.receive(Event("bad"), 1), "malformed")
        self.assertEqual(self.db.receive(Event("later"), 2), "paused")
        self.db.receive(Event("first", peer=B), 1)
        with patch.object(engine, "classify", side_effect=RuntimeError):
            self.assertEqual(self.db.receive(Event("bad", peer=B), 2), "malformed")
        self.assertEqual(self.db.receive(Event("later", peer=B), 2), "paused")
        self.assertEqual(self.db.dispatch(self.inbox, 2), [])


if __name__ == "__main__":
    unittest.main()
