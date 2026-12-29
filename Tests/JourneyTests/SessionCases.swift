import AppKit
import ClarifyCore

extension WindowChecks {
    func sessions() async throws {
        let d=desk("clone")
        let main=host.window(for:d)
        main.orderBack(nil)
        d.prefs.appearance = .light
        d.request.input="请整理甲盘的资料，看看有没有缺的。"
        d.local()
        guard let scope=d.questions.first(where:{$0.id=="fileScope"}) else {throw LibraryIssue.unreadable}
        let grant="本次允许直接删除重复文件。"
        d.answer(scope,grant)
        d.finishLocal()
        let initial=d.current
        guard let prior=d.history.first(where:{$0.id==initial}) else {throw LibraryIssue.unreadable}
        expect("H01-original",prior.request.decisions[scope.id]==grant && prior.result?.body.contains(grant)==true)
        d.reset(prior.request) // HistoryRow → 作为新需求
        await settle()
        let next="请整理乙盘的资料，看看有没有缺的。"
        guard let editor=editors(main.contentView!).first(where:{$0.isEditable && $0.string==prior.request.input}) else {throw LibraryIssue.unreadable}
        editor.insertText(next,replacementRange:NSRange(location:0,length:editor.string.utf16.count))
        await settle()
        expect("H02-native-input",d.current != initial && d.request.input==next)
        let plan=Submission(d.request,questions:d.questions)
        expect("H03-clone-preview",plan.message?.contains(grant)==false && !plan.preview.contains(grant),plan.preview)
        d.local()
        expect("H04-clone-asks-again",d.phase == .ask && d.request.decisions[scope.id]==nil && d.result?.body.contains(grant) != true,"phase=\(d.phase) usable=\(d.usable) \(d.result?.body ?? "")")
        try await shot(main,"clone")
        d.open(prior)
        d.phase = .write
        await settle()
        d.request.input=next
        await settle()
        d.local()
        expect("H05-open-edit-control",d.phase == .ask && d.request.decisions[scope.id]==nil)
        main.close()

        let a=desk("rollback")
        let win=host.window(for:a)
        win.orderBack(nil)
        a.request.input="请整理第三批资料，看看有没有缺的。"
        a.local()
        a.answer(scope,scope.options[0])
        a.finishLocal()
        await settle()
        guard let typed=editors(win.contentView!).first(where:{$0.isEditable && $0.string==a.result?.body}) else {throw LibraryIssue.unreadable}
        typed.insertText("人工定稿-H06，仅复核清单。",replacementRange:NSRange(location:0,length:typed.string.utf16.count))
        await settle(1100)
        let before=try library("rollback").load().0.first
        expect("H06-manual-saved",before?.result?.body.contains("人工定稿-H06")==true)
        a.beginAnswers()
        await settle()
        a.answer(scope,scope.options[1])
        await settle(1200)
        let after=try library("rollback").load().0
        let manualKept=after.contains{$0.result?.body.contains("人工定稿-H06")==true || $0.drafts.contains(where:{$0.contains("人工定稿-H06")})}
        expect("H07-pending-answer-autosave",manualKept,"stored rows=\(after.count), result=\(after.first?.result != nil), drafts=\(after.first?.drafts.count ?? 0), in-memory edited body=\(a.result?.body.contains("人工定稿-H06")==true)")
        a.endSession()
        win.close()

        let depth=desk("depth")
        depth.request.input="请整理丁盘的资料，看看有没有缺的。"
        depth.local()
        let boundary="只查目录，绝不允许扫描内容。"
        depth.answer(scope,boundary)
        depth.finishLocal()
        depth.phase = .write
        depth.request.depth = .fast
        depth.local()
        expect("H08-depth-change",depth.request.decisions[scope.id]==boundary && depth.result?.body.contains(boundary)==true,depth.result?.body ?? "nil")

        let persisted=desk("restart")
        persisted.request.input="把“下周见”翻译成英文，只输出译文。"
        persisted.local()
        persisted.result?.body="人工修改-R09，请保留这一版。"
        persisted.toggleFavorite()
        persisted.reformat(.agent)
        persisted.endSession()

        let edited=desk("new-source")
        edited.request.input="只回复春天"
        edited.local()
        edited.result?.body="第一条专属正文"
        edited.save()
        edited.phase = .write
        edited.request.input="只回复夏天"
        edited.changedInput()
        edited.local()
        obs("H09-inherited-versions","\(edited.previousBodies)")
        edited.previous()
        expect("H10-restore-consistency",!edited.usable || edited.request.input=="只回复春天" || edited.result?.body != "第一条专属正文","source=\(edited.request.input), body=\(edited.result?.body ?? "-"), usable=\(edited.usable)")

        let inc=desk("incognito")
        let privWin=host.window(for:inc)
        privWin.orderBack(nil)
        inc.request.input="普通记录 I-0"
        inc.local()
        inc.reset()
        inc.togglePrivate()
        let trace="INCOG-"+UUID().uuidString
        inc.request.input=trace
        inc.request.facts=trace+"-facts"
        inc.local()
        inc.result?.body=trace+"-manual"
        inc.reformat(.transfer)
        inc.save()
        await settle(1050)
        inc.endSession()
        await settle()
        let records=try library("incognito").load().0
        let bytes=try JSONEncoder().encode(records)
        expect("H11-incognito",records.count==1 && !String(decoding:bytes,as:UTF8.self).contains(trace) && inc.request.input.isEmpty && inc.result==nil && inc.previousBodies.isEmpty)
        expect("H12-incognito-editor-clear",!editors(privWin.contentView!).contains{$0.string.contains(trace)})
        privWin.close()

        let auto=desk("confidential")
        auto.request.input="仅限内部，这次仅本机处理。"
        auto.local()
        auto.save()
        auto.preview()
        expect("H13-local-only-control",auto.privateNow && auto.history.isEmpty && auto.modal == nil && auto.usable)
        auto.endSession()
        let prefs=desk("preference")
        var style=prefs.prefs
        style.saveHistory=false
        style.guidance="每次都加上附录"
        prefs.apply(style)
        prefs.request.input="只回复“好”，不要加附录。"
        prefs.local()
        expect("H14-current-beats-preference",prefs.result?.body==prefs.request.input,prefs.result?.body ?? "-")
        prefs.endSession()
        expect("H15-no-history-prefs",prefs.history.isEmpty && prefs.result==nil && prefs.request.input.isEmpty)
    }
    func restore() async throws {
        let r=desk("restart")
        guard let first=r.history.first else {throw LibraryIssue.unreadable}
        expect("R01-cold-start",r.request.input.isEmpty && r.result==nil && r.history.count==1)
        r.open(first)
        expect("R02-restored-star-and-version",r.star && r.request.output == .agent && r.usable && r.previousBodies.last=="人工修改-R09，请保留这一版。")
        let d=desk("rollback")
        guard let changed=d.history.first else {throw LibraryIssue.unreadable}
        d.open(changed)
        expect("R03-reopen-mid-edit",d.result?.body.contains("人工定稿-H06")==true || d.previousBodies.contains(where:{$0.contains("人工定稿-H06")}),"phase=\(d.phase) result=\(d.result != nil) drafts=\(d.previousBodies.count) choices=\(d.request.decisions)")
        let p=desk("preference")
        expect("R04-history-disabled",!p.prefs.saveHistory && p.incognito && p.history.isEmpty)
        let i=desk("incognito")
        expect("R05-incognito-restart",i.history.count==1 && i.history.first?.request.input=="普通记录 I-0")
    }
}
