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


if __name__ == "__main__":
    unittest.main()
