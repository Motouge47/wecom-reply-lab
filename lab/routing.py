"""Narrow Mandarin routing for synthetic conversations, Python 3.10+.

STOP requires silent suspension by the caller. HUMAN delegates the decision.
Other results are keys for the caller's fixed templates. No text is persisted.
"""

from __future__ import annotations

import re
import unicodedata

STOP = "STOP"
HUMAN = "HUMAN"
MATERIAL = "资料怎么领"
LINK = "链接打不开"
PREP = "需要什么资料"

_SPACE = re.compile(r"[\s\u200b-\u200f\u2060\ufeff]+")
_SPLIT = re.compile(r"[,，。.!?！？;；、…]+")
_QUOTE = re.compile(r'“[^“”]*”|「[^「」]*」|『[^『』]*』|"[^"]*"|‘[^‘’]*’')
_ACTION = (
    r"联系|联络|跟进|提醒|通知|打扰|骚扰|打电话|来电|发短信|推送|发送|打给我|回复|"
    r"回我|找我|加我|营销|推销|收到|接收|接到|(?:看见|看到|再看).{0,8}(?:推送|信息|消息)|"
    r"(?:发|回|推)(?:消息|信息|广告|微信|资料|邮件|给我|来|任何|东西|内容|通知|提醒|"
    r"这些|这类|推广|营销|了|啦|吧|$)"
)
_STOP = re.compile(
    rf"(?:不要|不用|不必|无需|无须|不想|不需要|不希望|别|勿|甭|停止|取消|禁止|拒绝|不再)"
    rf"(?:继续|主动|再|来|给我|跟我|与我|和我|向我|对我|被|你们|你|任何|自动|一切|所有|"
    rf"往我这里|后续|的|消息|听你){{0,6}}(?:{_ACTION})"
    r"|(?:停止|暂停|取消|关闭)(?:订阅|消息推送|后续联系|后续跟进|自动回复|通知)"
    r"|(?:退订|拒收|停发|免打扰|拉黑我)|^(?:stop|unsubscribe)$"
    r"|从(?:推送|营销|联系|发送|订阅)?(?:名单|列表)(?:中|里)?(?:移除|删除|删掉|删了)"
)
# Questions about a quoted label and negated instructions are ambiguous.
_MENTION = re.compile(
    r"什么意思|是什么|如果|假如|按钮|输入|别人说|他们?说|她们?说|退订.{0,4}(?:订单|退款)|"
    r"(?:怎么|如何|怎样|哪里|在哪|点击|点了|回复|已经|是否|是不是).{0,8}(?:退订|取消订阅|取消推送)|"
    r"退订(?:了?吗|成功|失败)"
)
_NEGATED = re.compile(
    r"(?:不是|不要|不想|不用|没有|没说|不打算|无需|别|不必|不)(?:要|想|说|过|再|让我|帮我){0,4}$"
)


def _opt_out(text: str) -> bool:
    for part in _SPLIT.split(_QUOTE.sub(" ", text)):
        for match in _STOP.finditer(part):
            start, end = match.span()
            near = part[max(start - 16, 0):end + 8]
            if not _MENTION.search(near) and not _NEGATED.search(part[max(start - 16, 0):start]):
                return True
    return False


# Every substantive word must belong to one supported topic. Unknown clauses
# and mixed requests must not pass merely because they contain a familiar noun.
_POLITE = re.compile(
    r"(?:你好|您好|谢谢(?:你|您)?|感谢|(?:请问|请教)(?:一下)?|打扰了|麻烦(?:你|您)?问一下|"
    r"(?:请问)?那?该?怎么(?:办|处理|解决)呢?|(?:可以|能否|能不能)?帮我(?:看|查)(?:一下|看)吗?)"
)
_COMMON = """
    你 你们 您 我 我的 给 给我 给的 发的 发来 发给我 发过来 发了 收到 分享 分享的 提供的
    麻烦 麻烦你 请 请问 问 想问 一下 说 讲 说说 告诉 能不能 能否 能 可以 可不可以
    请教 想 知道 了解 咨询 这个 这 那个 那 这份 那份 这期 那期 那篇 一份
    现在 刚才 前面 昨天 之前 上次 上回 上期 最新 今天 以前 的 里 上 中 里面 介绍 提到 说的 讲的
    课程 教程 视频 直播 文章 内容 公开 相关 配套 对应 示例 学习 电子 版 在线 把 去 用
    从 在 到 哪里 哪儿 哪 哪个 怎么 怎样 如何 为什么 还有 有 还 是 了 吗 呢 啊 呀 嘛
    能给 能发 先 再 一 个 帮忙 方便 谢谢 具体
"""
_DOCUMENT = "资料 材料 文档 文件 讲义 课件 附件 笔记 教材 手册 表格 资源 示例 课件包 pdf ppt"
_ACCESS = """
    领 领取 获取 拿 拿到 获得 找 找到 下载 索取 要 发 发给 发一份 发个 发下 分享
    给我 给一份 求 想要 想找 有没有 可以发 还有吗 有吗 领取方式 获取方式 申请 路径 入口 链接 地址
"""
_WEB = "链接 网址 短链 短网址 页面 网页 网站 入口 地址 访问 点击 点开 点进去 打开 下载 空白页 扫码 二维码"
_FAILURE = """
    打不开 打不来 开不了 无法打开 没法打开 不能打开 扫不出来 扫不了 点不了 点不开 进不去 无法访问 访问不了 访问失败
    下载不了 无法下载 下不了 打开失败 加载失败 加载不出来 加载不了 未找到 找不到
    无法显示 显示不出来 没有权限 无权限 没权限 权限不足 没有访问权限 无访问权限
    空白页 白屏 空白 一片空白 黑屏 转圈 转圈圈 什么也没有 加载中 一直加载 没反应 没有反应 无反应
    失效 过期 不存在 不可用 已删除 被删除 删除 下线 报错 错误 异常 卡住 失败 404 403
"""
_PREP = "准备 备齐 备好 需要 要 带 携带 提供 提交 所需 必备 预备 清单"
_MATERIAL_WORDS = " ".join((_COMMON, _DOCUMENT, _ACCESS))
_LINK_WORDS = " ".join((_COMMON, _DOCUMENT, _WEB, _FAILURE, """
    一直 一直在 总是 老是 后 之后 以后 点 点了 点进 点击 点击后 进去 点进去 加载 该 但是 怎么办
    你发 你给 提示 显示 已经 已 变成 只有 就 只 返回 出现 手机 手机端 电脑 浏览器 错误码
"""))
_PREP_WORDS = " ".join((_COMMON, _PREP, """
    什么 哪些 啥 些什么 些 哪几样 哪种 资料 材料 东西 文件 手续 流程 申请 办 办理 业务 第一次 必须 时
    开始 前 提前 第一步 事先 都 要用 得 该 应该 需 要不要 需要的 发一份 列一份 发
"""))


