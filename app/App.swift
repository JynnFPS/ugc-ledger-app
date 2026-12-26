// UGC Ledger: a small Mac app for tracking UGC campaigns, posts and earnings.
// A normal Mac window around a web page (index.html, bundled in the app), the same way
// Morning Focus is built. No server: the page hands its data to this file, which keeps it in
//   ~/Library/Application Support/UGC Ledger/data.json
// and keeps backups in the backups/ folder next to it:
//   data-YYYY-MM-DD.json          your data as it was before the first change that day (last 30 kept)
//   before-import-….json, before-wipe-….json   taken right before an import or "Delete everything" (last 20 kept)
import Cocoa
import WebKit
import UniformTypeIdentifiers

let APP_NAME = "UGC Ledger"
let FM = FileManager.default
// UGC_LEDGER_TRY=name opens the app with its own empty data and accounts, to try it as a new person. Letters and numbers only.
let TRY_AS: String? = ProcessInfo.processInfo.environment["UGC_LEDGER_TRY"].flatMap { n in
    !n.isEmpty && n.count < 20 && n.allSatisfy { $0.isASCII && ($0.isLetter || $0.isNumber) } ? n : nil
}
let SUPPORT = FM.homeDirectoryForCurrentUser
    .appendingPathComponent("Library/Application Support/UGC Ledger" + (TRY_AS.map { " (try \($0))" } ?? ""), isDirectory: true)
let DATA_URL = SUPPORT.appendingPathComponent("data.json")
let BACKUPS = SUPPORT.appendingPathComponent("backups", isDirectory: true)
let LIGHT = NSColor(red: 0.965, green: 0.961, blue: 0.953, alpha: 1)   // #F6F5F3
let DARK = NSColor(red: 0.098, green: 0.098, blue: 0.094, alpha: 1)    // #191918

func stamp(_ format: String) -> String {
    let f = DateFormatter(); f.locale = Locale(identifier: "en_US_POSIX"); f.dateFormat = format
    return f.string(from: Date())
}

