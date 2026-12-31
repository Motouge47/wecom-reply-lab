"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
require("./state.js");
const createDesk = globalThis.createDesk;

function chat(id, status, extras = {}) {
  return {
    id, name: "访客 " + id, source: "视频号", tags: ["测试"], status,
    unread: 0, pinned: false, messages: [], note: "", ...extras
  };
}

function example() {
  return createDesk([
    chat("W", "waiting", { pending: "过期回答", unread: 2, tags: ["入门"] }),
    chat("A", "auto", { source: "演示网页", pending: "待发内容", pinned: true }),
    chat("M", "manual", { messages: [{ role: "user", text: "试试表格", time: "09:10" }] }),
    chat("U", "uncertain", { pinned: true }),
    chat("S", "stopped", { unread: 1 }),
    chat("C", "closed")
  ]);
}

function rejected(d, id, op, value) {
  const before = structuredClone(d.chats);
  const r = d.act(id, op, value);
  assert.equal(r.ok, false);
  assert.ok(r.reason.length);
  assert.deepEqual(d.chats, before);
}

test("seed is detached, custom fields survive and reset restores a fresh copy", () => {
  const raw = [chat("W", "waiting", { meta: { nested: [1] } })];
  const d = createDesk(raw);
  raw[0].meta.nested[0] = 2;
  const c = d.find("W");
  assert.deepEqual(c.meta.nested, [1]);
  d.pause();
  d.act("W", "take");
  d.act("W", "note", "虚构备注");
  d.reset();
  assert.equal(d.paused, false);
  assert.notEqual(d.find("W"), c);
  assert.deepEqual(d.chats, [chat("W", "waiting", { meta: { nested: [1] } })]);
});

test("duplicate identity and unknown status are rejected", () => {
  assert.throws(() => createDesk([chat("A", "auto"), chat("A", "manual")]), TypeError);
  assert.throws(() => createDesk([chat("A", "none")]), TypeError);
});

test("list filters preserve references, stable pinned order and original seed order", () => {
  const d = example();
  const ids = (filter, query) => d.list(filter, query).map(c => c.id).join("");
  assert.equal(ids(), "AUWMSC");
  assert.equal(ids("unread"), "WS");
  assert.equal(ids("attention"), "UW");
  assert.equal(ids("auto"), "A");
  assert.equal(ids("all", " 访客 ｗ "), "W");
  assert.equal(ids("waiting", "入门"), "W");
  assert.equal(ids("all", "网页"), "A");
  assert.equal(ids("all", "表格"), "M");
  assert.equal(ids("unread", "表格"), "");
  assert.equal(ids("nonsense"), "");
  assert.equal(d.list()[0], d.find("A"));
  d.act("W", "pin");
  assert.equal(ids(), "WAUMSC");
  assert.equal(d.chats.map(c => c.id).join(""), "WAMUSC");
});

test("read, unread, pin, notes and tags are confined to one chat", () => {
  const d = example();
  d.act("W", "unread");
  assert.equal(d.find("W").unread, 2);
  d.act("W", "read");
  assert.equal(d.find("W").unread, 0);
  d.act("W", "unread");
  d.act("W", "pin");
  d.act("W", "note", "待确认");
  const tags = ["课程 ", "课程", "讲义"];
  d.act("W", "tags", tags);
  tags.length = 0;
  assert.equal(d.find("W").unread, 1);
  assert.equal(d.find("W").pinned, true);
  assert.equal(d.find("W").note, "待确认");
  assert.deepEqual(d.find("W").tags, ["课程", "讲义"]);
  assert.deepEqual(d.find("C"), chat("C", "closed"));
});

test("unsupported operations and invalid payloads are atomic no-ops", () => {
  const d = example();
  assert.equal(d.can("missing", "read"), false);
  assert.equal(d.can("A", "__proto__"), false);
  rejected(d, "missing", "read");
  rejected(d, "A", "delete");
  rejected(d, "W", "tags", [null]);
  rejected(d, "M", "note", []);
  rejected(d, "M", "draft", 7);
  rejected(d, "M", "incoming", " ");
  rejected(d, "M", "incoming", "长".repeat(501));
  rejected(d, "M", "send", "\u200B \n");
  rejected(d, "M", "send", "长".repeat(501));
});

