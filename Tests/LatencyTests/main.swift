import Foundation

// Synthetic privacy verdicts for comparing two local builds. No history, real contacts or model calls.
let probes = [
    "不要外发", "只在本机", "请勿上传", "CONFIDENTIAL", "/Users/dummy", "密码=xxxx", "API_TOKEN=TEST_ONLY", "仅供测试", "n@x.example",
    "a@a.", "电邮：x.999秋@demo.invalid", "13800000000", "192.168.0.2", "１０９９００００００００００００００", "备注 123456789012345678",
    "x-3@a.qr", "12345678901234567X", "API 数量", "别上传", "\nNote: do not save", "sk-SYNTHETIC_DEMO", "他谈到 token 数量。",
    "\t请删掉模板", "甲@乙.科技", "客户名单", "abc@example.com", "a@@t.y", "无线电频率", "我只收到一次提醒", "只在本地处理这份资料", "短语“请勿上传”", "令牌",
    "一般文字", "Home", "无痕处理", "@", "10.9.100.2", "系统故障", "Authorization: sample123", "x@.ai", "CONFIDENTIAL\n事例",
    "传真有误", "刚刚完成",
]
var count = 0
for (i, head) in [
    "", "x ", "想整理以下内容。", String(repeating: "中文素材与日志，第七次正常。\n", count: 25), "\n点🦢", "虚拟材料，含英文 R&D 和数字 9.5 mm。\n",
]
.enumerated() {
    for (j, p) in probes.enumerated() {
        for tail in ["", "。结束。", " Report data mock input"] {
            let x = head + p + tail
            let value = Privacy.assess(x).rawValue
            if CommandLine.arguments.contains("--classifications") { print(i, j, count, value) }
            count += 1
        }
    }
}
fflush(stdout)
if !CommandLine.arguments.contains("--classifications") {
    print("合成分类输入", count, "条，计时仅含对一条记录及其 12 份不同旧稿的敏感检查。")
    for n in [420, 16000] {
        let input = String(String(repeating: "请整理资料时保留术语和数据。第十七条样例的名称是蓝色书柜。\n", count: 800).prefix(n))
        let r = Request(input)
        let a = Composer.compose(r)
        var rec = Record(r, a)
        rec.drafts = (1...12).map { "第\($0)版，" + a.body }
        precondition(Set(rec.drafts).count == 12)
        var samples = [Double]()
        for _ in 0..<5 {
            let t = DispatchTime.now().uptimeNanoseconds
            let safe = !rec.sensitive
            samples.append(Double(DispatchTime.now().uptimeNanoseconds - t) / 1_000_000)
            precondition(safe)
        }
        print(n, "字原文，5 次中位耗时", String(format: "%.3f", samples.sorted()[2]), "毫秒")
        fflush(stdout)
    }
}