// A ledger is a JSON object. Nothing else is ever loaded or written.
func ledgerObject(_ data: Data) -> [String: Any]? {
    guard !data.isEmpty else { return nil }
    return (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
}

func prune(prefix: String, keep: Int) {
    guard let files = try? FM.contentsOfDirectory(at: BACKUPS, includingPropertiesForKeys: nil) else { return }
    files.filter { $0.lastPathComponent.hasPrefix(prefix) }
        .sorted { $0.lastPathComponent > $1.lastPathComponent }
        .dropFirst(keep)
        .forEach { try? FM.removeItem(at: $0) }
}

// The page runs up under a transparent title bar, so this strip does the title bar's job.
final class TitlebarDragStrip: NSView {
    override var mouseDownCanMoveWindow: Bool { true }
    override func mouseDown(with e: NSEvent) {
        if e.clickCount == 2 { window?.performZoom(nil) } else { window?.performDrag(with: e) }
    }
}

@main
final class AppDelegate: NSObject, NSApplicationDelegate, WKScriptMessageHandler, WKNavigationDelegate, WKUIDelegate, NSWindowDelegate {
    var window: NSWindow!
    var web: WKWebView!
    var page: URL!
    var social: Social!
    var tools: Tools!
    let notifier = Notifier()
    lazy var bar = MenuBar(run: { [weak self] in self?.bring($0) }, quit: { [weak self] in self?.quit() })   // see MenuBar.swift
    let media = MediaFiles()   // what the editor plays, see Timeline.swift
    var awake: NSObjectProtocol?, beat: Timer?   // see keepGoing
    var readyToClose = false   // set once the page's last edits are on disk

    static func main() {
        if CommandLine.arguments.contains("--mcp") { LedgerMCP.run(); return }   // Claude reading your numbers, see MCP.swift
        let app = NSApplication.shared
        let delegate = AppDelegate()
        app.delegate = delegate
        app.setActivationPolicy(.regular)
        app.run()
    }

    func applicationDidFinishLaunching(_ note: Notification) {
        try? FM.createDirectory(at: BACKUPS, withIntermediateDirectories: true)
        buildMenu()
        notifier.setUp()
        guard let url = Bundle.main.url(forResource: "index", withExtension: "html") else {
            let a = NSAlert(); a.messageText = "UGC Ledger is missing its page. Run install.sh again."; a.runModal()
            NSApp.terminate(nil); return
        }
        page = url

        let config = WKWebViewConfiguration()
        config.userContentController.add(self, name: "ledger")
        config.setURLSchemeHandler(media, forURLScheme: MediaFiles.scheme)
        let dropWeb = DropWeb(frame: .zero, configuration: config)
        dropWeb.onVideos = { [weak self] in self?.tools.offer($0, at: $1) }
        dropWeb.onHover = { [weak self] on, p in self?.web.evaluateJavaScript("window.ledgerHover && ledgerHover(\(on), \(Int(p.x)), \(Int(p.y))); true", completionHandler: nil) }
        web = dropWeb
        web.navigationDelegate = self
        web.uiDelegate = self
        web.setValue(false, forKey: "drawsBackground")
        if #available(macOS 13.3, *) { web.isInspectable = true }
        social = Social(send: { [weak self] js in self?.web.evaluateJavaScript(js, completionHandler: nil) },
                        parent: { [weak self] in self?.window })
        tools = Tools(send: { [weak self] js in self?.web.evaluateJavaScript(js, completionHandler: nil) },
                      host: { [weak self] in self?.web })
        tools.media = media
        tools.useInstagram = { [weak self] t in self?.social.adopt(.instagram, t) }
        tools.instagramToken = { [weak self] id in self?.social.accounts(.instagram).first { Social.accountId($0) == id }?.access }

        let size = NSSize(width: 1320, height: 860)
        window = NSWindow(contentRect: NSRect(origin: .zero, size: size),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView],
                          backing: .buffered, defer: false)
        window.isReleasedWhenClosed = false
        window.title = APP_NAME
        window.titlebarAppearsTransparent = true
        window.titleVisibility = .hidden
        window.minSize = NSSize(width: 980, height: 620)
        window.delegate = self
        _ = window.setFrameAutosaveName("UGCLedgerMain")
        if !window.setFrameUsingName("UGCLedgerMain") { window.center() }

        let container = NSView(frame: NSRect(origin: .zero, size: size))
        web.frame = container.bounds
        web.autoresizingMask = [.width, .height]
        container.addSubview(web)
        let strip = TitlebarDragStrip(frame: NSRect(x: 90, y: size.height - 28, width: size.width - 90, height: 28))
        strip.autoresizingMask = [.width, .minYMargin]
        container.addSubview(strip)
        window.contentView = container

        loadPage()
        keepGoing()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
    }

    // macOS pauses a page's own timers while its window is covered, hidden or on a dark screen, so stats stopped
    // coming in and reminders came late. This one keeps time instead (the Mac can still sleep), and also runs right
    // after the Mac wakes. The page does nothing with it while its own timers are running: see ledgerTick.
    func keepGoing() {
        awake = ProcessInfo.processInfo.beginActivity(options: .userInitiatedAllowingIdleSystemSleep, reason: "Keeping your numbers up to date")
        let tick: @MainActor () -> Void = { [weak self] in self?.web.evaluateJavaScript("window.ledgerTick && window.ledgerTick(); true", completionHandler: nil) }
        let t = Timer(timeInterval: 60, repeats: true) { _ in MainActor.assumeIsolated { tick() } }
        t.tolerance = 15; RunLoop.main.add(t, forMode: .common); beat = t
        NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didWakeNotification, object: nil, queue: .main) { _ in
            DispatchQueue.main.asyncAfter(deadline: .now() + 15) { MainActor.assumeIsolated { tick() } }   // once the network is back
        }
    }

    // (Re)loads the page with the data that's on disk right now. Used at launch, for View > Reload and
    // if the page's process crashes, so the page never starts from an old copy and saves it over newer data.
    func loadPage() {
        let saved = loadSaved()
        tools?.dmView(["show": false])   // the page shows it again once it's on the DMs tab
        applyTheme(dark: saved.dark)   // before the page draws, so dark mode doesn't flash white
        let uc = web.configuration.userContentController
        uc.removeAllUserScripts()
        uc.addUserScript(WKUserScript(source: "window.__LEDGER__ = \(saved.json); window.__NATIVE__ = true;",
                                      injectionTime: .atDocumentStart, forMainFrameOnly: true))
        web.loadFileURL(page, allowingReadAccessTo: page.deletingLastPathComponent())
    }

    // Messages from the page: {save: "<json>"}, {snapshot: "import"|"wipe"}, {theme: "dark"|"light"},
    // {exportFile: {name, text}}, {importFile: true}, {social: {op, …}} (linked accounts, see Social.swift),
    // {tool: {op, …}} (the Editing and DMs tabs, see Tools.swift), {notify: {title, body, id}},
    // {pdf: {name, html}} (a payout statement, see Extras.swift), {bar: {on, info, todo, more}} (the menu bar)
    func userContentController(_ uc: WKUserContentController, didReceive message: WKScriptMessage) {
        guard let body = message.body as? [String: Any] else { return }
        if let json = body["save"] as? String {
            let ok = save(json)
            web.evaluateJavaScript("window.ledgerSaved && window.ledgerSaved(\(ok)); true", completionHandler: nil)
        }
        if let reason = body["snapshot"] as? String { snapshot(reason) }
        if let theme = body["theme"] as? String { applyTheme(dark: theme == "dark") }
        if let file = body["exportFile"] as? [String: Any],
           let name = file["name"] as? String, let text = file["text"] as? String { export(name: name, text: text) }
        if body["importFile"] as? Bool == true { importFile() }
        if let s = body["social"] as? [String: Any] { social.handle(s) }
        if let t = body["tool"] as? [String: Any] { tools.handle(t) }
        if let b = body["bar"] as? [String: Any] { bar.show(b) }
        if let n = body["notify"] as? [String: Any], let title = n["title"] as? String {
            notifier.show(title: title, body: n["body"] as? String ?? "", id: n["id"] as? String ?? UUID().uuidString)
        }
        if let p = body["pdf"] as? [String: Any], let name = p["name"] as? String, let html = p["html"] as? String { savePDF(name: name, html: html) }
    }

    // The saved data as JSON text, and whether it's in dark mode. If data.json is damaged it's moved aside
    // (data.damaged-….json) and the newest good daily backup is used, so a bad file can never make the app
    // start empty and save over your data.
    func loadSaved() -> (json: String, dark: Bool) {
        var candidates = [DATA_URL]
        if let files = try? FM.contentsOfDirectory(at: BACKUPS, includingPropertiesForKeys: nil) {
            candidates += files.filter { $0.lastPathComponent.hasPrefix("data-") && $0.pathExtension == "json" }
                .sorted { $0.lastPathComponent > $1.lastPathComponent }
        }
        for url in candidates {
            guard let data = try? Data(contentsOf: url) else { continue }
            guard let obj = ledgerObject(data), let text = String(data: data, encoding: .utf8) else {
                if url == DATA_URL {
                    let aside = SUPPORT.appendingPathComponent("data.damaged-\(stamp("yyyy-MM-dd-HHmmss")).json")
                    try? FM.moveItem(at: DATA_URL, to: aside)
                    NSLog("UGC Ledger: data.json was damaged, moved it to \(aside.lastPathComponent)")
                }
                continue
            }
            if url != DATA_URL { NSLog("UGC Ledger: loaded \(url.lastPathComponent) instead of data.json") }
            let dark = (obj["settings"] as? [String: Any])?["theme"] as? String == "dark"
            return (text, dark)
        }
        return ("null", false)
    }

    @discardableResult
    func save(_ json: String) -> Bool {
        // Never write something that isn't a valid ledger.
        guard let data = json.data(using: .utf8), ledgerObject(data) != nil else { return false }
        // The first change of each day backs up the data as it was before that change.
        let daily = BACKUPS.appendingPathComponent("data-\(stamp("yyyy-MM-dd")).json")
        if !FM.fileExists(atPath: daily.path), let old = try? Data(contentsOf: DATA_URL), ledgerObject(old) != nil {
            try? old.write(to: daily, options: .atomic)
            prune(prefix: "data-", keep: 30)
        }
        do { try data.write(to: DATA_URL, options: .atomic); return true }
        catch { NSLog("UGC Ledger: couldn't save: \(error)"); return false }
    }

    // A copy of the data as it is right now, taken just before an import or "Delete everything".
    func snapshot(_ reason: String) {
        let name = String(reason.filter { $0.isLetter || $0 == "-" }.prefix(20))
        guard !name.isEmpty, let old = try? Data(contentsOf: DATA_URL), ledgerObject(old) != nil else { return }
        try? old.write(to: BACKUPS.appendingPathComponent("before-\(name)-\(stamp("yyyy-MM-dd-HHmmss")).json"), options: .atomic)
        prune(prefix: "before-", keep: 20)
    }

    // Asks the page for edits it hasn't handed over yet (including a field you're still typing in) and
    // writes them now. Calls done exactly once, even if the page doesn't answer.
    func flush(_ done: @escaping () -> Void) {
        var called = false
        let finish = { if !called { called = true; done() } }
        web.evaluateJavaScript("window.ledgerFlush ? window.ledgerFlush() : null") { [weak self] result, _ in
            if let json = result as? String { self?.save(json) }
            finish()
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.5, execute: finish)
    }

    @objc func quit() {
        flush { self.readyToClose = true; NSApp.terminate(nil) }
    }
    func windowShouldClose(_ w: NSWindow) -> Bool {
        if readyToClose { return true }
        flush { self.readyToClose = true; self.window.close() }
        return false
    }
    // Quitting from the Dock or when logging out doesn't go through the menu, so flush here too.
    func applicationShouldTerminate(_ s: NSApplication) -> NSApplication.TerminateReply {
        if readyToClose || web == nil { return .terminateNow }
        flush { self.readyToClose = true; NSApp.reply(toApplicationShouldTerminate: true) }
        return .terminateLater
    }
    func applicationShouldTerminateAfterLastWindowClosed(_ s: NSApplication) -> Bool { true }
    func applicationWillTerminate(_ n: Notification) { tools?.stopAll() }

    func export(name: String, text: String) {
        let panel = NSSavePanel()
        panel.nameFieldStringValue = name
        panel.canCreateDirectories = true
        panel.beginSheetModal(for: window) { [weak self] r in
            guard r == .OK, let url = panel.url else { return }
            do { try Data(text.utf8).write(to: url, options: .atomic) }
            catch { self?.alert("Couldn't save \(url.lastPathComponent)", error.localizedDescription) }
        }
    }

    // Makes the statement, asks where to save it, then opens it. The page only counts it as sent once it's saved.
    func savePDF(name: String, html: String) {
        let answer: (Bool, String?) -> Void = { [weak self] ok, err in
            let lit = (try? JSONSerialization.data(withJSONObject: [err ?? ""])).flatMap { String(data: $0, encoding: .utf8) } ?? "[\"\"]"
            self?.web.evaluateJavaScript("window.ledgerPdf && window.ledgerPdf(\(ok), \(lit)[0]); true", completionHandler: nil)
        }
        StatementPDF.make(html: html) { [weak self] data, err in
            guard let self, let data else { answer(false, err ?? "unknown problem"); return }
            let panel = NSSavePanel()
            panel.nameFieldStringValue = name
            panel.allowedContentTypes = [.pdf]
            panel.canCreateDirectories = true
            panel.beginSheetModal(for: self.window) { r in
                guard r == .OK, let url = panel.url else { answer(false, nil); return }
                do { try data.write(to: url, options: .atomic); answer(true, nil); NSWorkspace.shared.open(url) }
                catch { answer(false, error.localizedDescription) }
            }
        }
    }

    func importFile() {
        let panel = NSOpenPanel()
        panel.allowedContentTypes = [.json]
        panel.allowsMultipleSelection = false
        panel.prompt = "Import"
        panel.beginSheetModal(for: window) { [weak self] r in
            guard r == .OK, let url = panel.url else { return }
            guard let text = try? String(contentsOf: url, encoding: .utf8),
                  let lit = try? String(data: JSONSerialization.data(withJSONObject: [text]), encoding: .utf8) else {
                self?.alert("Couldn't read \(url.lastPathComponent)", "It needs to be a UGC Ledger backup (.json).")
                return
            }
            // lit is ["..."], a safe JS string literal wrapped in an array.
            self?.web.evaluateJavaScript("window.ledgerImport && window.ledgerImport(\(lit)[0]); true", completionHandler: nil)
        }
    }

    func alert(_ title: String, _ info: String) {
        let a = NSAlert(); a.messageText = title; a.informativeText = info
        a.beginSheetModal(for: window, completionHandler: nil)
    }

    func applyTheme(dark: Bool) {
        let c = dark ? DARK : LIGHT
        window.appearance = NSAppearance(named: dark ? .darkAqua : .aqua)
        window.backgroundColor = c
        web.underPageBackgroundColor = c
    }

    // The app only ever shows its own page. Web links (brief and post URLs) open in the default browser;
    // anything else is ignored.
    func webView(_ w: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url else { decisionHandler(.cancel); return }
        if url.isFileURL && url.standardizedFileURL.path == page.standardizedFileURL.path { decisionHandler(.allow); return }
        if url.scheme == "http" || url.scheme == "https" { NSWorkspace.shared.open(url) }
        decisionHandler(.cancel)
    }
    func webView(_ w: WKWebView, createWebViewWith c: WKWebViewConfiguration, for action: WKNavigationAction, windowFeatures f: WKWindowFeatures) -> WKWebView? {
        if let url = action.request.url, url.scheme == "http" || url.scheme == "https" { NSWorkspace.shared.open(url) }
        return nil
    }
    func webViewWebContentProcessDidTerminate(_ w: WKWebView) { loadPage() }
    // File pickers in the page (the bonus sheet in a campaign's setup).
    func webView(_ w: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.canChooseDirectories = false
        panel.allowedContentTypes = [.commaSeparatedText, .tabSeparatedText, .plainText, .json]
        panel.beginSheetModal(for: window) { r in completionHandler(r == .OK ? panel.urls : nil) }
    }
    func webView(_ w: WKWebView, runJavaScriptConfirmPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        let a = NSAlert(); a.messageText = message; a.addButton(withTitle: "OK"); a.addButton(withTitle: "Cancel")
        a.beginSheetModal(for: window) { completionHandler($0 == .alertFirstButtonReturn) }
    }
    func webView(_ w: WKWebView, runJavaScriptAlertPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
        let a = NSAlert(); a.messageText = message
        a.beginSheetModal(for: window) { _ in completionHandler() }
    }

    @objc func reloadPage() { flush { self.loadPage() } }
    // From the menu bar: the window comes forward, then the page does it.
    func bring(_ cmd: String) {
        if window.isMiniaturized { window.deminiaturize(nil) }
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        if !cmd.isEmpty { command(cmd) }
    }
    func command(_ cmd: String) { web.evaluateJavaScript("window.ledgerCommand && window.ledgerCommand('\(cmd)'); true", completionHandler: nil) }
    @objc func send(_ sender: NSMenuItem) {
        if let cmd = sender.representedObject as? String { command(cmd) }
    }

    func buildMenu() {
        let main = NSMenu()
        func item(_ title: String, _ key: String, _ action: Selector, _ mods: NSEvent.ModifierFlags = [.command], target: AnyObject? = nil) -> NSMenuItem {
            let i = NSMenuItem(title: title, action: action, keyEquivalent: key)
            i.keyEquivalentModifierMask = mods; i.target = target; return i
        }
        func command(_ title: String, _ key: String, _ cmd: String, _ mods: NSEvent.ModifierFlags = [.command]) -> NSMenuItem {
            let i = item(title, key, #selector(send(_:)), mods, target: self); i.representedObject = cmd; return i
        }
        func menu(_ title: String, _ items: [NSMenuItem]) -> NSMenu {
            let m = NSMenu(title: title); items.forEach { m.addItem($0) }
            let top = NSMenuItem(); top.submenu = m; main.addItem(top); return m
        }

        _ = menu(APP_NAME, [
            item("About \(APP_NAME)", "", #selector(NSApplication.orderFrontStandardAboutPanel(_:))),
            .separator(),
            command("Settings…", ",", "settings"),
            .separator(),
            item("Hide \(APP_NAME)", "h", #selector(NSApplication.hide(_:))),
            item("Hide Others", "h", #selector(NSApplication.hideOtherApplications(_:)), [.command, .option]),
            item("Show All", "", #selector(NSApplication.unhideAllApplications(_:))),
            .separator(),
            item("Quit \(APP_NAME)", "q", #selector(quit), target: self),
        ])
        _ = menu("File", [
            command("New Campaign", "n", "newCampaign"),
            command("Log Post", "p", "newPost", [.command, .shift]),
            command("Log Payment", "y", "newPayment", [.command, .shift]),
            .separator(),
            command("Export Backup…", "e", "exportJSON", [.command, .shift]),
            command("Import Backup…", "i", "importJSON", [.command, .shift]),
        ])
        _ = menu("Edit", [
            item("Undo", "z", Selector(("undo:"))),
            item("Redo", "Z", Selector(("redo:"))),
            .separator(),
            item("Cut", "x", #selector(NSText.cut(_:))),
            item("Copy", "c", #selector(NSText.copy(_:))),
            item("Paste", "v", #selector(NSText.paste(_:))),
            item("Select All", "a", #selector(NSText.selectAll(_:))),
        ])
        _ = menu("View", [item("Reload", "r", #selector(reloadPage), target: self)])
        let pages = [("Home", "overview"), ("Studio", "studio"), ("Videos", "analytics"), ("Campaigns", "campaigns"), ("Calendar", "plan"), ("Earnings", "earnings"), ("Auto-DMs", "dms")]
        _ = menu("Go", [command("Search…", "k", "find"), command("Back", "[", "back"), .separator()]
            + pages.enumerated().map { n, p in command(p.0, "\(n + 1)", "go:\(p.1)") })
        let win = menu("Window", [
            item("Close", "w", #selector(NSWindow.performClose(_:))),
            item("Minimize", "m", #selector(NSWindow.performMiniaturize(_:))),
            item("Zoom", "", #selector(NSWindow.performZoom(_:))),
        ])
        NSApp.mainMenu = main
        NSApp.windowsMenu = win
    }
}
