"""One employee, synthetic external chats only. Python 3.10+, standard library."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import sqlite3
from threading import RLock
from typing import Protocol

if __package__:
    from .routing import classify
else:
    from routing import classify

ACCOUNT = "staff-demo"
CUSTOMERS = frozenset({"guest-A", "guest-B"})
REPLIES = {
    "资料怎么领": "你想看哪一期的资料？发标题或关键词就可以，我会按主题查找公开资料。",
    "链接打不开": "请先告诉我是页面打不开、提示无权限，还是内容已下线。发提示文字就好，请不要发送密码或验证码。",
    "需要什么资料": "你想办理哪一步？请只描述需求，个人证件和账户信息请通过公司指定的安全渠道提交。",
}
HANDOFF = "已收到，这个问题需要本人核实。我是自动助手，这里先不作具体答复。"


def _valid_tick(value: int) -> bool:
    """Only non-negative SQLite integers are valid simulation timestamps."""
    return type(value) is int and 0 <= value < 2**63


def _valid_mid(value: str) -> bool:
    if not isinstance(value, str) or not value.strip() or "\0" in value:
        return False
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


@dataclass(frozen=True)
class Event:
    """Normalized test event. A recall uses the original message ID as mid."""
    mid: str
    peer: str = "guest-A"
    kind: str = "inbound"
    text: str = "资料怎么领？"
    account: str = ACCOUNT
    scope: str = "external_dm"
    # Origin timestamp in the test clock. The fixture adapter, not the customer,
    # supplies identity, scope, direction, message ID and timestamp.
    received: int = 0


class Channel(Protocol):
    """An acknowledged write must relate to this account, peer and message."""
    def deliver(self, account: str, peer: str, mid: str, body: str) -> bool: ...


class MockChannel:
    """A simulated customer inbox in memory. There is no external sender."""
    def __init__(self, lose_ack: bool = False):
        self.receipts: list[tuple[str, str, str, str]] = []
        self.lose_ack = lose_ack

    def deliver(self, account: str, peer: str, mid: str, body: str) -> bool:
        if account != ACCOUNT or peer not in CUSTOMERS:
            raise ValueError("unknown synthetic recipient")
        self.receipts.append((account, peer, mid, body))
        if self.lose_ack:
            raise TimeoutError("simulated lost acknowledgement")
        return True


class Engine:
    """One processing worker per database. A control thread may pause and inspect.

    Only pause_all, pause_peer, is_paused and states are control-thread APIs.
    Join the worker before closing. Never access the connection concurrently.
    """
    def __init__(self, path: str | Path = ":memory:", max_age: int = 120):
        self._db_lock = RLock()
        self.con = sqlite3.connect(path, isolation_level=None, timeout=0.5,
                                   check_same_thread=False)
        # Python 3.10 reports DB-API level 1 even for a serialized SQLite build.
        if sqlite3.threadsafety != 3:
            try:
                serialized = self.con.execute(
                    "SELECT sqlite_compileoption_used('THREADSAFE=1')"
                ).fetchone()[0]
            except sqlite3.Error:
                serialized = False
            if not serialized:
                self.con.close()
                raise RuntimeError("The control thread requires a serialized SQLite build")
        self.con.row_factory = sqlite3.Row
        self.max_age = max_age
        self.online = False
        self._dispatching = False
        self.con.executescript("""
        CREATE TABLE IF NOT EXISTS held(peer TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS controls(name TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS msgs(
            account TEXT,peer TEXT,mid TEXT,stamp INTEGER,status TEXT,answer TEXT,
            PRIMARY KEY(account,peer,mid));
        CREATE INDEX IF NOT EXISTS ready ON msgs(status, stamp);
        """)
        # Restart cannot determine whether the peer saw an in-flight message.
        with self.tx():
            self.con.execute("UPDATE msgs SET status='uncertain' WHERE status='sending'")
            self.con.execute("INSERT OR IGNORE INTO held SELECT peer FROM msgs WHERE status='uncertain'")
            self.con.execute("UPDATE msgs SET status='cancelled' WHERE status='pending'")

    @contextmanager
    def _locked(self):
        # A timeout reports failure to the caller. It is never a stop receipt.
        if not self._db_lock.acquire(timeout=1.0):
            raise TimeoutError("simulation state lock unavailable")
        try:
            yield
        finally:
            self._db_lock.release()

    @contextmanager
    def tx(self):
        with self._locked():
            self.con.execute("BEGIN IMMEDIATE")
            try:
                yield
                self.con.commit()
            except BaseException:
                self.con.rollback()
                raise

    def close(self):
        with self._locked():
            if self._dispatching:
                raise RuntimeError("join the processing worker before closing")
            self.con.close()

    def _pause(self, peer: str):
        self.con.execute("INSERT OR IGNORE INTO held VALUES(?)", (peer,))
        self.con.execute("UPDATE msgs SET status='cancelled' WHERE peer=? AND status='pending'", (peer,))

    def pause_all(self) -> None:
        """Latch this experiment off. In-flight submissions still need a result."""
        with self.tx():
            self.con.execute("INSERT OR IGNORE INTO controls VALUES('pause_all')")
            self.con.execute("UPDATE msgs SET status='cancelled' WHERE status='pending'")

    def pause_peer(self, peer: str) -> None:
        """Stop one known chat, cancelling even a queued handoff notice."""
        if not isinstance(peer, str) or peer not in CUSTOMERS:
            raise ValueError("unknown synthetic recipient")
        with self.tx():
            self._pause(peer)

    def is_paused(self, peer: str | None = None) -> bool:
        """Without a peer, report only the global latch. Otherwise include chat holds."""
        if peer is not None and (not isinstance(peer, str) or peer not in CUSTOMERS):
            raise ValueError("unknown synthetic recipient")
        with self._locked():
            return self.con.execute("""
                SELECT 1 FROM controls WHERE name='pause_all'
                UNION ALL SELECT 1 FROM held WHERE peer=? LIMIT 1
                """, (peer,)).fetchone() is not None

    def set_online(self, online: bool):
        self.online = online is True
        if not self.online:
            with self.tx():
                self.con.execute("UPDATE msgs SET status='cancelled' WHERE status='pending'")

    def receive(self, e: Event, now: int) -> str:
        if not isinstance(e, Event) or not isinstance(e.kind, str):
            return "malformed"
        if (e.account != ACCOUNT or not isinstance(e.peer, str)
                or e.peer not in CUSTOMERS or e.scope != "external_dm"):
            return "outside"
        if e.kind in {"friend", "read", "echo"}:
            return "notice"
        if e.kind not in {"recall", "inbound", "staff"}:
            return "malformed"
        route = None
        if e.kind == "inbound":
            if not isinstance(e.text, str) or not e.text.strip():
                return "malformed"
            try:
                route = classify(e.text)
            except Exception:
                # An unavailable router must not let an earlier answer through.
                with self.tx():
                    self._pause(e.peer)
                return "malformed"
        key = (e.account, e.peer, e.mid)
        with self.tx():
            # A stop request can revoke a queued reply, including a handoff
            # notice. Identity is required to pause, freshness is not.
            if route == "STOP" or e.kind == "staff":
                self._pause(e.peer)
            if not _valid_mid(e.mid) or not _valid_tick(now):
                return "malformed"
            if e.kind == "staff":
                return "manual"
            if e.kind == "recall":
                # A tombstone also prevents a late first copy from creating a reply.
                self.con.execute("""INSERT INTO msgs VALUES (?,?,?,?,'recalled','')
                    ON CONFLICT(account,peer,mid) DO UPDATE SET
                    status='recalled',answer='' WHERE msgs.status='pending'""", (*key, now))
                return "recall_seen"
            if not _valid_tick(e.received):
                return "malformed"
            if self.con.execute("SELECT 1 FROM msgs WHERE account=? AND peer=? AND mid=?",key).fetchone():
                return "duplicate"
            state, answer = "pending", ""
            if route == "STOP":
                state = "paused"
            elif not self.online:
                state = "offline"
            elif not 0 <= now - e.received <= self.max_age:
                state = "stale"
            elif self.is_paused(e.peer):
                state = "paused"
            elif route == "HUMAN":
                # At most one acknowledgement of an unknown question per chat.
                self._pause(e.peer)
                answer = HANDOFF
            elif isinstance(route, str) and route in REPLIES:
                answer = "【自动助手】" + REPLIES[route]
            else:
                # Never turn a routing contract violation into a customer reply.
                self._pause(e.peer)
                return "malformed"
            self.con.execute("INSERT INTO msgs VALUES(?,?,?,?,?,?)", (*key,e.received,state,answer))
            return "handoff" if answer == HANDOFF else state

    def dispatch(self, channel: Channel, now: int) -> list[str]:
        # An adapter can report new events while delivering. Finish recording
        # the in-flight result before attempting to send another message.
        with self._locked():
            if self._dispatching or not _valid_tick(now):
                return []
            self._dispatching = True
        try:
            return self._drain(channel, now)
        finally:
            with self._locked():
                self._dispatching = False

    def _drain(self, channel: Channel, now: int) -> list[str]:
        results = []
        while self.online:
            with self.tx():
                if self.is_paused():
                    break
                item = self.con.execute("SELECT rowid AS k,* FROM msgs WHERE status='pending' ORDER BY stamp,rowid LIMIT 1").fetchone()
                if not item:
                    break
                if not 0 <= now - item["stamp"] <= self.max_age:
                    self.con.execute("UPDATE msgs SET status='stale' WHERE rowid=?", (item["k"],))
                    results.append("stale")
                    continue
                # Committing 'sending' is the submission boundary. A subsequent
                # pause cannot retract it, even if the adapter has not returned.
                self.con.execute("UPDATE msgs SET status='sending' WHERE rowid=?", (item["k"],))
            # Never hold the SQLite transaction or the state lock over delivery.
            try:
                confirmed = channel.deliver(item["account"],item["peer"],item["mid"],item["answer"]) is True
            except Exception:
                # Never retry blindly. This exercise is conservative about duplicates.
                confirmed = False
            outcome = "confirmed" if confirmed else "uncertain"
            with self.tx():
                self.con.execute("UPDATE msgs SET status=? WHERE rowid=?", (outcome,item["k"]))
                if not confirmed:
                    self._pause(item["peer"])
            results.append(outcome)
        return results

    def states(self) -> list[tuple[str, str, str]]:
        with self._locked():
            return [tuple(r) for r in self.con.execute("SELECT peer,mid,status FROM msgs ORDER BY rowid")]
