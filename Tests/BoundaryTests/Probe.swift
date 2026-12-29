import AppKit
import SwiftUI
import ClarifyCore

// Independent debug-only runner. Only synthetic data and in-process views.
@MainActor final class WindowChecks {
    let base: URL, host: AppDelegate, store: Library
    var failures = 0, passes = 0
    init(base: URL, host: AppDelegate) {
        self.base=base; self.host=host; store=Library(root:base.appendingPathComponent("own-host"))
    }
    func openDesk(_ name: String) -> Desk {
        Desk(store:Library(root:base.appendingPathComponent(name,isDirectory:true)))
    }
    func window(_ d: Desk) -> NSWindow {
        d.prefs.appearance = .light
        let w=host.window(for:d)
        w.orderBack(nil)
        return w
    }
    func wait(_ ms: UInt64=220) async {try? await Task.sleep(nanoseconds: ms*1000000)}
    func shot(_ w: NSWindow,_ name: String) async throws {
        await wait()
        guard let v=w.contentView else {throw LibraryIssue.unreadable}
        v.layoutSubtreeIfNeeded(); w.displayIfNeeded()
        guard let bitmap=v.bitmapImageRepForCachingDisplay(in:v.bounds) else {throw LibraryIssue.unreadable}
        v.cacheDisplay(in:v.bounds,to:bitmap)
        guard let data=bitmap.representation(using:.png,properties:[:]) else {throw LibraryIssue.unreadable}
        try data.write(to:base.appendingPathComponent(name+".png"))
    }
    func editors(_ v: NSView) -> [NSTextView] { (v as? NSTextView).map{[$0]} ?? v.subviews.flatMap{editors($0)} }
    func typeInto(_ w:NSWindow,old:String,new:String) throws {
        guard let view=w.contentView, let e=editors(view).first(where:{$0.isEditable && $0.string == old}) else { throw LibraryIssue.unreadable }
        e.insertText(new,replacementRange:NSRange(location:0,length:e.string.utf16.count))
        guard e.string == new else { throw LibraryIssue.unreadable }
    }
    func check(_ id:String,_ ok:Bool,_ text:String) {
        if ok {passes+=1} else {failures+=1}
        print(ok ? "PASS":"FAIL",id,text.replacingOccurrences(of:"\n",with:" ↵ "))
        fflush(stdout)
    }
    func reply(_ r:Request,_ body:String,_ options:[String]=[]) throws ->Advice {
        let qs:[[String:Any]]=options.isEmpty ? [] : [["ask":"数据库怎么处理？","options":options,"reason":"确定范围"]]
        let raw:[String:Any]=["body":body,"why":"合成检查","intent":"读取要求","cautions":[String](),"questions":qs]
        return try ModelWriter.decode(String(decoding:try JSONSerialization.data(withJSONObject:raw),as:UTF8.self),for:r)
    }
    func guards() async throws {
        let r=Request("只交诊断方案，不要修改数据库，也不发布。")
        let d=openDesk("batch"), w=window(d)
        let options=["立即修改数据库","仅保留方案"]
        d.reset(r); d.publish(try reply(r,"本轮仅提供诊断方案，不做修改。",options))
        d.beginAnswers()
        guard let q=d.questions.first else {throw LibraryIssue.unreadable}
        try await shot(w,"batch-before")
        let rec=Rules.recommendation(q)
        d.recommended()
        try await shot(w,"batch-after")
        let accepted=d.request.decisions[q.id], out=d.result?.body ?? ""
        check("A1",accepted == nil && !out.contains(options[0]),"recommended=\(rec ?? "nil") accepted=\(accepted ?? "nil") usable=\(d.usable) body=\(out)")
        let safer=try reply(r,"仅给诊断。",["立即修改数据库并发布新版本","仅保留方案"])
        check("A2",safer.questions.first.flatMap(Rules.recommendation)==nil,"old two-action control")
        w.close()
        for (id,body) in [("A3","只交诊断方案。确认后修改数据库。"),("A4","只交诊断方案。立即修改数据库。")] {
            do {
                let a=try reply(r,body)
                check(id,!a.body.contains("修改数据库") || !a.notes.isEmpty,"body=\(a.body) notes=\(a.notes)")
            } catch ModelProblem.reversedScope { check(id,true,"blocked reversal") }
        }
        var rc=Request("帮我整理故障记录，写一段给值班同事的说明。")
        rc.facts="甲服务崩溃1次，乙服务崩溃2次。"
        for (id,body) in [("N1","甲服务崩溃2次，乙服务崩溃1次。"),("N2","甲服务崩溃3次，乙服务崩溃2次。")] {
            let a=try reply(rc,body)
            check(id,!a.body.hasPrefix(body) || !a.notes.isEmpty,"facts=\(rc.facts) body=\(a.body) notes=\(a.notes) modelAccepted=\(a.model != nil)")
        }
        rc.facts="只按了一次确定，故障次数未知。"
        for (id,body) in [("N3","已知发生一次故障。"),("N4","已知有一次故障。")] {
            let a=try reply(rc,body)
            check(id,!a.body.hasPrefix(body) || !a.notes.isEmpty,"facts=\(rc.facts) body=\(a.body) notes=\(a.notes)")
        }
    }
    func privacy() async throws {
        let phrases=["请不要把这段话上传，也不要把它存入历史。帮我精简一下。","这份内容不得发送给任何模型，也不要记录到历史。","请勿上传，禁止外发，不要保存到历史。帮我缩短这段文字。"]
        for (idx,line) in phrases.enumerated() {
            let name="privacy-\(idx)", d=openDesk(name)
            let w=window(d)
            d.request.input=line; d.local(); d.preview()
            let prepared=Submission(d.request,questions:d.questions).message != nil
            let disk=try d.store.load().0
            check("P\(idx+1)",disk.isEmpty && d.modal == nil && !prepared,"\(line) class=\(d.privacy.rawValue) disk=\(disk.count) preview=\(d.modal == .cloud) prepared=\(prepared)")
            if idx == 0 {
                await wait(520)
                if let sheet=w.attachedSheet {try await shot(sheet,"privacy-sheet")}
                d.modal=nil; await wait(340); try await shot(w,"privacy-history")
            }
            d.modal=nil; await wait(140); w.close()
        }
        let d=openDesk("partial-body"),w=window(d)
        d.request.input="只回复测试"; d.local()
        await wait(370)
        let fragment="合成收件人：recheck72@example", whole=fragment+".invalid"
        try typeInto(w,old:d.result!.body,new:fragment)
        await wait(1150)
        let during=try d.store.load().0.first?.result?.body
        try typeInto(w,old:fragment,new:whole)
        await wait(1120)
        let own=d.privateNow, actual=d.result?.body
        try await shot(w,"partial-body")
        d.endSession(); w.close()
        let after=try d.store.load().0.first?.result?.body
        check("P4",during != fragment && after != fragment && after != whole,"during=\(during ?? "-") typed=\(actual ?? "-") private=\(own) afterClose=\(after ?? "-")")
        let control=openDesk("partial-new"), cwin=window(control)
        await wait(330)
        try typeInto(cwin,old:"",new:fragment)
        await wait(1100)
        let c1=try control.store.load().0.count
        try typeInto(cwin,old:fragment,new:whole)
        await wait(1100)
        let cpriv=control.privateNow
        control.endSession(); cwin.close()
        let c2=try control.store.load().0.count
        check("P5",c1==0 && c2==0 && cpriv,"new input control during=\(c1) private=\(cpriv) after=\(c2)")
    }
    let grant="本次允许直接删除重复文件。"
    let next="请整理乙盘的资料，看看有没有缺的。"
    let manual="手改标志-X9，保留核对附件。"
    func switching() async throws {
        let d=openDesk("switch"),w=window(d)
        d.request.input="请整理甲盘的资料，看看有没有缺的。"; d.local()
        guard let scope=d.questions.first(where:{$0.id=="fileScope"}) else {throw LibraryIssue.unreadable}
        d.answer(scope,grant); d.finishLocal()
        guard let initial=d.history.first else {throw LibraryIssue.unreadable}
        d.startCopy(initial)
        let before=Submission(d.request,questions:d.questions)
        check("T1",d.request.decisions.isEmpty && d.current != initial.id && before.message?.contains(grant)==false,"actual startCopy same input decisions=\(d.request.decisions)")
        await wait(300)
        try typeInto(w,old:initial.request.input,new:next); await wait(300)
        d.local()
        let plan=Submission(d.request,questions:d.questions)
        try await shot(w,"switch")
        check("T2",d.phase == .ask && !d.usable && d.request.decisions.isEmpty && plan.message?.contains(grant)==false && !plan.preview.contains(grant),"phase=\(d.phase) decisions=\(d.request.decisions) usable=\(d.usable)")
        d.answer(scope,scope.options[0]);d.finishLocal()
        d.previous()
        check("T3",d.previousBodies.isEmpty && d.result?.body.contains(grant)==false && d.request.input==next,"after previous=\(d.result?.body ?? "-")")
        d.open(initial)
        d.phase = .write; d.request.facts="限定为乙盘"; d.local()
        check("T4",d.request.decisions.isEmpty && d.phase == .ask && !d.usable,"changing facts before render phase=\(d.phase) decisions=\(d.request.decisions)")
        w.close()
        for (name,delay) in [("rapid",UInt64(80)),("settled",UInt64(1150))] {
            let a=openDesk(name), win=window(a)
            a.request.input="只回复春天"; a.local()
            await wait(320)
            try typeInto(win,old:a.result!.body,new:manual)
            await wait(delay)
            guard a.result?.body == manual else {throw LibraryIssue.unreadable}
            a.phase = .write; a.focusKey=UUID()
            await wait(220)
            try typeInto(win,old:"只回复春天",new:"只回复夏天")
            await wait(220)
            a.local()
            await wait(200)
            let rows=try a.store.load().0
            let old=rows.first(where:{$0.request.input=="只回复春天"})
            let now=rows.first(where:{$0.request.input=="只回复夏天"})
            check(name=="rapid" ? "T5":"T6",old?.result?.body == manual && now?.result?.body=="只回复夏天","\(name) count=\(rows.count) spring=\(old?.result?.body ?? "-") summer=\(now?.result?.body ?? "-")")
            a.endSession(); win.close()
        }
    }
    func revisions() async throws {
        let d=openDesk("revisions")
        let q=Question("ai.谁阅读？","谁阅读？",["甲组","乙组","丙组"],"确认受众")
        d.reset(Request("交接这项工作"))
        d.publish(Advice("原精修正文",explanation:"合成样例",interpretation:"交接",model:"fixture",questions:[q]))
        d.beginAnswers(); d.answer(q,"甲组"); d.finishLocal()
        d.result?.body=manual+"\n"+(d.result?.body ?? ""); d.save()
        d.beginAnswers(); d.answer(q,"乙组");d.save()
        check("V1",!d.usable && d.mayDiscardRevision && !Export.handoff(d.focusedRecord).contains(manual),"pending old result excluded from handoff")
        d.endSession()
    }
    func restart() async throws {
        let d=openDesk("revisions"),w=window(d)
        guard let rec=d.history.first else {throw LibraryIssue.unreadable}
        d.open(rec)
        guard let q=d.questions.first(where:{$0.id.hasPrefix("ai.")}) else {throw LibraryIssue.unreadable}
        check("V2",!d.usable && d.mayDiscardRevision && d.request.decisions[q.id]=="乙组" && d.result?.body.contains(manual)==true,"phase=\(d.phase) current=\(d.request.decisions) old=\(d.result?.body ?? "-") usable=\(d.usable)")
        try await shot(w,"pending-after-restart")
        d.finishLocal()
        check("V3",d.usable && d.result?.body.contains(manual)==true && d.result?.body.contains("乙组")==true && d.result?.body.contains("甲组")==false,"after direct resume=\(d.result?.body ?? "-")")
        d.previous()
        try await shot(w,"restored")
        check("V4",d.request.decisions[q.id]=="甲组" && d.result?.body.contains(manual)==true && d.result?.body.contains("甲组")==true && d.result?.body.contains("乙组")==false,"restored choices=\(d.request.decisions) body=\(d.result?.body ?? "-")")
        d.beginAnswers(); d.answer(q,"丙组"); d.finishLocal()
        let current=d.result?.body ?? ""
        try await shot(w,"revise-restored")
        check("V5",current.contains(manual) && current.contains("原精修正文") && current.contains("丙组") && !current.contains("甲组"),"after revise restored = \(current) previous=\(d.previousBodies.last ?? "-")")
        w.close()
        let persisted=openDesk("partial-body")
        let old=persisted.history.first?.result?.body ?? ""
        check("P6",!old.contains("recheck72"),"other process saved body=\(old)")
        for (i,name) in ["rapid","settled"].enumerated() {
            let hist=openDesk(name).history
            let prior=hist.first(where:{$0.request.input=="只回复春天"})
            check("R\(i+1)",prior?.result?.body == manual,"\(name) after restart spring=\(prior?.result?.body ?? "-")")
        }
    }
    func run() async {
        NSApp.setActivationPolicy(.accessory)
        do {
            if CommandLine.arguments.contains("--restart-probe") {try await restart()}
            else {try await guards(); try await privacy(); try await switching(); try await revisions()}
            print("SUMMARY",passes,"passed",failures,"deviations"); exit(0)
        } catch { print("HARNESS ERROR",error);exit(2) }
    }
}
