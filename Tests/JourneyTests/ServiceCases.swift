import AppKit
import ClarifyCore

extension WindowChecks {
    // Only in-process Service fixtures and unique pasteboards. Never activate a target,
    // ask for Accessibility permission, call capture/replace on another process or send a key.
    func services() async throws {
        let board=NSPasteboard.withUniqueName()
        let separate=NSPasteboard.withUniqueName()
        defer {board.releaseGlobally(); separate.releaseGlobally(); host.serviceFixture=nil}
        let source="只回复收到"
        func invoke(_ s:String,_ evaluate:@escaping (Desk,NSPasteboard)->Void) -> (String?,String?) {
            board.clearContents()
            board.setString(s,forType:.string)
            host.serviceFixture=evaluate
            var error:NSString?
            host.clarifySelection(board,userData:nil,error:&error)
            return (error as String?,board.string(forType:.string))
        }
        let copied=invoke(source) { state,_ in
            state.result?.body="已经编辑的新稿"
            self.expect("S01-copy-other-board",state.copy(state.result!.body,board:separate) && separate.string(forType:.string)=="已经编辑的新稿")
            state.onCloseQuick?()
        }
        expect("S02-close-no-replace",copied.0 != nil && copied.1==source)
        let ambiguous="帮忙整理照片资料。"
        let dismiss=invoke(ambiguous) { state,_ in
            self.expect("S03-ask-auto",state.quick && state.incognito && state.phase == .ask)
            state.recommended()
            state.onCloseQuick?()
        }
        expect("S04-close-mid-interview",dismiss.0 != nil && dismiss.1==ambiguous)
        let stale=invoke(source) { state,_ in
            state.request.input="原话已经另改"
            state.changedInput()
            state.replace()
            self.expect("S05-unchanged-required",state.dirty && !state.usable)
            NSApp.abortModal()
        }
        expect("S06-no-stale-body",stale.0 != nil && stale.1==source)
        let late=invoke(source) { state,pb in
            state.result?.body="要返回的新稿"
            state.replace()
            pb.clearContents()
            pb.setString("源应用已改变",forType:.string)
        }
        expect("S07-revalidate-after-confirm",late.0 != nil && late.1=="源应用已改变")
        let yes=invoke(source) { state,_ in
            state.result?.body="人工核对的结果📝"
            state.replace()
        }
        expect("S08-confirm-manual",yes.0==nil && yes.1=="人工核对的结果📝")
        let padded="  只回复收到\n"
        let exact=invoke(padded) { state,_ in
            self.obs("S09-no-change-explanation",state.result?.explanation ?? "")
            state.replace()
        }
        expect("S10-whitespace-roundtrip",exact.0==nil && exact.1==padded,"before=\(padded.debugDescription) after=\(exact.1?.debugDescription ?? "-")")
        let blocked="口令=EXAMPLE_ONLY"
        var entered=false
        let refused=invoke(blocked) { _,_ in entered=true; NSApp.abortModal() }
        expect("S11-protected",!entered && refused.0 != nil && refused.1==blocked)
        let sequence="A\u{0301}"
        let equalLooking="\u{00c1}"
        expect("S12-utf16",!SelectionTicket.unchanged(old:sequence,now:equalLooking,oldRange:CFRange(location:1,length:2),newRange:CFRange(location:1,length:1)))
        let text="正文👨‍👩‍👧‍👦📝"
        let range=CFRange(location:55,length:text.utf16.count)
        expect("S13-emoji-sequence",SelectionTicket.unchanged(old:text,now:text,oldRange:range,newRange:range))
        expect("S14-location",!SelectionTicket.unchanged(old:text,now:text,oldRange:range,newRange:CFRange(location:56,length:range.length)))
        let limit=Request(String(repeating:"甲",count:16000))
        expect("S15-input-limit",limit.issue==nil,"input=\(limit.input.count) content=\(limit.content.count) issue=\(limit.issue ?? "-")")
        expect("S16-no-service-history",try store.load().0.isEmpty)
    }
}
