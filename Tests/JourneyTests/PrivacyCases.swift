import AppKit
import ClarifyCore

extension WindowChecks {
    func privacySessions() async throws {
        let d=desk("partial")
        let w=host.window(for:d)
        w.orderBack(nil)
        await settle()
        let fragment="接收人示例：demo45@example"
        guard let entry=editors(w.contentView!).first(where:{$0.isEditable}) else {throw LibraryIssue.unreadable}
        entry.insertText(fragment,replacementRange:NSRange(location:0,length:0))
        await settle(1200)
        expect("D01-partial-ordinary",d.history.first?.request.input==fragment && !d.privateNow)
        entry.insertText(".invalid",replacementRange:NSRange(location:entry.string.utf16.count,length:0))
        await settle(1100)
        expect("D02-private-on-completion",d.privateNow && d.privacy == .internalData)
        try await shot(w,"partial")
        d.endSession()
        let saved=try library("partial").load().0
        expect("D03-partial-draft",!saved.contains(where:{$0.request.input.contains(fragment)}),"on disk=\(saved.map{ $0.request.input })")
        w.close()
        let repair=desk("empty-first")
        repair.changeKind(.repair)
        repair.request.previous="已有稿件 PREV-D04"
        repair.request.correction="保留首段，删除第二段 CORR-D04"
        repair.request.facts="补充材料 FACT-D04"
        let prior=repair.request
        var p=repair.prefs
        p.appearance = .light
        repair.apply(p)
        expect("D04-repair-preference",repair.request==prior,"kind=\(repair.request.kind) previous=\(repair.request.previous.count) correction=\(repair.request.correction.count) facts=\(repair.request.facts.count)")
        let known=desk("main-retain")
        known.request.input="独立需求，文字待填。"
        known.request.facts="材料 A"
        var pp=known.prefs
        pp.appearance = .light
        known.apply(pp)
        expect("D05-preference-control",known.request.facts=="材料 A" && !known.request.input.isEmpty)
        let ordinary=desk("incognito")
        if let record=ordinary.history.first {
            let exported=Export.handoff(record,includeInput:true)
            try exported.write(to:base.appendingPathComponent("ordinary-export.md"),atomically:true,encoding:.utf8)
            expect("D06-ordinary-export",!exported.contains("INCOG-") && exported.contains("普通记录 I-0"))
        } else {throw LibraryIssue.unreadable}
        let explicit=desk("explicit-off")
        explicit.togglePrivate()
        explicit.request.input="无痕开关切换前的演示段"
        explicit.local()
        explicit.togglePrivate()
        await settle(1050)
        let restored=try library("explicit-off").load().0
        obs("D07-explicit-switch","history deliberately re-enabled; retained=\(restored.count), message=\(explicit.notice)")
        let blank=desk("private-appearance")
        let blankWindow=host.window(for:blank)
        blankWindow.orderBack(nil)
        blank.togglePrivate()
        blank.notice=""
        try await shot(blankWindow,"privacy-before-style")
        expect("D08-manual-on",blank.privateNow && blank.incognito)
        var newPrefs=blank.prefs
        newPrefs.appearance = .light
        blank.apply(newPrefs)
        let afterAppearance=blank.privateNow
        blank.request.input="仅供演示的草稿 D09"
        blank.local()
        blank.notice=""
        try await shot(blankWindow,"privacy-after-style")
        blank.endSession()
        blankWindow.close()
        let data=try library("private-appearance").load().0
        expect("D09-private-after-appearance",afterAppearance && data.isEmpty,"private after theme save=\(afterAppearance), persisted=\(data.count)")
    }
}
