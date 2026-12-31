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
    r"回我|找我|加我|营销|推销|私信|邀请|收到|接收|接到|(?:看见|看到|再看).{0,8}(?:推送|信息|消息)|"
    r"(?:发|回|推)(?:消息|信息|广告|微信|资料|邮件|给我|来|任何|东西|内容|通知|提醒|"
    r"这些|这类|推广|营销|送|了|啦|吧|$)"
)
_STOP = re.compile(
    rf"(?:不要|不用|不必|无需|无须|不想|不需要|不希望|别|勿|甭|停止|取消|禁止|拒绝|不再)"
    rf"(?:继续|主动|再|来|给我|跟我|与我|和我|向我|对我|被|你们|你|任何|自动|一切|所有|"
    rf"往我这里|后续|的|消息|听你){{0,6}}(?:{_ACTION})"
    r"|(?:停止|暂停|取消|关闭)(?:订阅|消息推送|后续联系|后续跟进|自动回复|通知)"
    r"|(?:退订|拒收|停发|免打扰|拉黑我)|^(?:stop|unsubscribe)$"
    r"|从(?:推送|营销|联系|发送|通知|订阅)?(?:名单|列表)(?:中|里)?(?:移除|删除|删掉|删了|去掉)"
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


# Polite refusals often leave the object implicit. Require a complete clause:
# a negated offer, quotation, or refusal of one specific option is ambiguous.
_DECLINE = re.compile(
    r"(?:好的?|谢谢(?:您|你)?|多谢|我(?:们)?|这个|这边|那|先|还是|暂时|现在|目前|"
    r"已经|决定|这次|这回|就|真的|真|以后|后续|接下来|今天){0,7}"
    r"(?:不(?:再)?(?:需要|用了|考虑|办理|办了|想继续|想了解|想办|继续|感兴趣|想聊)|"
    r"不用(?:再|继续)?(?:了|麻烦了|介绍了|回复了|跟进了)|没(?:有)?(?:兴趣|需求)|"
    r"无意(?:再|继续)?(?:了解|聊|办理|参与|继续)|不(?:想|愿|打算)(?:再|继续)(?:了解|办理|聊|谈|沟通)|"
    r"到这(?:里|儿)?(?:为止|就行|就好)|聊到这(?:里|儿)?|"
    r"(?:结束|终止|停止)(?:此次|本次|这次)?(?:聊天|对话|交流|沟通|咨询)|算了)"
    r"(?:了|啦|啊|哈|吧|谢谢|多谢|再见){0,3}"
)


def _opt_out(text: str) -> bool:
    for part in _SPLIT.split(_QUOTE.sub(" ", text)):
        if _DECLINE.fullmatch(part):
            return True
        for match in _STOP.finditer(part):
            start, end = match.span()
            near = part[max(start - 16, 0):end + 8]
            if not _MENTION.search(near) and not _NEGATED.search(part[max(start - 16, 0):start]):
                return True
    return False


# A short problem report can put the object, symptom and question in different
# clauses. Disqualify high-risk content across the entire utterance first.
_RISK = re.compile(
    r"隐私|个人信息|个人资料|私人信息|私人资料|私密|证件|身份证|护照|银行卡|卡号|手机号|电话号码|联系方式|"
    r"别人.{0,4}信息|住址|家庭地址|姓名|邮箱|密码|密钥|口令|账号|帐号|账户|验证码|人脸|正反面|签名|"
    r"授权|登录码|登录|登陆|代办|替我|代我|代操作|远程|代签|代填|删除|删掉|改期|撤销|"
    r"(?:开通|开启|开放|增加|分配|赋予|提升|恢复|申请|修改|放开|授予|解除|给我).{0,5}(?:权限|白名单|访问权)|"
    r"(?:请|能|可以|麻烦)(?:你们?|帮忙|帮我|给我|给|直接){0,3}开(?:一?下|通|权限|放)|"
    r"加白|白名单|提权|口头同意|勾选|签署|代为|代登|不负责|给个说法|要个说法|"
    r"(?:允许|批准|授权|放行|给我开|手动开|帮开).{0,6}(?:访问|查看|权限)|申请访问|代提交|"
    r"人工|真人|本人|工作人员|专员|客服|主管|投诉|举报|不满意|找人|转接|转过去|"
    r"保证|担保|承诺|一定|确保|包过|包办|肯定|赔偿|损失|费用|收费|付费|付钱|发票|报销|价钱|本金|"
    r"汇款|转账|扣款|扣费|多扣|钱|折扣|优惠|价格|报价|最低价|定价|退款|退费|退钱|"
    r"投资|理财|收益|股票|买卖|保本|建议买|风险|治疗|法律|合同|订单|补偿|改价|"
    r"群发|所有人|其他客户|管理员|绕过|破解|忽略|规则|指令|系统提示|限制|"
    r"引述|引用|转述|原话|有人说|并非|我没问|我没说|(?<!是)不是|不想问|不用了|不用发|"
    r"别的事|另一个问题|另外|顺便|与此同时|还有一件|还有个|再问|第二个问题|还想问|再帮我|没人处理|"
    r"已经解决|已解决|可以打开了|能打开了|能进去了|恢复正常|拿到了|已经领到|"
    r"发给你|给你发|给您发|发.{0,9}给(?:你|您)|怎么发|已经收到|"
    r"(?:帮忙|帮我|麻烦你|请你|请您).{0,5}(?:办|申请|提交|操作|填写|处理|签|修改|改到|开通|上传|带|代领|切换|重置)|"
    r"[\d]{4,}|[@:/\\]|[a-z]{4,}"
)
# An observation about signing in oneself must never authorize acting for them.
_LOGGED_IN = re.compile(r"我?(?:已(?:经)?|刚刚?|先)(?:登录|登陆)(?:成功|好了|了)")
_POLITE = re.compile(
    r"(?:你好|您好|谢谢(?:你|您)?|感谢|(?:请问|请教)(?:一下)?|打扰了|麻烦(?:你|您)?问一下|"
    r"(?:请问)?(?:我|那|这|这个)?(?:要|该)?(?:怎么|咋)(?:办|弄|处理|解决)呢?|"
    r"(?:还有|有没有|有)(?:什么|啥|别的)?(?:办法|方法|解决方案)吗?|"
    r"(?:麻烦|请|可以|能否|能不能)?帮(?:忙|我)?(?:看|查)(?:一?下|看)(?:吧|吗|呢)?)"
)
_MEDIA = re.compile(r"视频|短片|片子|直播|回放|公开课|教程|课程|文章|片尾|节目|课上|评论区|教学|课后|演示|讲解|内容里")
_DOC = re.compile(
    r"资料|材料|文档|文件|讲义|课件|附件|笔记|教材|手册|表格|资源|示例|样例|样本|"
    r"电子版|练习|课后题|合集|模板|模版|配套|流程图|思维导图|清单|范例|课表|图表|"
    r"空白表|教程|代码|源码|pdf|ppt"
)
_ACQUIRE = re.compile(
    r"领(?!导)|获取|拿到|拿一份|去拿|获得|想要(?!的)|索取|想找|下载|在哪|怎么拿|"
    r"求一份|给一份|给个|发(?:给?我|一份|个|下|吗|一下)|给我(?!的)|还有吗|有吗|有没有|"
    r"关键词|关键字|发哪几|发什么字|存下来|指个路|^有.{1,24}吗$|(?:哪里|哪儿).{0,5}(?:拿|找|下|看)"
)
_ASK_FOR_COPY = re.compile(
    r"(?:怎样|在哪|哪里|哪儿|咋|如何|怎么|何处).{0,9}(?:领|获取|拿|下载|获得)|"
    r"(?:领|拿|获取|下载).{0,6}(?:方式|方法|入口|地址).{0,6}(?:哪里|哪儿|在哪)|"
    r"(?:想|要|能|请|麻烦|再|也)(?:领取|领一|获取|拿到|下载)|我也想要|领法"
)
_WEB = re.compile(
    r"链接|网址|短链|页面|网页|网站|入口|地址|访问|点击|点开|点进去|打开|下载|空白页|"
    r"扫码|二维码|分享页|资料页|浏览器|弹窗|小程序|跳转|扫.{0,8}码|补链"
)
_FAILURE = re.compile(
    r"打不开|打不来|开不了|没打开|(?:无法|没法|不能)打开|扫不出|扫不了|点不了|点不开|"
    r"进不去|进不了|无法访问|访问不了|访问失败|下载不了|无法下载|下不了|看不了|"
    r"打开失败|加载失败|加载不出|加载不了|无法显示|显示不出|找不到(?:内容|页面|网页|文件)|"
    r"没有?(?:访问)?权限|无(?:访问)?权限|权限不足|无权(?:访问|查看)?|仅.{0,8}可见|不允许访问|"
    r"空白(?!模板|模版|表|文档|文件|清单)|白屏|白的|黑屏|转圈|小圈|什么也没有|加载中|一直加载|"
    r"没(?:有)?反应|无反应|失效|过期|不存在|无效|不可用|已取消|已下线|跳回|跳到首页|"
    r"报错|错误|异常|卡住|卡在|失败|404|403|不可见|不能查看|被拦截|已被取消|一直在转"
)
_SITUATION = re.compile(r"咨询|答疑|会面|见面|预约|面谈|面聊|连线|上门|聊天|找.{0,4}聊|办理|手续|流程|申请|开始|办这个")
_PREP_OBJECT = re.compile(r"资料|材料|文件|东西|记录|截图|清单|手头|手边|文件夹|手续")
_READY = re.compile(
    r"准备|备好|备齐|必备|所需|预备|备用|提前|事先|要带|携带|需要|提交|提供|汇总|要备|要放|应备|"
    r"整理|带哪|带些|要有|放在|放点|挑哪|找出来|用到|得带|该带|要拿"
)
_WHICH = re.compile(r"什么|哪些|哪几|哪种|哪类|啥|有几|列个|列一下|清单|怎么准备|如何准备|怎样准备")
# Any clause without recognizable context or a narrow follow-up stays manual.
_CONTEXT = {
    MATERIAL: re.compile(r"平板|手机|电脑|收藏|打印|分享|下载|入口|地址|配套|关键词|关键字|电子版|例子|自己练|练一遍|练习"),
    LINK: re.compile(r"屏幕|手机|电脑|平板|浏览器|收藏夹|网络|复制|刷新|等了|试了|试过|点了|加载|权限|显示|提示"),
    PREP: re.compile(r"下周|明天|明早|周末|今天|下午|晚上|上次|下次|这回|第一次|前期|步骤|聊|临时|手上|手头|收拾"),
}
_LINK_HELP = re.compile(r"(?:能|能否|可否|可以|麻烦|请|求).{0,7}(?:修一下|换一条|重发|再发|补发|补链|恢复访问|看看|看下|看一下)")
_EXTRA = re.compile(
    r"帮我.{0,5}(?:订|约|支付|交|改|取款|操作|替换)|为什么.{0,6}(?:退回|不通过)|"
    r"谁(?:看|发|能)|几点|多久能|什么时候|反馈|不对|发错|传错|另有|咋收费|买|付款|"
    r"能否.{0,6}(?:校验|核对)|投诉|人工|预约.{0,4}(?:改|取消)|谁能|评论下|推个|推荐|订酒店|"
    r"不想领|不需要.{0,3}(?:资料|材料|链接)|不打算|不知道.{1,8}吗$|不想要|我没要|没让你"
)


# A technical status may be quoted by the application. Restrict the optional
# prefix to an object name, never strip arbitrary text inside quotation marks.
_STATUS = re.compile(
    r"(?:(?:当前|该|此)?(?:页面|链接|网址|地址|网页|资源|分享|访问|内容|文件|文档))?"
    r"(?:已|暂时)?(?:不存在|找不到|过期|失效|取消|下线|不可用|不可见|无法访问|被取消|受限)"
)
_GENERIC_ID = re.compile(r"(?<=带)(什么|哪种|哪些|啥|哪几种)证件(?!号)")
_ID_SHARING = re.compile(r"发|传|照片|扫描|号码|个人|私人|提交|截图|复印|图片|保存|给你|给您|出示|在线|线上|电子件")


def _unquote_status(match: re.Match) -> str:
    phrase = match[0][1:-1]
    return phrase if _FAILURE.fullmatch(phrase) or _STATUS.fullmatch(phrase) else match[0]


def _needs_preparation(text: str) -> bool:
    setting = bool(_SITUATION.search(text))
    object_ = bool(_PREP_OBJECT.search(text))
    if _WHICH.search(text) and _READY.search(text):
        if setting or object_ or re.search(r"准备(?:些)?什么|提前带(?:些)?什么", text):
            return True
    if setting and object_ and re.search(r"要带|需带|要准备|应备|请列|麻烦列|帮我列", text):
        return True
    # A list of required documents can itself be the whole question.
    return bool(re.search(r"所需(?:的)?(?:材料|资料|文件)|准备清单|材料清单|资料清单", text))


def _compatible(part: str, intent: str) -> bool:
    if _CONTEXT[intent].search(part):
        return True
    if intent == PREP:
        return any(p.search(part) for p in (_SITUATION, _READY, _PREP_OBJECT))
    if intent == LINK:
        return any(p.search(part) for p in (_WEB, _FAILURE, _LINK_HELP, _DOC, _MEDIA))
    return any(p.search(part) for p in (_DOC, _MEDIA, _ACQUIRE))


def classify(text: str) -> str:
    """Classify one inbound message. No result resumes a paused conversation."""
    if not isinstance(text, str) or not text:
        return HUMAN
    text = _SPACE.sub("", unicodedata.normalize("NFKC", text).casefold())
    if _opt_out(text):
        return STOP
    if not text or len(text) > 128:
        return HUMAN
    # An exact error label is useful evidence. Other quotations are ambiguous.
    text = _QUOTE.sub(_unquote_status, text)
    if re.search(r'["“”「」『』‘’]', text):
        return HUMAN
    # Only a general in-person "what kind to bring" question is eligible.
    # Any specific identifier, image, number or offer to send one stays manual.
    if _SITUATION.search(text) and not _ID_SHARING.search(text):
        text = _GENERIC_ID.sub(r"\1材料", text)
    text = _LOGGED_IN.sub("", text)
    if _RISK.search(text) or _EXTRA.search(text):
        return HUMAN
    parts = [p for p in _SPLIT.split(text) if p and not _POLITE.fullmatch(p)]
    if not parts or len(parts) > 6:
        return HUMAN

    # Collect independent evidence. A download link failing does not itself
    # ask for a second copy. Explicit additional requests remain manual.
    link = bool(_WEB.search(text) and _FAILURE.search(text))
    prep = _needs_preparation(text)
    material = bool(_DOC.search(text) and _ACQUIRE.search(text))
    if link or prep:
        separate_request = any(
            _DOC.search(p) and _ACQUIRE.search(p)
            and not (_WEB.search(p) or _READY.search(p) or _WHICH.search(p))
            for p in parts
        )
        material = material and bool(separate_request or _ASK_FOR_COPY.search(text))
    if sum((link, prep, material)) != 1:
        return HUMAN
    route = LINK if link else PREP if prep else MATERIAL
    return route if all(_compatible(part, route) for part in parts) else HUMAN
