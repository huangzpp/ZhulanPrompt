import AppKit
import SwiftUI
import ClarifyCore

// Self-contained, nonactivating test surface. Events go only to our own NSPanel,
// never to the global event queue, any other process, the front window or the keyboard.
@MainActor private final class FixturePanel:NSPanel {
    override var canBecomeMain:Bool {false}
    override var canBecomeKey:Bool {false}
    func localTap(_ x:CGFloat,_ y:CGFloat) {
        guard let view=contentView else {return}
        precondition(!isKeyWindow && !isMainWindow)
        let pt=NSPoint(x:x,y:view.bounds.height-y)
        for type in [NSEvent.EventType.leftMouseDown,.leftMouseUp] {
            guard let e=NSEvent.mouseEvent(with:type,location:pt,modifierFlags:[],timestamp:ProcessInfo.processInfo.systemUptime,windowNumber:windowNumber,context:nil,eventNumber:1,clickCount:1,pressure:1) else {continue}
            sendEvent(e)
        }
    }
}

extension WindowChecks {
    func inspectOwnWindow() async throws {
        let d=desk("multi",quick:true)
        d.reset(Request("请写周报。"))
        d.local()
        guard let q=d.questions.first else {throw LibraryIssue.unreadable}
        let initial=q.options[0]+"、"+q.options[1]
        let w=FixturePanel(contentRect:NSRect(x:0,y:0,width:670,height:495),styleMask:[.titled,.nonactivatingPanel],backing:.buffered,defer:false)
        w.isReleasedWhenClosed=false
        w.becomesKeyOnlyIfNeeded=true
        let view=NSHostingView(rootView:Workbench(desk:d))
        view.sizingOptions=[]
        w.contentView=view
        w.orderBack(nil)
        await settle()
        w.localTap(565,150)
        await settle()
        w.localTap(90,220)
        await settle()
        w.localTap(90,270)
        await settle()
        w.localTap(598,368)
        await settle()
        expect("U01-first-multi",d.request.decisions[q.id]==initial,d.request.decisions[q.id] ?? "-")
        d.finishLocal()
        await settle()
        d.beginAnswers()
        try await shot(w,"multi-entry")
        w.localTap(565,150)
        try await shot(w,"multi-select")
        w.localTap(90,270)
        try await shot(w,"multi-uncheck")
        w.localTap(598,368)
        await settle()
        d.finishLocal()
        try await shot(w,"multi-applied")
        expect("U02-remove-second",d.request.decisions[q.id]==q.options[0] && d.result?.body.contains(q.options[1])==false,d.result?.body ?? "-")
        expect("U03-panel-never-key",!w.isMainWindow && !w.isKeyWindow)
        obs("U04-current","before=\(initial); after=\(d.request.decisions[q.id] ?? "-")")
        w.close()
        try await previewToggles()
    }
    func previewToggles() async throws {
        let d=desk("toggle-ui",quick:true)
        d.request.input="改写 PREVIEW-SOURCE"
        d.request.facts="附注 PREVIEW-MATERIAL"
        d.request.guidance="措辞 PREVIEW-STYLE"
        d.request.decisions["audience"]="选择 PREVIEW-CHOICE"
        let w=FixturePanel(contentRect:NSRect(x:0,y:0,width:556,height:488),styleMask:[.titled,.nonactivatingPanel],backing:.buffered,defer:false)
        w.isReleasedWhenClosed=false
        w.becomesKeyOnlyIfNeeded=true
        let view=NSHostingView(rootView:CloudSheet(desk:d))
        view.sizingOptions=[]
        w.contentView=view
        w.orderBack(nil)
        await settle()
        func text() -> String {editors(view).first(where:{!$0.isEditable})?.string ?? ""}
        expect("U05-visible-context",["PREVIEW-SOURCE","PREVIEW-MATERIAL","PREVIEW-STYLE","PREVIEW-CHOICE"].allSatisfy{text().contains($0)})
        func findButtons(_ v:NSView)->[NSButton] {
            if let b=v as? NSButton {return [b]}
            return v.subviews.flatMap{findButtons($0)}
        }
        func checkboxes() ->[NSButton] {
            findButtons(view).filter{ b in
                let rect=b.convert(b.bounds,to:nil)
                return rect.width<=24 && rect.height<=24 && abs((view.bounds.height-rect.midY)-92)<12
            }.sorted{ $0.convert($0.bounds,to:nil).midX < $1.convert($1.bounds,to:nil).midX }
        }
        try await shot(w,"preview-toggle-start")
        // Recent SwiftUI draws the checkbox itself. Always tap the real labels
        // in this panel and verify the resulting text, even without NSButton peers.
        let native = checkboxes().count == 4
        guard text() == Submission(d.request,questions:d.questions).preview,
              !native || checkboxes().map({$0.state}) == [.on,.on,.on,.off]
        else { throw LibraryIssue.unreadable }
        var mask=7
        for target in [6,4,5,1,0,2,3,7] {
            let index=(mask ^ target).trailingZeroBitCount
            let buttons=checkboxes()
            guard !native || buttons.count==4,index<3 else {throw LibraryIssue.unreadable}
            w.localTap([55,148,250][index],92)
            await settle()
            mask=target
            let plan=Submission(d.request,questions:d.questions,material:target & 1 != 0,preference:target & 2 != 0,decisions:target & 4 != 0)
            expect("U1\(target)-native-choice",text()==plan.preview && !d.loading && d.result==nil,"mask=\(target), actual=\(checkboxes().map{$0.state.rawValue}), length=\(text().count)")
            if target==0 {try await shot(w,"preview-toggle-removed")}
        }
        guard !native || checkboxes().count==4 else {throw LibraryIssue.unreadable}
        w.localTap(494,92)
        await settle()
        let full=Submission(d.request,questions:d.questions).message
        expect("U18-full-text",text()==full && !d.loading && d.result==nil,"native length=\(text().count) prepared=\(full?.count ?? -1) states=\(checkboxes().map{$0.state.rawValue})")
        try await shot(w,"preview-toggle-full")
        w.close()
    }
}
