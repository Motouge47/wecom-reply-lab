// In-memory, synthetic workbench. This script has no adapter, storage or timers.
globalThis.createDesk = function createDesk(seed) {
  "use strict";

  const states = new Set(["waiting", "auto", "manual", "uncertain", "stopped", "closed"]);
  const initial = structuredClone(seed);
  const ids = new Set();
  if (!Array.isArray(initial)) throw new TypeError("需要一组虚构会话");
  for (const c of initial) {
    if (!c || typeof c.id !== "string" || !c.id.trim() || ids.has(c.id) ||
        !states.has(c.status) || !Array.isArray(c.messages) || !Array.isArray(c.tags)) {
      throw new TypeError("请检查模拟会话编号、状态和内容");
    }
    ids.add(c.id);
  }

  let chats = structuredClone(initial);
  let paused = false;
  const find = id => chats.find(c => c.id === id);
  const result = (reason = "") => ({ ok: !reason, reason });
  const fold = value => String(value ?? "").normalize("NFKC").trim().toLowerCase();

  function list(filter = "all", query = "") {
    const key = fold(query);
    return chats.filter(c => {
      const match = filter === "all" || filter === c.status ||
        (filter === "unread" && c.unread > 0) ||
        (filter === "attention" && (c.status === "waiting" || c.status === "uncertain"));
      if (!match || !key) return match;
      return [c.name, c.source, ...c.tags, ...c.messages.map(m => m.text)]
        .some(value => fold(value).includes(key));
    }).sort((a, b) => Number(!!b.pinned) - Number(!!a.pinned));
  }

  function blocked(c, op) {
    if (!c || !states.has(c.status)) return "会话不存在或状态无效";
    if (paused && (op === "send" || op === "resume")) return "已全部停发，请先检查全局状态";
    switch (op) {
      case "read": case "unread": case "pin": case "note": case "tags":
      case "draft": case "incoming":
        return "";
      case "take":
        return ["auto", "waiting"].includes(c.status) ? "" : "当前会话无法接手";
      case "resume":
        return ["manual", "waiting"].includes(c.status) ? "" : "当前会话无法交回助手";
      case "resolve":
        return c.status === "uncertain" ? "" : "没有待核实的回执";
      case "close":
        return ["auto", "manual", "waiting"].includes(c.status) ? "" : "当前会话无法结束";
      case "reopen":
        return c.status === "closed" ? "" : "只能重新打开已结束的会话";
      case "send":
        if (c.status === "stopped") return "客户已要求停止联系";
        if (c.status === "uncertain") return "请先人工核实上一条发送结果";
        return c.status === "manual" ? "" : "请先接手会话";
      default:
        return "不支持此操作";
    }
  }

  function append(c, role, text) {
    const now = new Date();
    const time = [now.getHours(), now.getMinutes()].map(n => String(n).padStart(2, "0")).join(":");
    c.messages.push({ role, text, time });
  }

  // A deliberately limited example for preset opt-out phrases, not a language model.
  function stopRequested(text) {
    const parts = fold(text).replace(/[\s\u200B-\u200D\uFEFF]/gu, "").split(/[，,。.!！?？;；]/u);
    return parts.some(part =>
      /^(?:谢谢|麻烦|以后|请|你们|你|今后|后续|也|就)*(?:别|不用|不必|不要|停止|勿)(?:再|继续|主动|来|给我)*(?:联系|联络|打扰|跟进|发消息|发信息|提醒|回复)(?:我|了|啦|吧|谢谢)*$/u.test(part) ||
      /^(?:退订|拒收|停止联系|请停发|我不需要了|不考虑了|stop|unsubscribe)$/u.test(part));
  }

  function transition(c, status, label) {
    const tail = c.pending ? "，待发回复已取消" : "";
    c.pending = "";
    c.status = status;
    append(c, "system", label + tail);
  }

  function act(id, op, value) {
    const c = find(id);
    const reason = blocked(c, op);
    if (reason) return result(reason);

    if (op === "send" || op === "incoming") {
      if (typeof value !== "string" || !value.replace(/[\s\u200B-\u200D\uFEFF]/gu, "")) {
        return result("请输入模拟消息");
      }
      if (Array.from(value).length > 500) return result("每条消息最多 500 字");
    }
    switch (op) {
      case "read":
        c.unread = 0;
        break;
      case "unread":
        c.unread = Math.max(c.unread, 1);
        break;
      case "pin":
        c.pinned = !c.pinned;
        break;
      case "draft": case "note":
        if (typeof value !== "string") return result("请填写文字");
        c[op] = value;
        break;
      case "tags":
        if (!Array.isArray(value) || !value.every(t => typeof t === "string" && t.trim())) {
          return result("标签需为非空文字");
        }
        c.tags = [...new Set(value.map(t => t.trim()))];
        break;
      case "take":
        transition(c, "manual", "你已接手会话");
        break;
      case "resume":
        transition(c, "auto", "已确认交回助手");
        break;
      case "resolve":
        transition(c, "manual", "已人工核实回执，未重发");
        break;
      case "close":
        transition(c, "closed", "会话已结束");
        break;
      case "reopen":
        transition(c, "manual", "会话已重新打开，由你接手");
        break;
      case "send":
        c.pending = "";
        c.draft = "";
        c.unread = 0;
        append(c, "me", value.trim());
        break;
      case "incoming":
        c.pending = "";
        if (stopRequested(value)) {
          if (c.status === "uncertain") append(c, "system", "上一条回执仍需人工核对，禁止重发");
          c.status = "stopped";
          c.draft = "";
        } else if (c.status === "auto") {
          c.status = "waiting";
        }
        c.unread += 1;
        append(c, "user", value.trim());
        break;
    }
    return result();
  }

  return {
    get chats() { return chats; },
    get paused() { return paused; },
    find, list, act,
    can: (id, op) => !blocked(find(id), op),
    pause() {
      paused = true;
      for (const c of chats) {
        if (c.pending) {
          c.pending = "";
          append(c, "system", "全局停发，待发回复已取消");
        }
      }
      return result();
    },
    resume() {
      paused = false;
      return result();
    },
    reset() {
      chats = structuredClone(initial);
      paused = false;
      return result();
    }
  };
};
