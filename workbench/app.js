// A local, single-user inbox with synthetic messages and no transport.
(() => {
  "use strict";
  const $ = (selector, root = document) => root.querySelector(selector);
  const host = $("#desk"), modal = $("#modal"), notice = $("#notice");
  const d = createDesk(DESK_SEED);
  const esc = v => String(v ?? "").replace(/[<>&"']/g, c => ({"<":"&lt;",">":"&gt;","&":"&amp;",'"':"&quot;","'":"&#39;"}[c]));
  const icons = {
    chat:'M20 14a4 4 0 0 1-4 4H9l-5 3v-5a4 4 0 0 1-1.5-3V7a4 4 0 0 1 4-4H16a4 4 0 0 1 4 4v7M7 9h9M7 13h6',
    people:'M15 21v-2a4.5 4.5 0 0 0-4.5-4.5H7A4.5 4.5 0 0 0 2.5 19v2M13 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0M16 3.2a4 4 0 0 1 0 7.6M21 21v-2a4.5 4.5 0 0 0-3-4.4',
    book:'M12 6c-3-2-6-2.5-10-1.5v14C6 17.5 9 18 12 20c3-2 6-2.5 10-1.5v-14C18 3.5 15 4 12 6v14M5.5 9h3M5.5 12.5h3',
    bars:'M4 21v-9h3v9H4zM11 21V4h3v17h-3zM18 21V8h3v13h-3z',
    monitor:'M4 4h16a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2M8 21h8M12 17v4',
    tablet:'M6 2.5h12a2 2 0 0 1 2 2v15a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-15a2 2 0 0 1 2-2M11.8 18.3h.4',
    phone:'M7 2h10a1.5 1.5 0 0 1 1.5 1.5v17A1.5 1.5 0 0 1 17 22H7a1.5 1.5 0 0 1-1.5-1.5v-17A1.5 1.5 0 0 1 7 2M10 5h4M11.8 19h.4',
    server:'M4 3h16a1 1 0 0 1 1 1v6H3V4a1 1 0 0 1 1-1M3 14h18v6a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-6M6.4 6.5h.2M10 6.5h.2M6.4 17.5h.2M10 17.5h.2',
    search:'M17.5 10a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0M15.7 15.5l5.7 5.7',
    pause:'M8 5v14M16 5v14',play:'M6 4l13 8-13 8z',
    reset:'M3 11a9 9 0 1 1 2 7M3 4v7h7',
    pin:'M14 2l8 8-3 1-5 5-1 5-10-10 5-1 5-5zM8 16l-6 6',
    more:'M5 12h.1M12 12h.1M19 12h.1',check:'M4 12l5 5 11-11',checks:'M1.5 12l5 5L17 6M11 15l2 2 9-10',
    x:'M6 6l12 12M6 18 18 6',plus:'M12 4v16M4 12h16',
    down:'M6 9l6 6 6-6',right:'M9 6l6 6-6 6',back:'M20 12H4M11 5l-7 7 7 7',
    filter:'M3 6h6m4 0h8M3 17h11m4 0h3M9 4v4h4V4zM14 15v4h4v-4z',
    bot:'M12 3v3M10 2h4M6 6h12a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3H6a3 3 0 0 1-3-3V9a3 3 0 0 1 3-3M8 11v2m8-2v2M10 16h4M1 11v4m22-4v4',
    person:'M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0M4 21v-1a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v1',
    take:'M13.5 7.4a4 4 0 1 1-8 0 4 4 0 0 1 8 0M2.5 20v-1a5 5 0 0 1 5-5H11M14 16l2.5 2.5L22 13',
    shield:'M12 2l8 3v6q0 7-8 11-8-4-8-11V5l8-3M8.5 11.6l2.4 2.4 4.6-5',
    alert:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 7v6M12 17v.2',
    pen:'M4 16 16.7 3.3a2.8 2.8 0 0 1 4 4L8 20l-5 1zM14.5 5.5l4 4',
    inbox:'M5 4h14l3 10v4a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-4zM2 14h6l2 2h4l2-2h6',
    send:'M21 3 9.5 14.5M21 3l-6 18-5.5-6.5L3 9z',bolt:'M14 2 4 14h7l-1 8 10-12h-7z',
    message:'M20 13v2a4 4 0 0 1-4 4h-7l-5 3v-5a4 4 0 0 1-2-3V8a4 4 0 0 1 4-4h6M18 2v8M14 6h8',
    closechat:'M4 5h16a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-9l-5 4v-4H4a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2M8 11l2.5 2.5 5-5',
    tag:'M3 3h8L22 14l-8 8L3 11V3M7 7h.2',
    lock:'M6 10h12a2 2 0 0 1 2 2v8a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1v-8a2 2 0 0 1 2-2M7 10V7a5 5 0 0 1 10 0v3M12 14v3',
    clock:'M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 0 1 19 0M12 6v6l4 2',
    panel:'M4 4h16a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1M14 4v16',
    smile:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M8 14q4 5 8 0M9 9h.1M15 9h.1',
    note:'M5 3h14a1 1 0 0 1 1 1v11l-6 6H5a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1M14 21v-6h6M8 8h8M8 12h5',
    arrow:'M4 12h16M13 5l7 7-7 7',layers:'M12 3 2 8l10 5 10-5zM2 12l10 5 10-5M2 16l10 5 10-5'
  };
  const icon = (name, size=18) => `<svg class="ic" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${name==="more" ? 3.7 : name==="pause"?3:1.8}" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${icons[name]}"/></svg>`;
  const logo = `<svg width="39" height="39" viewBox="0 0 42 42" aria-hidden="true"><rect width="42" height="42" rx="13" fill="#356dff"/><path fill="#fff" d="M8 23C8 12 19 7 31 11c-5 1-9 5-12 11l-4 9v-6H8z"/><path fill="#90f1e5" d="M18 32c3-13 10-15 16-17-1 11-6 17-16 17"/></svg>`;

  const colors = [
    ["#ffdfbd","#ff9a80","#e45551","#8a314b"],["#bfecf5","#73ccb9","#239992","#135863"],
    ["#d5e3ff","#8baaf5","#566cbb","#243976"],["#efe1ff","#cba8ef","#9674d3","#633e89"],
    ["#fde5b7","#efae5b","#c68a3f","#684837"],["#d4ebff","#81c4ff","#3995d5","#125580"],
    ["#e3efc1","#acd589","#539b73","#2b5448"],["#ffe0e1","#f9b4ae","#d67b88","#952f62"],
    ["#bed2ef","#6589c2","#345a96","#202e57"]
  ];
  function avatar(c,size=40,badge=false) {
    const i=c.art, [sky,hill,middle,foot]=colors[i], flip=i%2?"translate(64 0) scale(-1 1)":"";
    const scene=[
      `<path fill="${hill}" d="M0 41 18 25l10 9L45 21l19 20v24H0z"/><path fill="${middle}" d="M0 51 23 35l12 7 14-8 16 10v21H0z"/><path fill="${foot}" d="M0 43Q28 57 43 48t23-5v22H0z"/><path fill="white" opacity=".9" d="m31 43 8-17v17zM41 43V33l6 10zM30 45h18l-3 3H33z"/>`,
      `<path fill="${hill}" d="M0 35Q19 16 34 34T64 27v40H0z"/><path fill="${middle}" d="M0 46Q20 28 32 43T65 38v27H0z"/><path fill="${foot}" d="M0 47q17 18 41 1t25 1v17H0z"/><path fill="${foot}" d="m22 16-8 19h4l-7 12h22l-7-12h4zM40 30l-8 17h16z"/>`,
      `<path fill="${hill}" d="M0 29Q17 43 36 32T64 31v34H0z"/><path fill="${middle}" d="M0 45Q12 36 32 42T65 39v26H0z"/><path fill="${foot}" d="M0 52q15-4 30 1t36-6v18H0z"/><path d="M9 22q6-2 9 3 2-6 9-7M26 31q4-2 7 2 2-5 7-6" stroke="${foot}" stroke-width="2" fill="none"/><path d="M35 39h15M30 47h11" stroke="white" stroke-width="2" stroke-linecap="round"/>`
    ];
    return `<span class="avatar" style="--sz:${size}px"><svg width="${size}" height="${size}" viewBox="0 0 64 64" aria-hidden="true"><rect width="64" height="64" fill="${sky}"/><g transform="${flip}"><circle cx="43" cy="18" r="9" fill="#fff9e8"/>${scene[i%3]}</g></svg>${badge?'<i class="channel-mark" title="企业微信">'+icon("chat",11)+'</i>':""}</span>`;
  }
  const labels={waiting:"待接手",auto:"助手接待",manual:"人工接待",uncertain:"待核实",stopped:"已停联",closed:"已结束"};
  const filters={all:"全部",attention:"待处理",unread:"未读",...labels};
  const sections={inbox:["chat","会话"],contacts:["people","客户"],library:["book","话术"],stats:["bars","概览"],devices:["monitor","设备"]};
  const statusBadge=c=>`<span class="status ${c.status}"><i></i>${labels[c.status]}</span>`;
  const srcMark=c=>`<span class="source"><i class="channel ch${["视频号","小红书","哔哩哔哩","抖音","微信扫码"].indexOf(c.source)}"></i>${esc(c.source)}</span>`;
  const btn=(a,name,ic="",style="button",value="",extras="")=>`<button type="button" class="${style}" data-act="${a}" data-val="${esc(value)}" ${extras}>${ic?icon(ic,16):""}${esc(name)}</button>`;
  const tool=(a,name,ic,value="",style="")=>`<button type="button" class="tool ${style}" data-act="${a}" data-val="${esc(value)}" title="${esc(name)}" aria-label="${esc(name)}">${icon(ic)}</button>`;
  const editable=c=>["auto","manual","waiting"].includes(c.status);
  const count=filter=>d.list(filter).length;
  const unread=()=>d.chats.reduce((s,c)=>s+c.unread,0);
  const last=c=>[...c.messages].reverse().find(m=>m.role!=="system");
  const flag=c=>c.unread?`<b class="unread">${c.unread}</b>`:"";
  const tags=c=>c.tags.map((t,i)=>`<span class="tag t${i%3}">${esc(t)}</span>`).join("");
  let view="inbox", current=d.chats[0].id, filter="all", query="", directory="", library="", mobileChat=false;
  let alertTimer=0, confirmAction=null, profileHidden=false, deviceMode="device", lastFocused=null;
  const active=()=>d.find(current);
  const isCompact=()=>matchMedia("(max-width:1080px)").matches;
  function toast(text) {
    clearTimeout(alertTimer);
    notice.textContent=text;
    notice.hidden=false;
    alertTimer=setTimeout(()=>notice.hidden=true,2650);
  }
  function rail() {
    return `<nav class="rail" aria-label="工作台导航">
      <div class="brand" title="企微接待台">${logo}</div>
      ${Object.entries(sections).map(([id,[ic,name]])=>`<button data-act="view" data-val="${id}" class="navbtn ${view===id?"selected":""}" ${view===id?'aria-current="page"':""}>${icon(ic,22)}<span>${name}</span>${id==="inbox"&&unread()?'<b aria-hidden="true"></b>':""}</button>`).join("")}
      <div class="operator" title="本地模拟坐席">我</div></nav>`;
  }
  function header() {
    const title=({inbox:"会话工作台",contacts:"客户通讯录",library:"快捷话术",stats:"接待概览",devices:"设备与登录"})[view];
    return `<header class="topbar">
      <div class="title"><h1>${title}</h1><span class="mode">离线体验</span></div>
      <div class="top-controls">
       <button class="connection" data-act="view" data-val="devices" title="查看企微登录位置与服务器分工"><i></i><span>企微未连接</span>${icon("right",14)}</button>
       <div class="vline"></div>
       ${tool("reset","重置演练","reset")}
       ${btn("pauseGlobal",d.paused?"恢复模拟":"全部停发",d.paused?"play":"pause","button "+(d.paused?"primary":"halt"))}
      </div></header>`;
  }
  function findBox(id,hint,value) {
    return `<label class="searchbox">${icon("search",17)}<input id="${id}" type="search" placeholder="${hint}" aria-label="${hint}" value="${esc(value)}" autocomplete="off" maxlength="80"></label>`;
  }
  function listMarkup() {
    const rows=d.list(filter,query);
    const kept=rows.length&&!rows.includes(active())?`<button class="kept-chat" data-act="clearFilter">当前仍在查看「${esc(active().name)}」 · 查看全部</button>`:"";
    return kept+rows.map(c=>{
      const m=last(c);
      return `<button class="chat-row ${current===c.id?"active":""}" data-act="select" data-val="${c.id}" aria-pressed="${current===c.id}">
        ${avatar(c,43,true)}
        <span class="item-body">
         <span class="item-title"><strong>${esc(c.name)}</strong>${c.pinned?icon("pin",13):""}<time>${m.time}</time></span>
         <span class="preview"><span>${c.draft?'<em>草稿 </em>'+esc(c.draft):esc(m.text)}</span>${flag(c)}</span>
         <span class="item-meta">${srcMark(c)}<i class="sep"></i>${statusBadge(c)}</span>
        </span></button>`;
    }).join("")||`<div class="empty">${icon("search",28)}<b>未找到匹配会话</b>${btn("clearFilter","查看全部","","link")}</div>`;
  }
  function inboxList() {
    const main=["all","attention","unread"];
    return `<section class="chatlist" aria-label="会话列表">
      <div class="searchbar">${findBox("search","搜索客户、消息或标签",query)}${tool("chooseFilter","筛选会话","filter","",main.includes(filter)?"filter":"filter filtered")}</div>
      <div class="filters">${main.map(k=>`<button data-act="filter" data-val="${k}" aria-pressed="${filter===k}" class="${filter===k?"on":""}">${filters[k]}<span>${count(k)}</span></button>`).join("")}</div>
      ${main.includes(filter)?"":`<button class="subfilter" data-act="filter" data-val="all">${filters[filter]} · ${count(filter)} ${icon("x",13)}</button>`}
      <div id="conversations" class="scroll">${listMarkup()}</div></section>`;
  }

  function messages(c) {
    return c.messages.map(m=>{
      if(m.role==="system")return `<div class="system">${icon("check",14)}${esc(m.text)}<time>${m.time}</time></div>`;
      const side=m.role!=="user", robot=m.role==="bot";
      const who=side?(robot?"自动助手":"我"):c.name;
      const face=side?`<span class="speaker ${m.role}">${robot?icon("bot",21):"我"}</span>`:avatar(c,35);
      return `<div class="msg ${m.role}">${face}
        <div class="bodytext"><div class="byline"><span>${esc(who)}</span><time>${esc(m.time)}</time></div>
        <div class="bubble">${esc(m.text)}</div>${m.role==="me"?`<div class="receipt">${icon("checks",13)} 模拟收件</div>`:""}</div></div>`;
    }).join("");
  }
  function mainButton(c) {
    if(c.status==="uncertain")return btn("resolve","核实回执","check","button primary");
    if(c.status==="closed")return btn("reopen","重新打开","chat");
    if(c.status==="stopped")return '<span class="lock-label">'+icon("lock",15)+' 已禁止发送</span>';
    if(c.status==="manual")return btn("resume","交给助手","bot","button","",d.paused?"disabled":"");
    return btn("take","接手会话","take","button primary");
  }
  function prompt(c) {
    if(d.paused)return ["pause","已全部停发。取消的待发内容不会在恢复后重新发送。","red"];
    if(c.status==="waiting")return ["alert",c.reason||"新问题需要你接手。","amber"];
    if(c.status==="uncertain")return ["alert","上一条发送结果未知。核实前不能再发送。","red"];
    if(c.status==="stopped")return ["lock","客户已要求停止联系。该会话无法恢复发送。","red"];
    if(c.status==="closed")return ["closechat","已结束会话。重新打开后由你接手。","gray"];
    if(c.status==="manual")return ["take","你正在接待，助手不会自动跟进。","blue"];
    if(c.pending)return ["clock","一条示例话术正在排队，接手后会取消。","amber"];
    return ["bot","助手状态为模拟。新来信会转交给你处理。","blue"];
  }
  function composer(c) {
    if(!editable(c)){
      const blocked=c.status==="uncertain"?"请先核实上次回执":c.status==="stopped"?"该会话保持静默":"会话已结束";
      return `<div class="blocked">${icon("lock",19)}<span>${blocked}</span>${btn("incoming","模拟来信","message","button")}</div>`;
    }
    const label=c.status==="manual"?"模拟发送":"接手并回复";
    return `<div class="composer">
      <div class="palette">
        ${btn("quick","快捷回复","bolt","textbtn")}
        ${btn("incoming","模拟来信","message","textbtn")}
        ${tool("emoji","插入表情","smile")}
        <span class="keyhint">Ctrl + Enter</span>
      </div>
      <textarea id="draft" aria-label="模拟回复内容" maxlength="500" placeholder="${c.status==="manual"?"输入模拟回复…":"输入草稿，接手后可模拟发送…"}" rows="2" spellcheck="false">${esc(c.draft)}</textarea>
      <div class="submitline"><span class="local">${icon("shield",14)}<span>仅本页模拟，勿填真实资料</span></span><small id="chars">${Array.from(c.draft).length} / 500</small>
      ${btn("send",label,"send","button primary","",'id="submit" '+(!c.draft.trim()||d.paused?"disabled":""))}</div></div>`;
  }
  function center(c) {
    const [ic,text,tone]=prompt(c);
    return `<section class="thread" aria-label="聊天窗口">
      <div class="threadhead">
        ${tool("back","回到会话列表","back","","back")}
        <div class="who"><div><h2>${esc(c.name)}</h2>${statusBadge(c)}</div><small>企业微信好友 <i></i> ${esc(c.source)}</small></div>
        <div class="actions">${mainButton(c)}${tool("more","会话操作","more")}${tool("profile","客户资料","panel")}</div>
      </div>
      <div class="conversation scroll" id="messages" role="log" aria-live="polite">
        <div class="stamp"><span>模拟对话</span></div>${messages(c)}
        ${c.pending?`<div class="pending">${icon("clock",16)}<div><b>待发示例 · 不会实际发送</b><p>${esc(c.pending)}</p></div></div>`:""}
      </div>
      <div class="statusline ${tone}">${icon(ic,16)}<span>${esc(text)}</span></div>
      ${composer(c)}</section>`;
  }
  function profile(c) {
    const log=[...c.messages].reverse().filter(m=>m.role==="system"||m.role==="bot"||m.role==="me").slice(0,3);
    const desc=c.source==="未知"?"暂无可核实信息":c.source==="微信扫码"?"扫码场景示例":"模拟客户自述";
    return `<div class="profile-data">
      <div class="portrait">${avatar(c,68,true)}<h3>${esc(c.name)}</h3><small>模拟客户 · ${esc(c.id)}</small></div>
      <dl><div><dt>联系渠道</dt><dd>企业微信好友</dd></div><div><dt>客户来源</dt><dd>${srcMark(c)}</dd></div>
      <div><dt>来源依据</dt><dd>${desc}</dd></div><div><dt>会话状态</dt><dd>${statusBadge(c)}</dd></div></dl>
      <section><h3>客户标签 ${tool("tags","编辑标签","plus")}</h3><div class="tags">${tags(c)||"<small>暂无标签</small>"}</div></section>
      <section><h3>内部备注 ${tool("note","编辑备注","pen")}</h3>
      <p class="note">${esc(c.note)||"暂无备注"}</p></section>
      <section><h3>接待记录</h3><ol class="track">${log.map(m=>`<li>${m.role==="system"?esc(m.text):m.role==="bot"?"助手提供示例回复":"你已模拟回复"}<small>${m.time}</small></li>`).join("")}<li>已建立好友会话<small>${esc(c.messages[0].time)}</small></li></ol></section>
      </div>`;
  }
  function inbox() {
    const c=active();
    return `<main class="inbox ${mobileChat?"reading":""} ${profileHidden?"hide-profile":""}">${inboxList()}${center(c)}
      <aside class="details scroll"><div class="pane-title">客户资料${tool("profile","收起客户资料","panel")}</div>${profile(c)}</aside></main>`;
  }
  function contactsRows() {
    const rows=d.list("all",directory);
    return rows.map(c=>`<button data-act="select" data-val="${c.id}" class="contact">
      <span>${avatar(c,38)}<strong>${esc(c.name)}</strong></span>${srcMark(c)}
      <span class="tags">${tags(c)}</span>${statusBadge(c)}${icon("right",15)}</button>`).join("")||'<p class="empty">找不到匹配的客户</p>';
  }
  function contacts() {
    return `<div class="intro"><div><h2>全部客户 <small>${d.chats.length} 位</small></h2><p>点击客户可打开对应的模拟会话。</p></div>
      ${findBox("dir","搜索客户、消息或标签",directory)}</div>
      <div class="contacts card"><div class="contact head"><span>客户</span><span>来源</span><span class="tags">标签</span><span>会话状态</span></div><div id="directory">${contactsRows()}</div></div>`;
  }
  function replies(q="",compact=false) {
    return DESK_REPLIES.map(([name,topic,text],i)=>{
      if(q&&![name,topic,text].some(s=>s.includes(q.trim())))return "";
      return `<article class="reply ${compact?"compact":"card"}"><div><small>${esc(topic)}</small><h3>${esc(name)}</h3><p>${esc(text)}</p></div>
      ${btn("use",compact?"插入草稿":"用于当前会话","bolt","button soft",i,editable(active())?"":"disabled")}</article>`;
    }).join("")||'<div class="empty">没有匹配的话术</div>';
  }
  function libraryView() {
    return `<div class="intro"><div><h2>示例话术 <small>${DESK_REPLIES.length} 条</small></h2>
      <p>只写入「${esc(active().name)}」的本地草稿。${editable(active())?"请先核对再模拟发送。":"这段会话暂时不能回复。"}</p></div>
      ${findBox("lib","搜索话术或分类",library)}</div>
      <div id="library" class="library">${replies(library)}</div>`;
  }
  function stats() {
    const total=d.chats.length;
    return `<div class="intro"><div><h2>当前接待情况</h2><p>基于本页的虚构会话实时计算。未连接企业微信。</p></div></div>
      <div class="metrics">${[["all","全部会话","chat"],["attention","待我处理","alert"],["auto","助手接待","bot"],["manual","人工接待","take"]].map(([k,name,ic])=>`<button class="metric card" data-act="openFilter" data-val="${k}"><span>${icon(ic)}${name}</span><b>${count(k)}<small> 条</small></b></button>`).join("")}</div>
      <div class="stats-grid"><div class="card summary"><h3>会话状态</h3>
      ${Object.keys(labels).map(k=>`<button data-act="openFilter" data-val="${k}" class="barline"><span>${labels[k]}</span><span class="meter"><i style="width:${count(k)/total*100}%"></i></span><b>${count(k)}</b></button>`).join("")}</div>
      <div class="card summary"><h3>待处理会话</h3>${d.list("attention").map(c=>`<button data-act="select" data-val="${c.id}" class="needs">${avatar(c,34)}<span>${esc(c.name)}</span>${statusBadge(c)}${icon("right",15)}</button>`).join("")||'<p>没有待接手或待核实的会话。</p>'}</div></div>`;
  }

  function devices() {
    const onHost=deviceMode==="host";
    const steps=[
      ["phone","主手机","保留原登录","日常使用原来的企业微信。副设备不能顶掉主手机，也不能让手机漏掉提醒。"],
      ["tablet",onHost?"安卓平板模拟器":"实体安卓平板","未登录",onHost?"在支持硬件加速的主机上运行。能否以副设备身份被企微接受仍待验证。":"如公司和平台允许，可在平板的企微客户端使用手机扫码登录。验证时先用测试身份。"],
      ["server","轻量服务器","未部署","运行消息处理逻辑、数据库和网页服务。后端需要获准的双向通道，光有服务器不能收发好友消息。"],
      ["monitor","浏览器工作台","仅本地体验","本页只展示虚构会话。刷新即重置，所有文字留在当前页面。没有真实登录或消息同步。"]
    ];
    return `<div class="intro"><div><h2>企微登录在哪里？</h2><p>以下是部署方案示意。切换方案不会连接设备或登录账号。</p></div>
      <div class="segment">${btn("deviceMode","实体平板","",onHost?"":"on","device")}${btn("deviceMode","平板模拟器","",onHost?"on":"","host")}</div></div>
      <div class="setup card"><div class="steps">${steps.map(([ic,name,flag,text],i)=>`<div class="setup-step"><div class="step-icon">${icon(ic,29)}</div>
        <small>0${i+1}　${flag}</small><h3>${name}</h3><p>${text}</p></div>`).join("")}</div></div>
      <div class="guide card"><h3>${icon("server",20)} 2 核 2 GB 怎么用</h3>
        <p>单账号轻量后端可先用 2 核 2 GB 试跑。网页在你的浏览器里显示。本地 2 核、2 GiB 的精简 Linux 虚拟机完成三轮模拟，系统可用内存采样最低约 1.75 GiB。</p>
        <p>这轮只测了固定话术、SQLite 临时库和网页服务。没有运行安卓模拟器、企微或本地大模型，也没有测真实云主机。</p>
        <p>${onHost?"不要假定普通云虚拟机可以再运行加速的安卓模拟器。关闭模拟器所在的电脑，副设备这一路就会断开。":"后端和副设备均需独立保持在线。即使平板能登录，也要分别验证原好友会话的接收与回复权限。"}</p>
      </div><div class="guide card"><h3>${icon("shield",20)} 试用前要核实</h3>
      <p>公司与平台允许的设备和接入范围、主手机的提醒及未读、原会话的收发身份、异常时能否及时停发。当前四项均未做真实验证。</p></div>`;
  }
  function render(keepList=true) {
    const offset=keepList?$("#conversations")?.scrollTop:0;
    const body=view==="inbox"?inbox():`<main class="page scroll"><div class="page-wrap">${({contacts,library:libraryView,stats,devices})[view]()}</div></main>`;
    host.innerHTML=rail()+`<div class="workspace ${d.paused?"paused":""}">${header()}${body}</div>`;
    document.title=$("h1").textContent+" · 企微接待台";
    if($("#conversations"))$("#conversations").scrollTop=offset||0;
    if($("#messages"))$("#messages").scrollTop=$("#messages").scrollHeight;
  }
  function popup(title,html,submit="",handler=null,kind="") {
    if(!modal.open)lastFocused=document.activeElement;
    confirmAction=handler;
    modal.className=kind;
    modal.innerHTML=`<header><h2 id="modal-title">${esc(title)}</h2>${tool("cancel","关闭弹窗","x")}</header>
      <div class="popup-body scroll">${html}<p role="alert" id="form-error" hidden></p></div>
      ${submit?`<footer>${btn("cancel","取消")}${btn("confirm",submit,"","button primary")}</footer>`:""}`;
    if(!modal.open)modal.showModal();
    const field=$("textarea,input[type=search],input[type=text]",modal);
    if(field)field.focus();
  }
  function dismiss() {
    if(modal.open)modal.close();
    if(lastFocused?.isConnected)lastFocused.focus({preventScroll:true});
    confirmAction=null;
  }
  const ask=(title,text,go,action)=>popup(title,`<p class="explain">${esc(text)}</p>`,go,action);
  function feedback(reason) {
    if(modal.open) {
      const el=$("#form-error");
      el.textContent=reason;
      el.hidden=false;
    }else toast(reason);
  }
  function change(op,value,msg) {
    const c=active(), result=d.act(c.id,op,value);
    if(!result.ok){feedback(result.reason);return false}
    if(op==="incoming"&&c.status==="waiting")c.reason="收到新的模拟来信，请先查看再接手。";
    if(op==="incoming"&&c.status==="stopped")msg="会话保持停联，不会发出回复";
    dismiss();
    if(filter!=="all"&&!d.list(filter,query).includes(c))filter="all";
    if(op==="read"||op==="unread"||op==="pin")query="";
    render(op!=="pin");
    if(msg)toast(msg);
    return true;
  }
  function select(id) {
    if(!d.find(id))return;
    dismiss(); current=id; mobileChat=true;
    if(view!=="inbox"){filter="all";query=""}
    view="inbox";d.act(id,"read");
    render();
  }
  function openMore(c) {
    let opts=[["pin",c.pinned?"取消置顶":"置顶会话","pin"],[c.unread?"read":"unread",c.unread?"标为已读":"标为未读","chat"],
      ["profile","查看客户资料","person"],["note","编辑内部备注","pen"],["tags","编辑客户标签","tag"]];
    if(d.can(c.id,"close"))opts.push(["close","结束会话","closechat"]);
    popup("会话操作",opts.map(([a,t,ic])=>btn(a,t,ic,"choice")).join(""));
  }
  function quickView() {
    popup("快捷回复",findBox("quick-search","搜索话术或分类","")+'<div id="quick-replies">'+replies("",true)+'</div>',"",null,"wide");
  }
  function incoming() {
    popup("模拟客户来信",`<p class="muted">模拟 ${esc(active().name)} 发来消息。仅可使用虚构内容，助手不会连接模型。</p>
      <div class="examples">${["资料怎么领？","我想找人工确认。","请不要再联系我"].map(s=>btn("sample",s,"","button",s)).join("")}</div>
      <textarea aria-label="模拟客户来信内容" id="incoming" rows="4" maxlength="500" placeholder="填写虚构内容或选择上面的示例"></textarea>`,
      "加入模拟会话",()=>change("incoming",$("#incoming").value,"已添加模拟来信"));
  }
  function addDraft(t,emoji=false) {
    const c=active();
    if(!editable(c))return feedback("此会话暂时不能起草回复");
    const next=c.draft+(c.draft&&!emoji?"\n":"")+t;
    if(next.length>500)return feedback("草稿超过 500 字，请先精简内容");
    d.act(c.id,"draft",next);
    dismiss();view="inbox";mobileChat=true;query="";filter="all";render(false);
    $("#draft").focus();
    $("#draft").setSelectionRange(next.length,next.length);
    toast("已插入草稿，尚未发送");
  }
  function send() {
    const c=active(), text=c.draft.trim();
    if(!text||!editable(c)||d.paused)return;
    const post=()=>change("send",text,"模拟回复已添加，未通过企微发送");
    if(c.status==="manual"){post();return}
    ask("接手并模拟回复","将由你接手「"+c.name+"」，取消该会话中排队的回复，并把草稿加入模拟对话。不会联系真实客户。","接手并模拟发送",()=>{
      if(!d.paused&&c.id===current&&d.can(c.id,"take")){d.act(c.id,"take");post()}
      else feedback("会话状态已改变，请重新检查");
    });
  }

  function click(action,val) {
    const c=active();
    switch(action) {
      case "view": view=val; mobileChat=false; render(); break;
      case "select": select(val); break;
      case "back": mobileChat=false; render();break;
      case "cancel": dismiss(); break;
      case "confirm": if(confirmAction)confirmAction();break;
      case "clearFilter": case "openFilter": query="";view="inbox";mobileChat=false;
        // Continue with the new filter.
      case "filter": {
        filter=val||"all"; dismiss();
        const rows=d.list(filter,query);
        if(rows.length&&!rows.includes(c))current=rows[0].id;
        render(false);break;
      }
      case "chooseFilter":
        popup("筛选会话",Object.entries(filters).map(([k,v])=>btn("filter",v+"  ·  "+count(k),k===filter?"check":"","choice "+(k===filter?"on":""),k)).join(""));break;
      case "profile":
        if(modal.open||isCompact())popup("客户资料",profile(c),"",null,"narrow");
        else{profileHidden=!profileHidden;render()}
        break;
      case "more": openMore(c);break;
      case "pin": change("pin",null,c.pinned?"已取消置顶":"已置顶");break;
      case "read": case "unread":change(action,null,action==="read"?"已标为已读":"已标为未读");break;
      case "tags":
        popup("编辑标签",`<label>用逗号分隔，最多 6 个标签
          <input type="text" id="tag-edit" maxlength="90" value="${esc(c.tags.join("，"))}"></label>`,"保存标签",()=>{
          const items=$("#tag-edit").value.split(/[,，、]/).map(t=>t.trim()).filter(Boolean);
          if(items.length>6||items.some(t=>Array.from(t).length>12))return feedback("最多 6 个标签，每个不超过 12 字");
          change("tags",items,"本地标签已更新");
        });break;
      case "note":
        popup("内部备注",`<label>只填写虚构示例，刷新后清空本次修改。<textarea rows="4" id="note-edit" maxlength="300">${esc(c.note)}</textarea></label>`,"保存备注",()=>change("note",$("#note-edit").value.trim(),"本地备注已更新"));break;
      case "pauseGlobal":
        if(!d.paused){d.pause();render();toast("已全部停发，排队中的模拟回复已取消")}
        else ask("恢复本地模拟","恢复工作台的模拟发送。已取消的内容不会重发，人工接手、待核实和停联会话保持原状。","确认恢复",()=>{d.resume();dismiss();render();toast("已恢复本地模拟")});
        break;
      case "take":change("take",null,"已接手，助手不再跟进此会话");break;
      case "resume":ask("交给助手","确认该会话可以重新交给模拟助手？新来信仍会转给你检查，不会自动发送草稿。","确认交回",()=>change("resume",null,"已交回模拟助手"));break;
      case "resolve":ask("核实上次回执","这是模拟核对。确认已检查原会话后，转为人工接待。不会重发上一条消息。","已核实，转人工",()=>change("resolve",null,"已转人工，没有重发"));break;
      case "close":ask("结束会话","确认结束「"+c.name+"」的模拟接待？排队中的回复会被取消。","结束会话",()=>change("close",null,"本次会话已结束"));break;
      case "reopen":change("reopen",null,"已重新打开，由你接手");break;
      case "quick":quickView();break;
      case "use":addDraft(DESK_REPLIES[Number(val)][2]);break;
      case "emoji":popup("插入表情",'<div class="emojis">'+["🙂","🤝","👌","👍","✨","🌷","🙏","😊","🌱","☀️","🎉","👋"].map(t=>btn("emoticon",t,"","emoji",t)).join("")+"</div>");break;
      case "emoticon":addDraft(val,true);break;
      case "incoming":incoming();break;
      case "sample":$("#incoming").value=val;$("#incoming").focus();break;
      case "send":send();break;
      case "deviceMode":deviceMode=val;render();break;
      case "reset":
        ask("重置本地演练","将丢弃本次修改的模拟消息、备注、标签和草稿，并把接待状态恢复到最初的虚构示例。","重置演练",()=>{
          d.reset();dismiss();view="inbox";current=d.chats[0].id;
          filter="all";query=directory=library="";deviceMode="device";
          mobileChat=profileHidden=false;render(false);toast("已重置演练");
        });break;
    }
  }
  document.addEventListener("click",e=>{
    const button=e.target.closest("button[data-act]");
    if(button&&!button.disabled)click(button.dataset.act,button.dataset.val);
    if(e.target===modal){
      const rect=modal.getBoundingClientRect();
      if(e.clientX<rect.left||e.clientX>rect.right||e.clientY<rect.top||e.clientY>rect.bottom)dismiss();
    }
  });
  document.addEventListener("input",e=>{
    const v=e.target.value;
    switch(e.target.id){
      case "draft":
        d.act(current,"draft",v);
        $("#chars").textContent=Array.from(v).length+" / 500";
        $("#submit").disabled=!v.trim()||d.paused;
        $("#conversations").innerHTML=listMarkup();
        break;
      case "search":query=v;$("#conversations").innerHTML=listMarkup();break;
      case "dir":directory=v;$("#directory").innerHTML=contactsRows();break;
      case "lib":library=v;$("#library").innerHTML=replies(library);break;
      case "quick-search":$("#quick-replies").innerHTML=replies(v,true);break;
    }
  });
  document.addEventListener("keydown",e=>{
    if(modal.open||e.isComposing)return;
    if(e.target.id==="draft"&&e.key==="Enter"&&(e.ctrlKey||e.metaKey)){e.preventDefault();send()}
    if(e.key==="Escape"&&view==="inbox"&&mobileChat&&matchMedia("(max-width:760px)").matches)click("back");
    if(e.key==="Enter"&&e.target.id==="search"){
      const list=d.list(filter,query);
      if(list.length)select(list[0].id);
    }
  });
  modal.addEventListener("cancel",e=>{e.preventDefault();dismiss()});
  render();
})();
