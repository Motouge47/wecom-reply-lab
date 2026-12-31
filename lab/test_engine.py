import unittest
import tempfile
from pathlib import Path
from engine import Engine, Event, MockChannel, HANDOFF, REPLIES
from cases import CASES, run_case, A, B, M


class Tests(unittest.TestCase):
    def setUp(self):
        self.db = Engine()
        self.db.set_online(True)
        self.addCleanup(self.db.close)
        self.inbox = MockChannel()

    def test_nine_flows(self):
        for key in CASES:
            with self.subTest(key=key):
                self.assertTrue(run_case(key)["ok"])

    def test_deduplicated_across_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "lab.db"
            for _ in range(2):
                e = Engine(path)
                try:
                    e.set_online(True)
                    e.receive(M,0)
                    e.dispatch(self.inbox,0)
                finally:
                    e.close()
            self.assertEqual(len(self.inbox.receipts),1)

    def test_crash_after_possible_delivery(self):
        class Interrupted(MockChannel):
            def deliver(self,*args):
                super().deliver(*args)
                raise SystemExit("power outage")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "lab.db"
            sender = Interrupted()
            e = Engine(path)
            try:
                e.set_online(True)
                e.receive(M,0)
                with self.assertRaises(SystemExit):
                    e.dispatch(sender,0)
            finally:
                e.close()
            e = Engine(path)
            try:
                e.set_online(True)
                self.assertEqual(e.states()[0][-1],"uncertain")
                self.assertEqual(e.receive(M,1),"duplicate")
                self.assertEqual(e.receive(Event("new"),1),"paused")
                self.assertEqual(e.dispatch(sender,1),[])
                self.assertEqual(len(sender.receipts),1)
            finally:
                e.close()

    def test_recall_before_original(self):
        self.db.receive(Event("m1",kind="recall"),0)
        self.db.receive(M,0)
        self.assertEqual(self.db.dispatch(self.inbox,0),[])
        self.assertEqual(self.db.states(),[(A,"m1","recalled")])

    def test_timeout_is_not_confirmed(self):
        r = run_case("timeout")
        self.assertEqual(r["states"],[(A,"m1","uncertain"),(A,"m2","paused")])
        self.assertEqual(len(r["receipts"]),1)

    def test_wrong_scope_and_no_id(self):
        for e in (Event("",scope="internal"),Event("m1",peer="stranger"),Event("  "),Event("x",kind="bad")):
            self.assertIn(self.db.receive(e,0),("outside","malformed"))
        self.assertEqual(self.db.states(),[])

    def test_offline_fails_closed(self):
        self.db.set_online(False)
        self.assertEqual(self.db.receive(M,0),"offline")
        self.db.set_online(True)
        self.assertEqual(self.db.dispatch(self.inbox,1),[])
        self.assertEqual(run_case("offline")["states"],[(A,"m1","cancelled"),(A,"old","stale"),(A,"fresh","confirmed")])

    def test_stale_before_dispatch(self):
        self.db.receive(M,0)
        self.assertEqual(self.db.dispatch(self.inbox,121),["stale"])
        self.assertFalse(self.inbox.receipts)

    def test_two_conversations(self):
        r = run_case("two")["receipts"]
        self.assertEqual(r,[[A,"【自动助手】"+REPLIES["资料怎么领"]],[B,"【自动助手】"+REPLIES["链接打不开"]]])

    def test_handoff_once(self):
        self.assertEqual(run_case("unknown")["receipts"],[[A,HANDOFF]])

    def test_manual_takeover_does_not_pause_other_customer(self):
        self.db.receive(M,0)
        self.db.receive(Event("s",kind="staff"),1)
        self.db.receive(Event("followup"),1)
        self.db.receive(Event("m1",peer=B),1)
        self.db.dispatch(self.inbox,2)
        self.assertEqual([r[1] for r in self.inbox.receipts],[B])

    def test_stop_contact(self):
        self.db.receive(M,0)
        self.db.receive(Event("opt-out",text="停止跟进！"),0)
        self.assertEqual(self.db.dispatch(self.inbox,0),[])
        self.assertEqual(self.db.receive(Event("again"),1),"paused")

    def test_read_or_echo_does_not_trigger(self):
        for name in ("read","echo","friend"):
            self.db.receive(Event("m1",kind=name),0)
        self.assertEqual(self.db.dispatch(self.inbox,1),[])
        self.assertEqual(self.db.receive(M,1),"pending")

    def test_bulk_replay(self):
        for i in range(1000):
            event = Event(str(i),peer=A if i%2 else B)
            self.db.receive(event,0)
            self.db.dispatch(self.inbox,0)
            self.assertEqual(self.db.receive(event,1),"duplicate")
        self.assertEqual(len(self.inbox.receipts),1000)
        self.assertEqual(len({x[:3] for x in self.inbox.receipts}),1000)


if __name__ == "__main__":
    unittest.main()
