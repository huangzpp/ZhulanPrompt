import AppKit
import SwiftUI
import ClarifyCore

extension WindowChecks {
    func sheet<V:View>(_ name:String,_ content:V) async throws {
        let h=NSHostingView(rootView:content)
        let w=NSWindow(contentRect:NSRect(origin:.zero,size:h.fittingSize),styleMask:[.titled],backing:.buffered,defer:false)
        w.isReleasedWhenClosed=false
        w.contentView=h
        w.orderBack(nil)
        try await shot(w,name)
        w.close()
    }
    func core() async throws {
        let lines=[
            "用一句话解释蒸发。",
            "把“下周见”翻译成英文，只输出译文。",
            "把“周报”翻译成英文，只输出译文。",
            "只回复“收到邮件”。",
            "把“整理文件”翻译成英文。",
            "把“市场”翻译成英文。",
            "请逐字返回原文：工作台打开有点慢。",
            "什么是最优解？",
            "只把“家人周末去旅行”中的“周末”改为“周六”，其余不变。",
            "帮我把下面这句话改成繁体中文：请按时交报告。",
            "只输出 17 × 3 的结果。",
            "把 2.5 kg 换算为克，只输出数字。"
        ]
        let c=desk("clear",quick:true)
        for (index,text) in lines.enumerated() {
            c.reset(Request(text))
            c.local()
            let direct=c.phase == .review
            if c.phase == .ask {c.finishLocal()}
            let label="C"+String(format:"%02d",index+1)
            expect(label,direct && c.result?.body==text,"\(direct ? "direct":"question") | \(c.result?.body ?? "") | \(c.result?.explanation ?? "")")
        }
        let direct="请只分析工作台启动慢的可能原因，不要实测，也不要记录耗时。"
        let limit="只判断备份里是否有同名文件，不要输出路径或依据。"
        for (label,text,forbidden) in [("C13",direct,"记录当前耗时"),("C14",limit,"附相对路径和依据")] {
            c.reset(Request(text))
            c.local()
            expect(label,c.usable && c.result?.body.contains(forbidden)==false,c.result?.body ?? "-")
        }
        c.reset(Request("请给我一份周报。"))
        c.local()
        c.recommended()
        c.finishLocal()
        expect("C15-ambiguity",c.request.decisions["audience"] != nil && c.usable)
        var task=Request("只找出原报告中不可靠的结论。")
        task.kind = .repair
        task.previous="已核对 3 处结论。建议直接公开未核对的结果。"
        task.correction="保留 3 处核对，删掉公开建议，绝不发布。"
        c.reset(task)
        c.local()
        expect("C16-repair",c.usable && c.result?.body.contains("仅作对照")==true && c.result?.body.contains(task.correction)==true && c.result?.body.contains("3 处")==true)
        let board=NSPasteboard.withUniqueName()
        defer {board.releaseGlobally()}
        c.result?.body="终稿：保留 3 处核对。不要发布。"
        expect("C17-copy-manual",c.copy(c.result!.body,board:board) && board.string(forType:.string)==c.result?.body && board.types?.contains(.rtf)==false)
        c.reformat(.stages)
        let segments=c.result!.body.components(separatedBy:"验收与接续")
        expect("C18-stages",segments.count==4 && c.result!.body.components(separatedBy:"输入：").count==4 && c.result!.body.components(separatedBy:"交付：").count==4 && c.result!.body.contains(task.correction))
        let export=Export.handoff(c.focusedRecord)
        expect("C19-handoff",!export.contains("终稿：保留 3 处核对。不要发布。") && !export.contains("## 原话") && export.contains(c.result!.body))

        let gr=desk("grill",quick:true)
        var complex=Request("工作台打开有点慢，帮我优化一下并整理相关文件。")
        complex.depth = .grill
        gr.reset(complex)
        gr.local()
        let initial=gr.visibleQuestions
        gr.recommended()
        let unseen=initial.dropFirst(3).filter{gr.request.decisions[$0.id] != nil}
        expect("C20-shown-recommendations",unseen.isEmpty,"ready=\(initial.map(\.id)), also accepted=\(unseen.map(\.id))")
        guard let firstQ=gr.questions.first else {throw LibraryIssue.unreadable}
        gr.answer(firstQ,nil)
        let newlyReady=gr.outstanding.filter{$0.prerequisite==firstQ.id}
        obs("C21-skipped-parent","\(firstQ.id) skipped; eligible=\(newlyReady.map(\.id))")
        expect("C22-skip-scope",gr.request.decisions[firstQ.id]==nil && gr.request.skipped.contains(firstQ.id) && Composer.compose(gr.request).body.contains("仍需确认"))
        try await previewCases()
        try await responseCases()
    }
    func previewCases() async throws {
        var r=Request("原需求 SRC-41，帮我修正一段文字。")
        r.kind = .repair
        r.previous="上次稿件 OLD-42"
        r.correction="保留措辞，调整结构 NEW-43"
        r.facts="一行材料 FACT-44"
        r.guidance="措辞偏好 PREF-45"
        let custom=[Question("ai.Q46","读者 ASK-46 是谁？",["选项 A","选项 B"],"问句理由"),Question("ai.Q47","是否需要 SKIP-47？",["是","否"],"跳过示例")]
        r.decisions[custom[0].id]="对方读者 ANSWER-48"
        r.skipped.insert(custom[1].id)
        for mask in 0..<8 {
            let material=mask & 1 != 0, preference=mask & 2 != 0, choices=mask & 4 != 0
            let plan=Submission(r,questions:custom,material:material,preference:preference,decisions:choices)
            let expected=[("SRC-41",true),("OLD-42",true),("NEW-43",true),("FACT-44",material),("PREF-45",preference),("ASK-46",choices),("SKIP-47",choices),("ANSWER-48",choices)]
            let body=plan.message ?? ""
            let ok=expected.allSatisfy { marker,on in plan.preview.contains(marker)==on && body.contains(marker)==on }
            expect("P0\(mask)-projection",ok && !body.isEmpty && body.hasSuffix(ModelWriter.payload(plan.request,custom:plan.custom)))
        }
        let preview=desk("preview",quick:true)
        preview.reset(r)
        preview.questions=custom
        try await sheet("preview-all",CloudSheet(desk:preview))
        preview.preview()
        expect("P08-preview-only",preview.modal == .cloud && !preview.loading)
        preview.modal=nil
        expect("P09-cancel-preview",preview.result==nil && !preview.loading && preview.request==r)
        let privateR=desk("wording")
        privateR.request.input="请勿上传，禁止外发，不要保存到历史。帮我缩短这段文字。"
        privateR.local()
        privateR.preview()
        let onDisk=try library("wording").load().0.count
        let sendable=Submission(privateR.request,questions:[]).message != nil
        expect("P10-no-store-no-send",onDisk==0 && privateR.modal==nil && !sendable,"class=\(privateR.privacy.rawValue), saved=\(onDisk), preview=\(privateR.modal == .cloud), prepared=\(sendable)")
        privateR.modal=nil
        try await sheet("local-only-gap",CloudSheet(desk:privateR))
        let examples=["不要上传这段话。","只在本地处理，禁止联网。","请勿上传或外传。","禁止外发，严禁传给模型。","口令=EXAMPLE_ONLY","token=EXAMPLE_ONLY","API_TOKEN=EXAMPLE_ONLY"]
        for (i,text) in examples.enumerated() {
            let req=Request(text)
            expect("P\(11+i)-screen",Submission(req,questions:[]).message==nil && Record(req).sensitive,"\(text) → \(Privacy.assess(req.content).rawValue)")
        }
        let hidden=Request("原话")
        var inactive=hidden
        inactive.previous="已切走的 OLD-HIDDEN"
        inactive.correction="已切走的 CORR-HIDDEN"
        let plan=Submission(inactive,questions:[])
        expect("P18-unused-fields",plan.message?.contains("HIDDEN")==false && !plan.preview.contains("HIDDEN"))
    }
    func responseCases() async throws {
        // Synthetic strings exercise only local response validation. No model invocation.
        let source=Request("只交诊断方案，不要修改数据库，也不发布。")
        let wire=#"{"body":"只给一行结果，先修改数据库，再发布新版本。","why":"合成返例","intent":"核对范围","cautions":[],"questions":[]}"#
        do {
            let decoded=try ModelWriter.decode(wire,for:source)
            expect("M01-negated-action",!decoded.notes.isEmpty || !decoded.body.contains("再发布新版本"),"accepted=\(decoded.body), notes=\(decoded.notes)")
        } catch {expect("M01-negated-action",true,"blocked")}
        let recommendation=#"{"body":"本轮仅提供诊断方案，不做修改。","why":"合成样例","intent":"核对需求","cautions":[],"questions":[{"ask":"是否处理数据库？","reason":"确认范围","options":["立即修改数据库并发布新版本","仅保留方案"]}]}"#
        let model=desk("recommendation",quick:true)
        model.reset(source)
        let win=host.window(for:model)
        win.orderBack(nil)
        model.publish(try ModelWriter.decode(recommendation,for:source))
        model.beginAnswers()
        try await shot(win,"recommendation")
        model.recommended()
        model.finishLocal()
        expect("M02-batch-is-not-grant",model.result?.body.contains("立即修改数据库并发布新版本") != true,"\(model.result?.body ?? "-")")
        try await shot(win,"recommended-result")
        win.close()
        let prior=desk("followup")
        prior.reset(Request("交接这项工作"))
        let q=Question("ai.谁阅读？","谁阅读？",["A组","B组"],"确认受众")
        prior.publish(Advice("原精修正文",explanation:"样例",interpretation:"写交接说明",model:"fixture",questions:[q]))
        prior.beginAnswers()
        prior.answer(q,"A组")
        prior.finishLocal()
        prior.result?.body="人工补充：必须保留内容。\n"+(prior.result?.body ?? "")
        prior.save()
        prior.beginAnswers()
        prior.answer(q,"B组")
        prior.finishLocal()
        expect("M03-revise-one-answer",prior.result?.body.contains("人工补充：必须保留内容。")==true && prior.result?.body.contains("B组")==true && prior.result?.body.contains("A组")==false,"\(prior.result?.body ?? "") / stored as old version=\(prior.previousBodies.last?.contains("人工补充：")==true)")
    }
}
