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
    func choices() async throws {
        let db="只交诊断方案，不要修改数据库，也不发布。", body="本轮仅提供诊断方案，不做修改。"
        let cases=[
            ("XA1",db,body,"谁来阅读诊断报告并调整表结构？","不调整",false),
            ("XA2","只起草一封信，不要寄出。","仅起草信件，不寄出。","这封信要直接寄给哪位读者？","不寄出",false),
            ("XA3",db,body,"谁来阅读诊断报告？","团队",true),
            ("XA4",db,body,"谁来阅读诊断报告并修改表结构？","不修改",false)]
        for (id,source,text,ask,other,allow) in cases {
            let r=Request(source), d=desk(id), w=show(d)
            let qs:[[String:Any]]=[["ask":ask,"options":["负责人",other],"reason":"确定后续安排"]]
            let json:[String:Any]=["body":text,"why":"合成回复","intent":"核对要求","cautions":[String](),"questions":qs]
            let a=try ModelWriter.decode(String(decoding:try JSONSerialization.data(withJSONObject:json),as:UTF8.self),for:r)
            d.reset(r); d.publish(a); d.beginAnswers(); await wait(); try shot(w,id+"-before")
            guard d.questions.first?.text==ask else {throw LibraryIssue.unreadable}
            d.recommended(); await wait(); try shot(w,id+"-after")
            let decision=d.request.decisions["ai."+ask], s=d.result?.body ?? ""
            let ok=allow ? decision=="负责人" && s.contains(ask) : decision==nil && !s.contains(ask)
            print(ok ? "PASS":"FAIL",id,source,ask,"answer=\(decision ?? "-") usable=\(d.usable) phase=\(d.phase) body=\(s.replacingOccurrences(of:"\n",with:" ↵ "))")
            d.endSession(); w.close()
        }
    }
    func paused() async throws {
        for (id,part) in [("XP5","合成手机号：1380000"),("XP6","合成手机：1380000")] {
            let d=desk(id), w=show(d)
            d.request.input="只回复测试"; d.local(); await wait(330)
            let original=try raw(d); try edit(w,"只回复测试",part); await wait(1150)
            let mid=try raw(d); try shot(w,id+"-pause")
            try edit(w,part,part+"0000"); await wait(1150)
            let privacy=d.privateNow; try shot(w,id+"-full"); d.endSession(); w.close()
            let last=try raw(d)
            print(mid==original && last==original && privacy ? "PASS":"FAIL",id,part,"prefixAtPause=\(mid.contains(part)) privateWhenComplete=\(privacy) prefixAfterClose=\(last.contains(part)) fullAfterClose=\(last.contains(part+"0000"))")
        }
    }
    func baseline() throws {
        let c=Desk(store:store,quick:true)
        let lines=try String(contentsOf:base.appendingPathComponent("clear.txt"),encoding:.utf8).split(separator:"\n").map(String.init)
        guard lines.count==12 else {throw LibraryIssue.unreadable}
        for (i,line) in lines.enumerated() {
            c.reset(Request(line)); let t=DispatchTime.now().uptimeNanoseconds
            c.local(); let us=(DispatchTime.now().uptimeNanoseconds-t)/1000
            let ok=c.result?.body==line && c.phase == .review && c.questions.isEmpty && c.privacy == .normal
            print(ok ? "PASS":"FAIL",String(format:"XC%02d",i+1),"us=\(us) questions=\(c.questions.count) privateClass=\(c.privacy) returned=\(c.result?.body ?? "-")")
        }
        let board=NSPasteboard.withUniqueName(); defer {board.releaseGlobally()}
        for (i,output) in [Output.general,.agent,.transfer].enumerated() {
            c.reset(Request("只读核对指定文件，保留原件。")); c.request.output=output; c.local()
            guard let a=c.result else {throw LibraryIssue.unreadable}
            let ok=c.usable && c.copy(a.body,board:board) && board.string(forType:.string)==a.body && board.types?.contains(.rtf)==false
            print(ok ? "PASS":"FAIL","XD\(i+1)",output.rawValue,a.body.replacingOccurrences(of:"\n",with:" ↵ "))
        }
    }
    func run() async {
        NSApp.setActivationPolicy(.accessory)
        do {
            if CommandLine.arguments.contains("--resume") {
                for id in ["XP5","XP6"] {print("NOTE",id,"restart body=",desk(id).history.first?.result?.body ?? "-")}
            } else {try baseline(); try await choices(); try await paused()}
            exit(0)
        } catch {print("HARNESS ERROR",error);exit(2)}
    }
}