test("can and act agree in all 156 combinations of operation, chat state and global pause", () => {
  const states = ["waiting", "auto", "manual", "uncertain", "stopped", "closed"];
  const permissions = {
    take: ["waiting", "auto"], resume: ["waiting", "manual"], resolve: ["uncertain"],
    close: ["waiting", "auto", "manual"], reopen: ["closed"], send: ["manual"],
    read: states, unread: states, pin: states, note: states, tags: states, draft: states, incoming: states
  };
  for (const status of states) {
    for (const paused of [true, false]) {
      for (const [op, allowed] of Object.entries(permissions)) {
        const d = createDesk([chat("A", status), chat("B", "waiting")]);
        if (paused) d.pause();
        const before = structuredClone(d.chats);
        const expected = allowed.includes(status) && !(paused && ["send", "resume"].includes(op));
        assert.equal(d.can("A", op), expected);
        assert.equal(d.act("A", op, op === "tags" ? ["测试"] : "演练").ok, expected);
        if (!expected) assert.deepEqual(d.chats, before);
        assert.deepEqual(d.find("B"), before[1]);
      }
    }
  }
});

test("take cancels queued content before only the selected manual chat may send", () => {
  const d = example();
  for (const id of ["W", "A", "U", "S", "C"]) rejected(d, id, "send", "测试");
  d.act("A", "draft", "A 草稿");
  d.act("M", "draft", "M 草稿");
  assert.equal(d.act("A", "take").ok, true);
  assert.equal(d.find("A").pending, "");
  assert.equal(d.find("A").messages.at(-1).role, "system");
  assert.equal(d.can("A", "send"), true);
  const text = "🌿".repeat(500);
  assert.equal(d.act("A", "send", text).ok, true);
  const sent = d.find("A").messages.at(-1);
  assert.equal(sent.role, "me");
  assert.equal(sent.text, text);
  assert.match(sent.time, /^([01]\d|2[0-3]):[0-5]\d$/);
  assert.equal(d.find("A").draft, "");
  assert.equal(d.find("M").draft, "M 草稿");
  assert.equal(d.find("W").pending, "过期回答");
  assert.equal(d.act("A", "resume").ok, true);
  rejected(d, "A", "send", "测试");
});

test("resolving uncertain receipts requires an explicit action and never resends", () => {
  const d = example();
  for (const op of ["take", "resume", "close", "reopen"]) rejected(d, "U", op);
  d.act("U", "incoming", "资料怎么领");
  assert.equal(d.find("U").status, "uncertain");
  assert.equal(d.act("U", "resolve").ok, true);
  assert.equal(d.find("U").status, "manual");
  assert.deepEqual(d.find("U").messages.map(m => m.role), ["user", "system"]);
  rejected(d, "U", "resolve");
});

test("ending is reversible only through explicit manual reopening", () => {
  const d = example();
  for (const id of ["A", "W", "M"]) {
    assert.equal(d.act(id, "close").ok, true);
    assert.equal(d.find(id).pending, "");
    rejected(d, id, "send", "测试");
    rejected(d, id, "resume");
    assert.equal(d.act(id, "reopen").ok, true);
    assert.equal(d.find(id).status, "manual");
  }
});

test("an incoming message creates no bot reply and clears a stale pending answer", () => {
  const d = example();
  d.act("A", "incoming", "模拟来信");
  const c = d.find("A");
  assert.equal(c.status, "waiting");
  assert.equal(c.unread, 1);
  assert.equal(c.pending, "");
  assert.deepEqual(c.messages.map(m => m.role), ["user"]);
  assert.equal(d.act("A", "resume").ok, true);
  assert.equal(c.status, "auto");
});

test("opt-out is sticky even after an uncertain delivery or a new incoming question", () => {
  for (const id of ["W", "A", "U", "M", "S", "C"]) {
    const d = example();
    d.act(id, "draft", "待复核");
    d.act(id, "incoming", "谢谢，请不要再联系我。");
    assert.equal(d.find(id).pending, "");
    assert.equal(d.find(id).draft, "");
    d.pause();
    d.resume();
    d.act(id, "incoming", "链接打不开");
    assert.equal(d.find(id).status, "stopped");
    for (const op of ["take", "send", "resume", "resolve", "reopen", "close"]) {
      assert.equal(d.can(id, op), false);
      rejected(d, id, op, "测试");
    }
    assert.ok(d.find(id).messages.every(m => !["bot", "me"].includes(m.role)));
  }
});

test("global pause clears all pending content without releasing individual holds", () => {
  const d = example();
  d.pause();
  const snapshot = structuredClone(d.chats);
  d.pause();
  assert.deepEqual(d.chats, snapshot);
  assert.equal(d.paused, true);
  assert.ok(d.chats.every(c => !c.pending));
  rejected(d, "M", "send", "测试");
  rejected(d, "M", "resume");
  assert.equal(d.act("W", "take").ok, true);
  d.resume();
  assert.equal(d.paused, false);
  assert.ok(d.chats.every(c => !c.pending));
  assert.equal(d.find("W").status, "manual");
  assert.equal(d.find("U").status, "uncertain");
  assert.equal(d.find("S").status, "stopped");
  assert.equal(d.find("A").messages.every(m => m.role === "system"), true);
});
