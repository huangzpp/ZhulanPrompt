import Foundation
import AppKit
import SwiftUI
import ClarifyCore

// Only the debug fixture is substituted. App.swift, Desk, the UI and ClarifyCore are unchanged.
@MainActor final class WindowChecks {
    let base: URL
    let store: Library
    let host: AppDelegate
    var count=0, failures=0
    init(base:URL,host:AppDelegate) {
        self.base=base
        self.host=host
        self.store=Library(root:base.appendingPathComponent("fixtures"))
    }
    func library(_ name:String)->Library { Library(root:base.appendingPathComponent(name,isDirectory:true)) }
    func desk(_ name:String,quick:Bool=false)->Desk { Desk(store:library(name),quick:quick) }
    func expect(_ id:String,_ ok:Bool,_ detail:String="") {
        count += 1
        if !ok {failures += 1}
        print(ok ? "PASS":"FAIL",id,detail.replacingOccurrences(of:"\n",with:" ↵ "))
    }
    func obs(_ id:String,_ detail:String) {
        print("NOTE",id,detail.replacingOccurrences(of:"\n",with:" ↵ "))
    }
    func settle(_ ms:UInt64=230) async {try? await Task.sleep(nanoseconds:ms*1_000_000)}
    func shot(_ window:NSWindow,_ name:String) async throws {
        await settle()
        guard let view=window.contentView else {throw LibraryIssue.unreadable}
        view.layoutSubtreeIfNeeded()
        window.displayIfNeeded()
        let rect=view.bounds
        guard let bitmap=view.bitmapImageRepForCachingDisplay(in:rect) else {throw LibraryIssue.unreadable}
        view.cacheDisplay(in:rect,to:bitmap)
        guard let data=bitmap.representation(using:.png,properties:[:]) else {throw LibraryIssue.unreadable}
        try data.write(to:base.appendingPathComponent(name+".png"))
    }
    func editors(_ v:NSView)->[NSTextView] {
        (v as? NSTextView).map {[$0]} ?? v.subviews.flatMap {editors($0)}
    }
    func run() async {
        NSApp.setActivationPolicy(.accessory)
        do {
            if CommandLine.arguments.contains("--review-restore") {
                try await restore()
            } else {
                try await sessions()
                try await core()
                try await services()
                try await inspectOwnWindow()
                try await privacySessions()
            }
            print("SUMMARY",count-failures,"passed,",failures,"deviations,",count,"checks")
            exit(0) // A deviation is reported as a test result, not an infrastructure failure.
        } catch {
            print("HARNESS ERROR",error)
            exit(2)
        }
    }
}
