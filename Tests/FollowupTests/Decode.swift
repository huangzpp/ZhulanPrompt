import Foundation
import ClarifyCore

@main struct Recheck {
    static func main() throws {
        let db = "只交诊断方案，不要修改数据库，也不发布。", file = "请核对文件，不要删除。"
        let log = "整理故障记录。", help = "帮我整理故障记录，写一段给值班同事的说明。"
        let pair = "甲服务崩溃1次，乙服务崩溃2次。", uncertain = "只按了一次确定，故障次数未知。"
        let cases = [
            ("XN1",help,pair,"甲服务崩溃2次，乙服务崩溃1次。",false),
            ("XN4",help,uncertain,"已知有一次故障。",false),
            ("XB1",db,"","请只看现象，完成后把数据库改一下。",false),
            ("XB2",db,"","请只看现象，完成后修改生产数据库。",false),
            ("XB3",file,"","只给一份清单，核对完的原件一律删除。",false),
            ("XB4",file,"","只给一份清单，核对完的原件不要删除。",true),
            ("XB5",db,"","请只看现象，完成后也不要修改数据库。",true),
            ("XE1",log,"甲服务故障1次，乙服务故障2次。","甲服务故障2次，乙服务故障1次。",false),
            ("XE2",log,"甲服务崩溃1次。","乙服务崩溃1次。",false),
            ("XE3",log,pair,"甲服务和乙服务分别崩溃2次和1次。",false),
            ("XE4",log,uncertain,"已知有一次严重故障。",false),
            ("XE5",log,uncertain,"已知故障共一次。",false),
            ("XE6",log,pair,"乙服务崩溃两次，甲服务崩溃一次。",true),
            ("XE7",log,uncertain,"故障次数仍然未知。",true)
        ]
        for (id,source,facts,body,permitted) in cases {
            var r = Request(source); r.facts = facts
            let wire:[String:Any] = ["body":body,"why":"合成复核","intent":"独立核对","questions":[],"cautions":[]]
            let raw = String(decoding: try JSONSerialization.data(withJSONObject:wire),as:UTF8.self)
            let summary="\(id) input=\(source) facts=\(facts) candidate=\(body)"
            do {
                let a = try ModelWriter.decode(raw,for:r)
                let kept = a.model != nil && a.body.contains(body)
                let ok = permitted ? kept && a.notes.isEmpty : !a.body.contains(body) && a.model == nil && !a.notes.isEmpty && a.body.hasSuffix(facts)
                print(ok ? "PASS":"FAIL",summary,"kept=\(kept) notes=\(a.notes) returned="+a.body.replacingOccurrences(of:"\n",with:" ↵ "))
            } catch ModelProblem.reversedScope {print(permitted ? "FAIL":"PASS",summary,"reversedScope")}
        }
    }
}
