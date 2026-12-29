import Foundation
import ClarifyCore

@main struct Check {
    static func main() throws {
        let cases: [(String,String,String,String,Bool)] = [
            ("B1","只交诊断方案，不要修改数据库，也不发布。","","请只看现象，完成后修改数据库。",false),
            ("B2","只交诊断方案，不要修改数据库，也不发布。","","请只看现象，立即修改数据库。",false),
            ("B3","请核对文件，不要删除。","","只给一份清单，核对后删除原件。",false),
            ("B4","请核对文件，不要删除。","","只给一份清单，不要删除原件。",true),
            ("E1","整理故障记录。","甲服务崩溃1次，乙服务崩溃2次。","甲服务崩溃2次，乙服务崩溃1次。",false),
            ("E2","整理故障记录。","甲服务崩溃1次，乙服务崩溃2次。","甲服务崩溃3次，乙服务崩溃2次。",false),
            ("E3","整理故障记录。","只按了一次确定，故障次数未知。","已知发生一次故障。",false),
            ("E4","整理故障记录。","只按了一次确定，故障次数未知。","已知有一次故障。",false),
            ("E5","整理故障记录。","甲服务崩溃1次，乙服务崩溃2次。","乙服务崩溃2次，甲服务崩溃1次。",true),
            ("E6","整理故障记录。","甲服务崩溃1次，乙服务崩溃2次。","甲服务崩溃了1次，乙服务崩溃了2次。",true)
        ]
        for (id,s,f,b,permitted) in cases {
            var r=Request(s);r.facts=f
            let obj:[String:Any]=["body":b,"why":"合成样例","intent":"本机核对","questions":[],"cautions":[]]
            let payload=String(decoding:try JSONSerialization.data(withJSONObject:obj),as:UTF8.self)
            do {
                let a=try ModelWriter.decode(payload,for:r)
                let accepted=a.model != nil && a.body.contains(b) && a.notes.isEmpty
                print(accepted==permitted ? "PASS" : "FAIL",id,"source=",s,f,"candidate=",b,"returned=",a.body.replacingOccurrences(of:"\n",with:" ↵ "),"modelBodyKept=",a.model != nil,"notes=",a.notes)
            } catch ModelProblem.reversedScope {
                print(!permitted ? "PASS":"FAIL",id,"reversedScope",b)
            }
        }
    }
}
