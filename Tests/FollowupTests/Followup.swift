import AppKit
import ClarifyCore

@MainActor final class WindowChecks {
    let base: URL, host: AppDelegate, store: Library
    init(base: URL,host: AppDelegate) {
        self.base=base; self.host=host; store=Library(root:base.appendingPathComponent("fixture"))
    }
    func desk(_ id:String)->Desk { Desk(store:Library(root:base.appendingPathComponent(id))) }
    func wait(_ n:UInt64=250) async {try? await Task.sleep(nanoseconds:n*1_000_000)}
    func show(_ d:Desk) -> NSWindow {
        d.prefs.appearance = .light; let w=host.window(for:d); w.orderBack(nil); return w
    }
    func shot(_ w:NSWindow,_ id:String) throws {
        guard let v=w.contentView else {throw LibraryIssue.unreadable}
        v.layoutSubtreeIfNeeded(); w.displayIfNeeded()
        guard let b=v.bitmapImageRepForCachingDisplay(in:v.bounds) else {throw LibraryIssue.unreadable}
        v.cacheDisplay(in:v.bounds,to:b)
        try b.representation(using:.png,properties:[:])!.write(to:base.appendingPathComponent(id+".png"))
    }
    func edit(_ w:NSWindow,_ old:String,_ new:String) throws {
        func find(_ v:NSView)->[NSTextView] { (v as? NSTextView).map{[$0]} ?? v.subviews.flatMap(find) }
        guard let v=find(w.contentView!).first(where:{$0.isEditable && $0.string==old}) else { throw LibraryIssue.unreadable }
        v.insertText(new,replacementRange:NSRange(location:0,length:old.utf16.count))
        guard v.string==new else {throw LibraryIssue.unreadable}
    }
    func raw(_ d:Desk) throws ->String {
        let path=d.store.root.appendingPathComponent("Records")
        if !FileManager.default.fileExists(atPath:path.path){return ""}
        return try FileManager.default.contentsOfDirectory(at:path,includingPropertiesForKeys:nil)
            .filter{$0.pathExtension=="json"}.map{try String(contentsOf:$0,encoding:.utf8)}.joined(separator:"\n")
    }
    func privacy() async throws {
        for (id,text) in [("XP1","请不要把这段话发出去，也别把它存下来。帮我精简一下。"),("XP2","这段内容别发出去，历史里也别留。帮我精简一下。"),("XP3","请不要把这段话上传，也不要把它存入历史。帮我精简一下。")] {
            let d=desk(id), w=show(d); await wait()
            try edit(w,"",text); await wait(); d.local(); await wait(); d.preview(); await wait(510)
            let plan=Submission(d.request,questions:d.questions)
            let json=try raw(d), saved=try d.store.load().0.count
            print(json.isEmpty && d.modal == nil && plan.message==nil ? "PASS":"FAIL",id,text,"class=\(d.privacy) disk=\(saved) rawHasInput=\(json.contains(text)) preview=\(d.modal == .cloud) sheet=\(w.attachedSheet != nil) preparedIncludesInput=\(plan.message?.contains(text)==true) loading=\(d.loading)")
            if let sheet=w.attachedSheet {try shot(sheet,id+"-sheet")}
            d.modal=nil; await wait(380); try shot(w,id); d.endSession(); w.close()
        }
        let d=desk("XP4"), w=show(d); d.request.input="只回复测试"; d.local(); await wait(380)
        let prefix="合成收件人：recheck72@example", initial=try raw(d)
        try edit(w,"只回复测试",prefix); await wait(1150); let mid=try raw(d)
        try shot(w,"XP4-paused")
        try edit(w,prefix,prefix+".invalid"); await wait(1150); let complete=try raw(d)
        d.endSession(); w.close(); let last=try raw(d)
        print(!initial.isEmpty && initial==mid && mid==complete && complete==last && !last.contains("recheck72") ? "PASS":"FAIL","XP4 raw JSON unchanged at pause, completion, close:",initial==mid,initial==complete,initial==last)
    }
    let first="请给我一份周报。", second="只回复夏天", manual="手改标志-XT，保留核对附件。"
    func switchTask(_ id:String,_ viaAnswer:Bool,_ delay:UInt64) async throws {
        let d=desk(id), w=show(d); d.request.input=first; d.local(); d.recommended(); await wait(330)
        guard d.phase == .review, !d.questions.isEmpty, let body=d.result?.body else {throw LibraryIssue.unreadable}
        let t=ProcessInfo.processInfo.systemUptime
        try edit(w,body,manual); await wait(delay)
        guard d.result?.body==manual else {throw LibraryIssue.unreadable}
        if viaAnswer {d.beginAnswers(); await wait(165); guard d.phase == .ask else {throw LibraryIssue.unreadable}}
        d.phase = .write; d.focusKey=UUID(); await wait(220)
        let dt=Int((ProcessInfo.processInfo.systemUptime-t)*1000)
        try edit(w,first,second); await wait(230); d.local(); await wait(960)
        let rawText=try raw(d)
        print("NOTE",id,"manual in memory=true viaAnswer=\(viaAnswer) changeAfterMs=\(dt) diskHasManual=\(rawText.contains("手改标志-XT"))")
        d.endSession(); w.close()
    }
    let q=Question("ai.谁阅读？","谁阅读？",["甲组","乙组","丙组"],"确认受众")
    func revision() async throws {
        let d=desk("XV"), w=show(d); d.reset(Request("交接这项工作"))
        d.publish(Advice("原精修正文",explanation:"合成检查",interpretation:"交接",model:"fixture",questions:[q]))
        d.beginAnswers(); d.answer(q,"甲组"); d.finishLocal(); await wait(350)
        let old=d.result!.body
        try edit(w,old,old.replacingOccurrences(of:"甲组",with:"仅限甲组")); await wait(1100)
        guard try raw(d).contains("仅限甲组") else {throw LibraryIssue.unreadable}
        d.beginAnswers(); await wait()
        print(d.phase == .review && !d.error.isEmpty ? "PASS":"FAIL","XV1 before restart phase=\(d.phase) warning=\(d.error)")
        try shot(w,"XV1"); d.endSession(); w.close()
    }
    func restart() async throws {
        for id in ["XT1","XT2","XT3"] {
            let d=desk(id), w=show(d), rows=d.history
            guard let old=rows.first(where:{$0.request.input==first}),let now=rows.first(where:{$0.request.input==second}) else {throw LibraryIssue.unreadable}
            d.open(old); await wait()
            let retained=try raw(d).contains("手改标志-XT")
            print(old.result?.body==manual && now.result?.body==second && rows.count==2 ? "PASS":"FAIL",id,"restart rows=\(rows.count) rawHasManual=\(retained) first=\(old.result!.body.replacingOccurrences(of:"\n",with:" ↵ ")) second=\(now.result!.body)")
            try shot(w,id); w.close()
        }
        let d=desk("XV"),w=show(d); d.open(d.history.first!); await wait()
        d.beginAnswers(); await wait(); let warning=d.error
        if d.phase == .ask {d.answer(q,"丙组"); d.finishLocal(); await wait()}
        let body=d.result!.body
        print((!warning.isEmpty || !body.contains("仅限甲组")) ? "PASS":"FAIL","XV2 after restart warning=[\(warning)] decisions=\(d.request.decisions) usable=\(d.usable) body=\(body.replacingOccurrences(of:"\n",with:" ↵ "))")
        try shot(w,"XV2"); w.close()
    }
    func run() async {
        NSApp.setActivationPolicy(.accessory)
        do {
            if CommandLine.arguments.contains("--resume") {try await restart()}
            else {
                try await privacy(); try await switchTask("XT1",true,80); try await switchTask("XT2",false,80)
                try await switchTask("XT3",true,1150); try await revision()
            }
            exit(0)
        } catch {print("HARNESS ERROR",error);exit(2)}
    }
}
