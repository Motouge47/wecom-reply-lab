"""Each test starts with a fresh SQLite database and simulated clock."""
from dataclasses import dataclass
from engine import ACCOUNT, Engine, Event, MockChannel

@dataclass(frozen=True)
class Case:
    title: str
    question: str
    actions: tuple
    recipients: tuple = ()
    lost_ack: bool = False

A, B = "guest-A", "guest-B"
M = Event("m1")
CASES = {
    "regular": Case("咨询进来", "刚加你的客户问资料怎么领。", (
        Event("f1", kind="friend"),M,"send",Event("own1",kind="echo"),"send"),(A,)),
    "context": Case("视频引流", "客户先说在哪里看过视频，再问如何领资料。", (
        Event("clip",text="刚看完那期视频，片尾说的免费练习表在哪儿领呀？"),"send"),(A,)),
    "decline": Case("客户婉拒", "客户先问资料，发出前又表示不需要。", (
        M,Event("stop",text="谢谢，我不需要了。"),"send",Event("m2",text="链接打不开"),"send")),
    "miss": Case("没听懂的问法", "同样是链接故障，这次客户描述的是白屏。", (
        Event("help",text="讲义链接点开白屏，怎么弄啊？"),"send"),(A,)),
    "duplicate": Case("重复推送", "一条消息又被推送，又在补拉时出现。", (
        M,M,"send",Event("m1",kind="read"),M,"send"),(A,)),
    "takeover": Case("本人先回复", "排队期间你已在手机上回复。", (
        M, Event("own1",kind="staff"),"send",Event("m2"),"send")),
    "recall": Case("客户撤回", "客户刚发完就撤回，消息还没发送出去。", (
        M,Event("m1",kind="recall"),"send",M,"send")),
    "offline": Case("掉线重连", "准备发送时掉线，重连后补到旧消息和一条新消息。", (
        M,"disconnect","send","wait","connect",M,Event("old"),Event("fresh",text="链接打不开",received=180),"send"),(A,)),
    "timeout": Case("回执丢失", "模拟客户已收到，但后端没有拿到回执。", (
        M,"send",M,"send",Event("m2"),"send"),(A,),True),
    "two": Case("两人同时问", "两位好友的本地编号碰巧相同，问题不同。", (
        M,Event("m1",peer=B,text="链接打不开"),"send"),(A,B)),
    "pause_one": Case("只停一个会话", "两个客户都在等待。你决定只接手 A 的咨询。", (
        M,Event("m1",peer=B,text="链接打不开"),"pause_one","send",Event("a2"),"send"),(B,)),
    "pause_all": Case("全部停发", "两条回答已排队。你暂停整个助手，网络随后恢复。", (
        M,Event("m1",peer=B,text="链接打不开"),"pause_all","disconnect","connect",Event("b2",peer=B),"send")),
    "unknown": Case("超出话术范围", "问题没有核准答案，下一句又继续追问。", (
        Event("q1",text="有特殊优惠吗？"),"send",Event("q2",text="还有别的办法吗？"),"send"),(A,)),
    "scope": Case("其他会话", "依次出现内部消息、群聊和其他账号的私聊。", (
        Event("n1",scope="internal"),Event("n2",scope="group"),Event("n3",account="other"),"send")),
}
EXPLAIN = {
    "pending":"已匹配示例话术，等待发送前复核","notice":"不触发自动回复",
    "recall_seen":"记下撤回，作废对应的待发内容","duplicate":"已有相同的账号、会话和消息编号，忽略",
    "manual":"取消待发内容，暂停这个会话","paused":"本会话已暂停，保留给本人处理",
    "offline":"当前离线，不排队","stale":"消息超过示例时限，不追发","outside":"不属于目标账号的外部单聊，忽略",
    "malformed":"缺少可靠的消息标识，不发送","confirmed":"模拟收件箱已确认","uncertain":"结果待核实，暂停该会话，不重发",
    "handoff":"只发送一次固定说明，然后暂停该会话","cancelled":"已取消","recalled":"已撤回",
}

def run_case(code: str) -> dict:
    case = CASES[code]
    engine = Engine()
    inbox = MockChannel(case.lost_ack)
    engine.set_online(True)
    trace, now = [], 0
    try:
        for step in case.actions:
            if isinstance(step, Event):
                label = {"friend":"建立好友关系","staff":"本人发言","echo":"自动回复的回显","recall":"撤回原消息","read":"已读状态"}.get(step.kind,step.text)
                if step.scope != "external_dm" or step.account != ACCOUNT:
                    label = { "internal":"内部私聊","group":"群聊" }.get(step.scope,"其他员工账号")
                trace.append([step.peer+" · "+label, EXPLAIN[engine.receive(step,now)]])
            elif step == "pause_one":
                engine.pause_peer(A)
                trace.append(["手动接管 guest-A", "取消 A 的待发内容，保留 B 的正常接待"])
            elif step == "pause_all":
                engine.pause_all()
                trace.append(["全局停发", "取消所有待发内容。恢复网络不会重新开启助手"])
            elif step == "send":
                results = engine.dispatch(inbox,now)
                trace.append(["检查待发队列","，".join(EXPLAIN[x] for x in results) or "没有可发的内容"])
            elif step == "wait":
                now += 180
                trace.append(["经过 3 分钟","演示把 120 秒设为时效上限，实际按业务调整"])
            elif step in {"disconnect","connect"}:
                engine.set_online(step=="connect")
                resumed = "仍处于全局停发状态" if engine.is_paused() else "只考虑新鲜的来信"
                trace.append(["通道已恢复", resumed] if engine.online else ["连接中断","作废所有待发内容"])
        recipients = tuple(r[1] for r in inbox.receipts)
        return {"code":code, "title":case.title, "question":case.question, "trace":trace,
                "receipts":[[r[1],r[3]] for r in inbox.receipts], "states":engine.states(),
                "ok": recipients == case.recipients and all(r[0] == ACCOUNT for r in inbox.receipts)}
    finally:
        engine.close()

if __name__ == "__main__":
    import json
    report = [run_case(k) for k in CASES]
    print(json.dumps(report,ensure_ascii=False,indent=2))
    raise SystemExit(0 if all(x["ok"] for x in report) else 1)