def _tokens(words: str) -> re.Pattern:
    return re.compile("|".join(sorted(set(words.split()), key=lambda w: (-len(w), w))))


def _vocabulary(words: str) -> frozenset[str]:
    return frozenset(words.split())


def _covered(text: str, vocab: frozenset[str]) -> bool:
    # Short bounded inputs only. Consider overlapping valid segmentations.
    starts = {0}
    bound = max(map(len, vocab))
    for end in range(1, len(text) + 1):
        if any(i in starts and text[i:end] in vocab for i in range(max(0, end - bound), end)):
            starts.add(end)
    return len(text) in starts


_DOC_NOUN = _tokens(_DOCUMENT)
_LINK_NOUN = _tokens(_WEB)
_SYMPTOM = _tokens(_FAILURE)
_GET = re.compile(
    r"领|获取|拿|获得|找|下载|索取|想要(?!的)|给我(?!的)|给一份|求|发(?:我|一份|个|下|吗|一下)|"
    r"还有吗|有吗|有没有|在哪|哪里|哪儿|^有.{1,24}吗$"
)
_REQUIREMENTS = re.compile(
    r"所需|必备|清单|(?:准备|备齐|备好|需|要|带|提供|提交).{0,5}(?:什么|哪些|啥|哪几样|哪种|吗)"
    r"|(?:怎么|如何|怎样|提前|要|该)(?:准备|备齐|备好)"
)
_PREP_OBJECT = re.compile(r"资料|材料|清单|文件|东西|办理|开始|流程|手续|申请|(?:准备|备齐|带|备好).{0,3}(?:什么|哪些|啥)")
_OUTBOUND_OR_PROXY = re.compile(
    r"发给你|给你发|给您发|发.{0,9}给(?:你|您)|怎么发|已经收到|收到你|"
    r"(?:帮忙|帮我|麻烦你|请你|请您|替我|代我).{0,3}(?:办|申请|提交|处理)"
)
_MATERIAL_VOCAB = _vocabulary(_MATERIAL_WORDS)
_WEB_VOCAB = _vocabulary(_LINK_WORDS)
_PREP_VOCAB = _vocabulary(_PREP_WORDS)


def classify(text: str) -> str:
    """Classify a single inbound message, never activate a paused conversation."""
    if not isinstance(text, str) or not text:
        return HUMAN
    text = unicodedata.normalize("NFKC", text).casefold()
    text = _SPACE.sub("", text)
    if _opt_out(text):
        return STOP
    if not text or len(text) > 96 or re.search(r'["“”「」『』‘’]', text):
        return HUMAN
    parts = [p for p in _SPLIT.split(text) if p and not _POLITE.fullmatch(p)]
    if len(parts) != 1:
        return HUMAN
    query = parts[0]
    if _OUTBOUND_OR_PROXY.search(query):
        return HUMAN
    if _LINK_NOUN.search(query) and _SYMPTOM.search(query) and _covered(query, _WEB_VOCAB):
        return LINK
    if (_REQUIREMENTS.search(query) and _PREP_OBJECT.search(query)
            and _covered(query, _PREP_VOCAB)):
        return PREP
    if _DOC_NOUN.search(query) and _GET.search(query) and _covered(query, _MATERIAL_VOCAB):
        return MATERIAL
    return HUMAN
