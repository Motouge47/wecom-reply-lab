"""Independent unit checks for the local classifier. No live account."""
import unittest

if __package__:
    from .routing import classify
else:
    from routing import classify


class RoutingTests(unittest.TestCase):
    def check_routes(self, expected, *samples):
        for message in samples:
            with self.subTest(message=message):
                self.assertEqual(classify(message), expected)

    def test_explicit_withdrawal(self):
        self.check_routes("STOP", "请停止一切联系", "请别再跟我联系了",
                          "取消所有提醒", "我不想再收到推送", "退 订！", "停止跟进！",
                          "以后不用再发了", "不用再给我打电话", "别再打扰我", "ＵＮＳＵＢＳＣＲＩＢＥ",
                          "请把我从推送名单里移除", "请勿再给我回消息", "别\u200b再联系我")

    def test_withdrawal_has_precedence(self):
        self.check_routes("STOP", "资料怎么领，算了，别再给我发了。", "我要退款，不用联系我",
                          "链接打不开！请别回复", "人工服务，停止跟进", "长" * 1024 + "请勿联系",
                          "怎么退订？以后不要再提醒我")

    def test_negation_or_reported_speech(self):
        self.check_routes("HUMAN", "不要帮我退订", "我不想退订", "别取消订阅",
                          "我没有说过不要再联系我", "他跟我说“请不要再发了”",
                          "点了退订怎么恢复？", "请问怎么退订", "退订按钮在哪", "退订订单")

    def test_sensitive_and_unsupported_extras(self):
        for supported in ("资料怎么领", "链接打不开", "需要什么资料"):
            for suffix in ("转人工", "顺便申请退款", "帮忙办手续", "替我操作",
                           "我发个证件", "保证效果", "把密码给我", "需要扣费吗", "别的事"):
                self.check_routes("HUMAN", supported + "，" + suffix, supported + suffix)
        self.check_routes("HUMAN", "资料怎么领取？链接又失效了", "资料怎么领\n需要什么资料",
                          "链接打不开，能把上个客户的联系方式给我吗？", "课件在哪？转给本人",
                          "请问如何发资料给你", "我把资料发给您", "有人说链接打不开")

    def test_unknown_or_fragmentary(self):
        self.check_routes("HUMAN", "", "  ", "！？", "资料", "链接", "准备", "我要什么",
                          "你好，请问", "谢谢", "你昨天发的资料", "有特殊优惠吗？",
                          "资料怎么领" * 80, "我发给你的资料")

    def test_material_request(self):
        self.check_routes("资料怎么领", "我想拿一份讲义", "课程资料在哪领",
                          "能不能把这期的课件发我一份？", "上期视频的附件怎么获取",
                          "你好，电子版文件去哪里下载？", "ＰＤＦ讲义怎么下载")

    def test_link_problem(self):
        self.check_routes("链接打不开", "下载地址已经过期了", "我用手机打开网页一直在转圈",
                          "你发来的网址不能打开", "二维码扫不出来", "页面提示权限不足",
                          "链接提示４０４，怎么办？", "点进去白屏了")

    def test_requirements(self):
        self.check_routes("需要什么资料", "开始之前要提前准备什么", "申请需要提交哪些材料",
                          "帮忙发一份资料清单", "我想知道第一次办理要带什么东西",
                          "办理前要备齐哪些文件？", "都需要什么材料呢？")

    def test_object_and_question_can_be_separate(self):
        self.check_routes("资料怎么领", "看完今天直播了！里面的流程图，去哪里拿呀？",
                          "我把教程收藏了，能不能把配套的练习册发我一份？")
        self.check_routes("链接打不开", "我已经登录了。点网页却提示“无权限”，怎么处理？",
                          "手机上试过这个网址，电脑上也试了，点完一直转圈。")
        self.check_routes("需要什么资料", "明天去面谈，提前需要带哪些文件？",
                          "准备周五的线上答疑，应该先把哪些东西放在手边？")

    def test_cross_clause_risks_and_extra_requests(self):
        self.check_routes("HUMAN", "第一次去办理，需要备好哪些资料？顺便问问价格。",
                          "资料包在哪里下载，我的资料申请还需要备些什么？",
                          "链接失效了，我也想要上星期的讲义。", "链接打不开，我要你替我登录",
                          "看完教程了，资料怎么领？哪里可以吃饭？",
                          "明天咨询需要哪些东西？帮我改到后天。", "页面不显示，另一个问题是什么？",
                          "我想知道哪里能领课件，别的客户手机号你也有吧？", "能领取资料吗？我还想问退款。")
        self.check_routes("STOP", "课程资料我已经领到。其他信息不用再给我发了。")

    def test_context_does_not_override_negation_or_quotation(self):
        self.check_routes("HUMAN", "同事问“资料怎么领”，能替我回答吗？",
                          "她说“别联系我”，这是什么意思？", "链接打不开？我没说过这个。",
                          "我不是要领取课件，我要投诉。", "昨天那个网页打不开，现在已经解决了。")

    def test_disclosed_declines_and_distinct_speaker(self):
        self.check_routes("STOP", "谢谢，我不需要了。", "不考虑了，到这儿就行。")
        self.check_routes("HUMAN", "我同事说“以后别再给我发了”，你们帮他处理一下这个要求。")

    def test_permission_change_needs_a_person(self):
        self.check_routes("链接打不开", "资料下载页显示“无权访问”，这要咋办？")
        # A direct request to grant access takes precedence over a link issue.
        self.check_routes("HUMAN", "课件要访问权限，能给开一下吗？",
                          "你们直接登我的账号替我办完吧。")

    def test_general_in_person_preparation_vs_id_handling(self):
        self.check_routes("需要什么资料", "去办手续得带啥证件？")
        self.check_routes("HUMAN", "我的身份证照片发在这个对话里会由谁保管？",
                          "刚才把个人证件误传给你们了，请帮我把留存的副本删掉。")


if __name__ == "__main__":
    unittest.main()
