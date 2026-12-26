// The Editing and DMs tabs.
//
// Editing: runs the Claude Code CLI (`claude -p`) in your campaign folders' root, one thread per campaign,
// so a campaign's chat keeps its context (`--resume <session>`). Its output streams back to the page as it
// comes. The prompt is passed as an argument, never through a shell.
//
// DMs panel (only for a new server's setup; the DMs page itself is in DMs.swift): its pages in their own web view, filling the whole window, with a "Back" item
//   added at the top of its sidebar (and a Back button on its login page). Its own web view, so the
//   dashboard's login cookie works and stays for its 30 days; links to other sites open in the browser.
// DMs: starts and stops your auto-DM server (`node server.js` in its folder) and tells the page whether
// it's answering on its port. Anything these start is stopped when the app quits.
import Cocoa
import CryptoKit
import ImageIO
import PDFKit
import UniformTypeIdentifiers
import UserNotifications
import WebKit

// Where command-line tools usually live; a Mac app doesn't get your shell's PATH.
let TOOL_PATH = ["\(NSHomeDirectory())/.local/bin", "/opt/homebrew/bin", "/usr/local/bin", "/usr/bin", "/bin", "/usr/sbin", "/sbin"]

func expand(_ path: String) -> String { (path as NSString).expandingTildeInPath }

func findTool(_ name: String) -> String? {
    for dir in TOOL_PATH { let p = "\(dir)/\(name)"; if FM.isExecutableFile(atPath: p) { return p } }
    // Last try: ask a login shell (picks up nvm, asdf and the like).
    let p = Process(), out = Pipe()
    p.executableURL = URL(fileURLWithPath: "/bin/zsh")
    p.arguments = ["-lc", "command -v \(name)"]
    p.standardOutput = out; p.standardError = Pipe()
    do { try p.run(); p.waitUntilExit() } catch { return nil }
    let s = String(data: out.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8)?.trimmingCharacters(in: .whitespacesAndNewlines) ?? ""
    return s.hasPrefix("/") && FM.isExecutableFile(atPath: s) ? s : nil
}

func toolEnv() -> [String: String] {
    var env = ProcessInfo.processInfo.environment
    // Opened from a Claude Code session, the app inherits that session's own settings, which stop the editor's
    // Claude from using your sign-in.
    if env["CLAUDECODE"] != nil { for k in env.keys where k.hasPrefix("CLAUDE") || k.hasPrefix("ANTHROPIC_") { env[k] = nil } }
    env["PATH"] = (TOOL_PATH + (env["PATH"]?.split(separator: ":").map(String.init) ?? [])).joined(separator: ":")
    return env
}

// Reads a pipe line by line on a background queue and hands each line over on the main thread.
final class LineReader: @unchecked Sendable {
    private var buffer = Data()
    init(_ pipe: Pipe, _ onLine: @escaping @MainActor (String) -> Void) {
        pipe.fileHandleForReading.readabilityHandler = { [weak self] h in
            let chunk = h.availableData
            guard let self else { return }
            if chunk.isEmpty { h.readabilityHandler = nil; return }
            self.buffer.append(chunk)
            while let nl = self.buffer.firstIndex(of: 10) {
                let line = String(data: self.buffer[self.buffer.startIndex..<nl], encoding: .utf8) ?? ""
                self.buffer.removeSubrange(self.buffer.startIndex...nl)
                DispatchQueue.main.async { MainActor.assumeIsolated { onLine(line) } }
            }
        }
    }
}

@MainActor
final class Tools {
    let send: (String) -> Void
    var asks: [String: Process] = [:]      // question id -> running claude (no tools)
    private var stopped = Set<ObjectIdentifier>()   // edits you pressed Stop on
    var media = MediaFiles()
    private var edits: [String: Process] = [:]     // campaign id -> running claude
    private var readers: [ObjectIdentifier: [LineReader]] = [:]
    private var dm: Process?
    private var dmLog: [String] = []

    private let host: () -> WKWebView?
    var instagramToken: (String) -> String? = { _ in nil }   // a connected account's sign-in, from Social (App.swift sets it)
    var useInstagram: (Tokens) -> Void = { _ in }            // the other way round: an account your server shares with this app
    private var panel: WKWebView?
    private var panelURL: URL?
    private let panelDelegate = DMPanelDelegate()

    init(send: @escaping (String) -> Void, host: @escaping () -> WKWebView?) { self.send = send; self.host = host }

    let studio = StudioFiles()
    func window() -> NSWindow? { host()?.window }
    func event(_ payload: [String: Any]) {
        guard let data = try? JSONSerialization.data(withJSONObject: payload), let json = String(data: data, encoding: .utf8) else { return }
        send("window.ledgerTool && window.ledgerTool(\(json)); true")
    }

    // {op: "editorCheck"|"folders"|"edit"|"stopEdit"|"dmStatus"|"dmStart"|"dmStop"|"open", …}
    func handle(_ m: [String: Any]) {
        switch m["op"] as? String {
        case "editorCheck": editorCheck(m)
        case "claudeLogin": claudeLogin()
        case "health": health(m)
        case "notesOpen": if let u = URL(string: "x-apple.systempreferences:com.apple.Notifications-Settings.extension") { NSWorkspace.shared.open(u) }
        case "folders": folders(m)
        case "chats": chats(m)
        case "edit": edit(m)
        case "stopEdit": if let id = m["cid"] as? String, let p = edits[id] { stopped.insert(ObjectIdentifier(p)); p.terminate() }
        case "dmStatus": dmStatus(m)
        case "dmStart": dmStart(m)
        case "dmStop": dmStop()
        case "dmView": dmView(m)
        case "dmLedger": dmCall(m, method: "GET", path: "/api/ledger", body: nil) { [weak self] obj, err in
            var e = obj ?? [:]; e["kind"] = "dmLedger"; e["error"] = err; self?.event(e)
        }
        case "dmRead": dmRead(m)     // the DMs page (DMs.swift)
        case "dmSave": dmSave(m)
        case "dmToken": dmToken(m)
        case "dmPair": dmPair(m)
        case "dmUnpair": Keychain.write(Optional<DMServer>.none, DMServer.key); event(["kind": "dmUnpaired"])
        case "dmShare":
            // Reads an account's views with the sign-in your server already has, so it's only pasted once.
            guard let id = m["account"] as? String, !id.isEmpty, id.allSatisfy({ $0.isASCII && $0.isNumber }), let via = m["url"] as? String else { return }
            dmCall(m, method: "GET", path: "/api/ledger/share/\(id)", body: nil) { [weak self] obj, err in
                guard let self else { return }
                guard let access = obj?["access"] as? String, !access.isEmpty else {
                    self.event(["kind": "dmShared", "account": id, "error": err.map { $0.contains("needs its update") ? "That account isn't on your server any more. Add it again there." : $0 } ?? "Your server didn't share that account."]); return
                }
                self.useInstagram(Tokens(access: access, refresh: nil, expires: Date().addingTimeInterval(Double(int(obj?["expires_in"]) ?? 5_184_000)),
                                         issued: Date(), userId: id, name: obj?["name"] as? String, via: via))
            }
        case "dmAdd":
            // Puts a connected Instagram account on your DM server (or renews its sign-in there). The token goes
            // from the Keychain straight to the server in Settings; the page never sees it.
            guard let id = m["account"] as? String, !id.isEmpty, id.allSatisfy({ $0.isASCII && $0.isNumber }) else { return }
            guard let token = instagramToken(id), let body = try? JSONSerialization.data(withJSONObject: ["token": token, "igId": id]) else {
                event(["kind": "dmAdded", "account": id, "error": "Connect this Instagram account again first."]); return
            }
            dmCall(m, method: "POST", path: "/api/accounts", body: body) { [weak self] obj, err in
                var e: [String: Any] = ["kind": "dmAdded", "account": id, "name": obj?["username"] as? String ?? ""]; e["error"] = err; self?.event(e)
            }
        case "phonePush":
            let body = Data("{\"summary\":\(m["json"] as? String ?? "null")}".utf8)
            guard (try? JSONSerialization.jsonObject(with: body)) != nil else { return }
            dmCall(m, method: "PUT", path: "/api/ledger/phone", body: body) { [weak self] _, err in
                var e: [String: Any] = ["kind": "phone"]; e["error"] = err; self?.event(e)
            }
        case "kitPush":
            let body = Data("{\"kit\":\(m["json"] as? String ?? "null")}".utf8)
            guard (try? JSONSerialization.jsonObject(with: body)) != nil else { return }
            dmCall(m, method: "PUT", path: "/api/ledger/kit", body: body) { [weak self] _, err in
                var e: [String: Any] = ["kind": "kit"]; e["error"] = err; self?.event(e)
            }
        case "ask": ask(m)
        case "finds": finds(m)
        case "findsStop": findsStop()
        case "stopAsk": if let id = m["id"] as? String { asks[id]?.terminate() }
        case "readDoc": readDoc()
        case "thumbs": thumbs(m)
        case "qr": if let t = m["text"] as? String, let png = qrPNG(String(t.prefix(300))) { event(["kind": "qr", "png": "data:image/png;base64," + png]) }
        case "openFolder":
            if let p = m["path"] as? String { let u = URL(fileURLWithPath: expand(p)); if FM.fileExists(atPath: u.path) { NSWorkspace.shared.open(u) } }
        case let op?: studioOp(op, m)   // the Studio page, comments, posting (Studio.swift)
        default: break
        }
    }

    func stopAll() {
        edits.values.forEach { $0.terminate() }
        asks.values.forEach { $0.terminate() }
        studio.exports.values.forEach { $0.terminate() }
        dm?.terminate()
    }

    // MARK: editing

    private func editorCheck(_ m: [String: Any]) {
        let root = expand(m["root"] as? String ?? "")
        var isDir: ObjCBool = false
        let skill = FM.fileExists(atPath: expand("~/.claude/skills/ugc-editor/SKILL.md"))
        event(["kind": "editorCheck", "claude": findTool("claude") ?? "", "skill": skill,
               "root": FM.fileExists(atPath: root, isDirectory: &isDir) && isDir.boolValue,
               "running": Array(edits.keys)])
    }

    // "Is everything working?": what only the Mac side can see. The page knows the rest.
    private func health(_ m: [String: Any]) {
        let root = expand(m["root"] as? String ?? ""), claude = findTool("claude"), keychain = Keychain.locked.isEmpty
        DispatchQueue.global().async {
            var isDir: ObjCBool = false, signedIn = false
            let rootOK = m["root"] as? String != "" && FM.fileExists(atPath: root, isDirectory: &isDir) && isDir.boolValue
            let skill = FM.isExecutableFile(atPath: expand("~/.claude/skills/ugc-editor/bin/ugc"))
            if let claude {
                let p = Process(), out = Pipe(); p.executableURL = URL(fileURLWithPath: claude); p.arguments = ["auth", "status"]; p.environment = toolEnv()
                p.standardInput = FileHandle.nullDevice; p.standardOutput = out; p.standardError = FileHandle.nullDevice
                if (try? p.run()) != nil {
                    DispatchQueue.global().asyncAfter(deadline: .now() + 20) { if p.isRunning { p.terminate() } }
                    let d = out.fileHandleForReading.readDataToEndOfFile(); p.waitUntilExit()
                    signedIn = ((try? JSONSerialization.jsonObject(with: d)) as? [String: Any])?["loggedIn"] as? Bool == true   // only yes or no goes to the page
                }
            }
            let (ok, dirOK) = (signedIn, rootOK)
            let send: @Sendable (Bool) -> Void = { notes in DispatchQueue.main.async { MainActor.assumeIsolated { [weak self] in
                self?.event(["kind": "health", "claude": claude != nil, "signedIn": ok, "skill": skill, "root": dirOK, "keychain": keychain, "notes": notes])
            } } }
            guard Bundle.main.bundleIdentifier != nil else { send(true); return }   // run outside the app, in tests
            UNUserNotificationCenter.current().getNotificationSettings { s in send(s.authorizationStatus == .authorized || s.authorizationStatus == .provisional) }
        }
    }

    // Opens Terminal on Claude Code's own sign-in. It's between you and Claude: nothing comes back here.
    private func claudeLogin() {
        guard let claude = findTool("claude") else { event(["kind": "mcp", "error": "Couldn't find the claude command. Install Claude Code, then try again."]); return }
        let f = FM.temporaryDirectory.appendingPathComponent("Sign in to Claude.command")
        let quoted = "'" + claude.replacingOccurrences(of: "'", with: "'\\''") + "'"
        guard (try? "#!/bin/zsh\nclear\n\(quoted) auth login\n".write(to: f, atomically: true, encoding: .utf8)) != nil,
              (try? FM.setAttributes([.posixPermissions: 0o700], ofItemAtPath: f.path)) != nil else { return }
        NSWorkspace.shared.open(f)
    }

    // The folders in the campaign root (each client's folder), so a campaign can be matched to one.
    private func folders(_ m: [String: Any]) {
        let root = expand(m["root"] as? String ?? "")
        let skip: Set<String> = ["editor", "fonts", "guides", "node_modules", "instagram-auto-dm", "seo-audits"]
        let names = ((try? FM.contentsOfDirectory(atPath: root)) ?? []).filter { n in
            var d: ObjCBool = false
            return !n.hasPrefix(".") && !skip.contains(n) && FM.fileExists(atPath: "\(root)/\(n)", isDirectory: &d) && d.boolValue
        }.sorted { $0.localizedCaseInsensitiveCompare($1) == .orderedAscending }
        event(["kind": "folders", "root": root, "folders": names])
    }

    private func edit(_ m: [String: Any]) {
        guard let cid = m["cid"] as? String, let prompt = m["prompt"] as? String, !prompt.isEmpty else { return }
        guard edits[cid] == nil else { event(["kind": "edit", "cid": cid, "type": "error", "text": "This campaign's editor is still working. Wait for it or press Stop."]); return }
        guard let claude = findTool("claude") else {
            event(["kind": "edit", "cid": cid, "type": "error", "text": "Couldn't find the claude command. Install Claude Code, then try again."]); return
        }
        let rootDir = (expand(m["root"] as? String ?? "~") as NSString).standardizingPath
        var root = rootDir
        if let c = m["cwd"] as? String, !c.isEmpty {
            let cwd = (expand(c) as NSString).standardizingPath
            guard cwd == rootDir || cwd.hasPrefix(rootDir + "/") else {
                event(["kind": "edit", "cid": cid, "type": "error", "text": "That chat's folder isn't inside your editing folder."]); return
            }
            root = cwd
        }
        var isDir: ObjCBool = false
        guard FM.fileExists(atPath: root, isDirectory: &isDir), isDir.boolValue else {
            event(["kind": "edit", "cid": cid, "type": "error", "text": "The folder \(root) doesn't exist. Change it in Settings."]); return
        }
        var args = ["-p", prompt, "--output-format", "stream-json", "--verbose"]
        let tools = (m["allowedTools"] as? String ?? "").trimmingCharacters(in: .whitespaces)
        if !tools.isEmpty { args += ["--allowedTools", tools] }
        if let mode = m["permissionMode"] as? String, ["default", "acceptEdits", "plan"].contains(mode) { args += ["--permission-mode", mode] }
        if let model = m["model"] as? String, model.range(of: "^[A-Za-z0-9._-]{1,40}$", options: .regularExpression) != nil { args += ["--model", model] }
        if let session = m["session"] as? String, session.range(of: "^[A-Za-z0-9-]{8,64}$", options: .regularExpression) != nil { args += ["--resume", session] }
        else if let from = m["forkFrom"] as? String, from.range(of: "^[A-Za-z0-9-]{8,64}$", options: .regularExpression) != nil {
            args += ["--resume", from, "--fork-session"]   // a copy of your chat, so the chat itself is never written to
        }

        let p = Process(), out = Pipe(), err = Pipe()
        p.executableURL = URL(fileURLWithPath: claude)
        p.arguments = args
        p.currentDirectoryURL = URL(fileURLWithPath: root)
        p.environment = toolEnv()
        p.standardInput = FileHandle.nullDevice
        p.standardOutput = out; p.standardError = err
        var errText = ""
        let r1 = LineReader(out) { [weak self] line in self?.editLine(cid, line) }
        let r2 = LineReader(err) { line in if errText.count < 4000 { errText += line + "\n" } }
        p.terminationHandler = { [weak self] proc in
            let status = proc.terminationStatus, reason = proc.terminationReason
            DispatchQueue.main.async {
                MainActor.assumeIsolated {
                    guard let self else { return }
                    self.edits[cid] = nil
                    self.readers[ObjectIdentifier(proc)] = nil
                    var e: [String: Any] = ["kind": "edit", "cid": cid, "type": "exit", "code": Int(status)]
                    // Told to stop, Claude Code tidies up and leaves with a code of its own (143), which isn't a failure.
                    if self.stopped.remove(ObjectIdentifier(proc)) != nil || reason == .uncaughtSignal || status == 143 { e["stopped"] = true }
                    if status != 0, !errText.isEmpty { e["text"] = String(errText.suffix(1500)) }
                    self.event(e)
                }
            }
        }
        do { try p.run() } catch {
            event(["kind": "edit", "cid": cid, "type": "error", "text": "Couldn't start claude: \(error.localizedDescription)"]); return
        }
        edits[cid] = p
        readers[ObjectIdentifier(p)] = [r1, r2]
        event(["kind": "edit", "cid": cid, "type": "start"])
    }

    // Your client chats from the Claude app's Code sidebar (one per client): each one already has that
    // client's rules and history. Read-only: the app's own session records, newest chat per title, only chats
    // in the editing root that were started for a client (spawned from another chat, or named after a client
    // folder), and only when Claude Code's transcript for it exists so it can be resumed.
    private func chats(_ m: [String: Any]) {
        let root = (expand(m["root"] as? String ?? "") as NSString).standardizingPath
        let base = expand("~/Library/Application Support/Claude/claude-code-sessions")
        let folderNames = Set(((try? FM.contentsOfDirectory(atPath: root)) ?? []).map { $0.lowercased() })
        var best: [String: [String: Any]] = [:]
        let files = (FM.enumerator(atPath: base)?.allObjects as? [String] ?? []).filter { ($0 as NSString).lastPathComponent.hasPrefix("local_") && $0.hasSuffix(".json") }
        for rel in files.prefix(2000) {
            guard let data = FM.contents(atPath: "\(base)/\(rel)"), data.count < 4_000_000,
                  let d = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] else { continue }
            if d["isArchived"] as? Bool == true { continue }
            let cwd = ((d["cwd"] as? String ?? "") as NSString).standardizingPath
            let title = (d["title"] as? String ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
            guard !root.isEmpty, !title.isEmpty, cwd == root || cwd.hasPrefix(root + "/") else { continue }
            guard d["spawnedFrom"] is [String: Any] || folderNames.contains(title.lowercased()) else { continue }
            let cli = (d["lastAssistantCliSessionId"] as? String) ?? (d["cliSessionId"] as? String) ?? ""
            guard cli.range(of: "^[A-Za-z0-9-]{8,64}$", options: .regularExpression) != nil else { continue }
            let proj = cwd.replacingOccurrences(of: "[/.]", with: "-", options: .regularExpression)
            guard FM.fileExists(atPath: expand("~/.claude/projects/\(proj)/\(cli).jsonl")) else { continue }
            let last = (d["lastActivityAt"] as? Double) ?? 0
            let key = title.lowercased()
            if let b = best[key], (b["last"] as? Double ?? 0) >= last { continue }
            var folder = ""
            if cwd != root { folder = (cwd as NSString).lastPathComponent }
            else if let f = ((try? FM.contentsOfDirectory(atPath: root)) ?? []).first(where: { $0.lowercased() == key }) { folder = f }
            best[key] = ["title": String(title.prefix(80)), "cwd": cwd, "cli": cli, "last": last, "folder": folder,
                         "report": String((d["lastTurnReport"] as? String ?? "").prefix(400))]
        }
        let list = best.values.sorted { ($0["title"] as? String ?? "").localizedCaseInsensitiveCompare($1["title"] as? String ?? "") == .orderedAscending }
        event(["kind": "chats", "chats": list])
    }

    // One line of claude's stream-json output, boiled down to what the chat shows.
    private func editLine(_ cid: String, _ line: String) {
        guard let o = (try? JSONSerialization.jsonObject(with: Data(line.utf8))) as? [String: Any] else { return }
        let session = o["session_id"] as? String
        switch o["type"] as? String {
        case "system":
            if o["subtype"] as? String == "init", let session { event(["kind": "edit", "cid": cid, "type": "session", "session": session]) }
        case "assistant":
            let content = ((o["message"] as? [String: Any])?["content"] as? [[String: Any]]) ?? []
            for c in content {
                if c["type"] as? String == "text", let t = c["text"] as? String, !t.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                    event(["kind": "edit", "cid": cid, "type": "text", "text": String(t.prefix(6000))])
                } else if c["type"] as? String == "tool_use" {
                    let name = c["name"] as? String ?? "tool"
                    let input = c["input"] as? [String: Any] ?? [:]
                    let detail = (input["description"] as? String) ?? (input["command"] as? String) ?? (input["file_path"] as? String) ?? (input["skill"] as? String) ?? (input["pattern"] as? String) ?? ""
                    event(["kind": "edit", "cid": cid, "type": "tool", "name": name, "text": String(detail.prefix(300))])
                }
            }
        case "result":
            var e: [String: Any] = ["kind": "edit", "cid": cid, "type": "result", "error": o["is_error"] as? Bool ?? false]
            if let session { e["session"] = session }
            if let cost = o["total_cost_usd"] as? Double { e["cost"] = cost }
            if let ms = o["duration_ms"] as? Double { e["seconds"] = Int(ms / 1000) }
            if o["is_error"] as? Bool == true, let r = o["result"] as? String { e["text"] = String(r.prefix(2000)) }
            event(e)
        default: break
        }
    }

    // MARK: video covers

    private static let coverHosts = [".cdninstagram.com", ".fbcdn.net", ".tiktokcdn.com", ".tiktokcdn-us.com", ".ytimg.com"]

    // {items: [{k: "instagram:abc", url?}]}: each cover as a small JPEG. Platforms' picture addresses stop working
    // after a few days, so a copy is kept in the caches folder. Only the platforms' own picture servers are asked.
    private func thumbs(_ m: [String: Any]) {
        let dir = FM.urls(for: .cachesDirectory, in: .userDomainMask)[0].appendingPathComponent("com.jynn.ugcledger/covers", isDirectory: true)
        try? FM.createDirectory(at: dir, withIntermediateDirectories: true)
        for it in ((m["items"] as? [[String: Any]]) ?? []).prefix(40) {
            guard let k = it["k"] as? String, k.range(of: "^[a-z]{3,12}:[A-Za-z0-9_-]{3,60}$", options: .regularExpression) != nil else { continue }
            let file = dir.appendingPathComponent(k.replacingOccurrences(of: ":", with: "_") + ".jpg")
            if let d = try? Data(contentsOf: file), !d.isEmpty { sendThumb(k, d); continue }
            guard let s = it["url"] as? String, let u = URL(string: s), u.scheme == "https", let h = u.host?.lowercased(),
                  Tools.coverHosts.contains(where: { h.hasSuffix($0) }) else { continue }
            var req = URLRequest(url: u, timeoutInterval: 20); req.httpShouldHandleCookies = false
            dmSession.dataTask(with: req) { data, resp, _ in
                guard (resp as? HTTPURLResponse)?.statusCode == 200, let data, data.count < 12_000_000, let small = Tools.shrink(data) else { return }
                try? small.write(to: file, options: .atomic)
                DispatchQueue.main.async { MainActor.assumeIsolated { [weak self] in self?.sendThumb(k, small) } }
            }.resume()
        }
    }
    private func sendThumb(_ k: String, _ d: Data) { event(["kind": "thumb", "k": k, "data": "data:image/jpeg;base64," + d.base64EncodedString()]) }
    nonisolated static func shrink(_ data: Data) -> Data? {
        guard let src = CGImageSourceCreateWithData(data as CFData, nil),
              let img = CGImageSourceCreateThumbnailAtIndex(src, 0, [kCGImageSourceCreateThumbnailFromImageAlways: true, kCGImageSourceCreateThumbnailWithTransform: true, kCGImageSourceThumbnailMaxPixelSize: 240] as CFDictionary) else { return nil }
        let out = NSMutableData()
        guard let dst = CGImageDestinationCreateWithData(out, "public.jpeg" as CFString, 1, nil) else { return nil }
        CGImageDestinationAddImage(dst, img, [kCGImageDestinationLossyCompressionQuality: 0.8] as CFDictionary)
        return CGImageDestinationFinalize(dst) ? out as Data : nil
    }

    // MARK: one-off questions

    // Asks Claude one thing and gets fields back (a brief's pay rules).
    // It has no tools, no settings, no MCP servers and an empty folder, so text inside a brief or a comment
    // can't make it do anything. {id, system, prompt, schema}
    private func ask(_ m: [String: Any]) {
        guard let id = m["id"] as? String, let prompt = m["prompt"] as? String, let system = m["system"] as? String,
              let schema = m["schema"] as? String, asks[id] == nil else { return }
        func fail(_ t: String) { event(["kind": "ask", "id": id, "error": t]) }
        guard let claude = findTool("claude") else { fail("Couldn't find the claude command. Install Claude Code, then try again."); return }
        let dir = FM.temporaryDirectory.appendingPathComponent("ugc-ledger-ask", isDirectory: true)
        try? FM.createDirectory(at: dir, withIntermediateDirectories: true)
        let p = Process(), input = Pipe(), out = Pipe()
        p.executableURL = URL(fileURLWithPath: claude)
        p.arguments = ["-p", "--output-format", "json", "--tools", "", "--strict-mcp-config", "--setting-sources", "",
                       "--no-session-persistence", "--system-prompt", system, "--json-schema", schema]
        p.currentDirectoryURL = dir
        p.environment = toolEnv()
        p.standardInput = input; p.standardOutput = out; p.standardError = FileHandle.nullDevice
        do { try p.run() } catch { fail("Couldn't start claude: \(error.localizedDescription)"); return }
        asks[id] = p
        let text = Data(prompt.utf8)
        DispatchQueue.global().async {
            try? input.fileHandleForWriting.write(contentsOf: text); try? input.fileHandleForWriting.close()
        }
        DispatchQueue.global().asyncAfter(deadline: .now() + 300) { if p.isRunning { p.terminate() } }
        DispatchQueue.global().async { [weak self] in
            let data = out.fileHandleForReading.readDataToEndOfFile()
            p.waitUntilExit()
            let stopped = p.terminationReason == .uncaughtSignal || p.terminationStatus == 143
            DispatchQueue.main.async {
                MainActor.assumeIsolated {
                    guard let self else { return }
                    self.asks[id] = nil
                    let o = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
                    if let r = o?["structured_output"] as? [String: Any], o?["is_error"] as? Bool != true {
                        self.event(["kind": "ask", "id": id, "data": r])
                    } else if stopped { self.event(["kind": "ask", "id": id, "stopped": true]) }
                    else { self.event(["kind": "ask", "id": id, "error": String((o?["result"] as? String ?? "Claude didn't answer. Open Claude Code once to check you're signed in.").prefix(300))]) }
                }
            }
        }
    }

    // A brief or contract you pick: its text only (PDF, Word, RTF or plain text).
    private func readDoc() {
        guard let win = host()?.window else { return }
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = false; panel.canChooseDirectories = false
        panel.allowedContentTypes = [.pdf, .plainText, .rtf, .html] + [UTType("org.openxmlformats.wordprocessingml.document"), UTType("com.microsoft.word.doc")].compactMap { $0 }
        panel.prompt = "Read"
        panel.beginSheetModal(for: win) { [weak self] r in
            guard r == .OK, let url = panel.url else { return }
            let text: String? = url.pathExtension.lowercased() == "pdf" ? PDFDocument(url: url)?.string
                : ["txt", "md", "text", "html", "htm"].contains(url.pathExtension.lowercased()) ? try? String(contentsOf: url, encoding: .utf8)
                : (try? NSAttributedString(url: url, options: [:], documentAttributes: nil))?.string
            let t = (text ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
            self?.event(t.isEmpty ? ["kind": "doc", "error": "Couldn't find any text in \(url.lastPathComponent). If it's a scan, paste the text instead."]
                                  : ["kind": "doc", "name": url.lastPathComponent, "text": String(t.prefix(60000))])
        }
    }

    // MARK: auto-DM server

    private func dmPort(_ dir: String) -> Int {
        let env = (try? String(contentsOfFile: "\(dir)/.env", encoding: .utf8)) ?? ""
        for line in env.split(separator: "\n") where line.hasPrefix("PORT=") {
            if let n = Int(line.dropFirst(5).trimmingCharacters(in: .whitespaces)) { return n }
        }
        return 3000
    }

    private func dmStatus(_ m: [String: Any]) {
        let dir = expand(m["dir"] as? String ?? "")
        let port = dmPort(dir)
        let hasServer = FM.fileExists(atPath: "\(dir)/server.js")
        let hasModules = FM.fileExists(atPath: "\(dir)/node_modules")
        let hasEnv = FM.fileExists(atPath: "\(dir)/.env")
        let ours = dm?.isRunning == true
        let log = Array(dmLog.suffix(80))
        // Answering on its port? (It may also have been started some other way.)
        var req = URLRequest(url: URL(string: "http://127.0.0.1:\(port)/login")!, timeoutInterval: 1.5)
        req.httpMethod = "GET"
        URLSession.shared.dataTask(with: req) { [weak self] _, resp, _ in
            let up = (resp as? HTTPURLResponse) != nil
            DispatchQueue.main.async {
                MainActor.assumeIsolated {
                    self?.event(["kind": "dm", "server": hasServer, "modules": hasModules, "env": hasEnv, "port": port,
                                 "up": up, "ours": ours, "node": findTool("node") != nil, "log": log])
                }
            }
        }.resume()
    }

    private func dmStart(_ m: [String: Any]) {
        let dir = expand(m["dir"] as? String ?? "")
        guard dm?.isRunning != true else { dmStatus(m); return }
        guard FM.fileExists(atPath: "\(dir)/server.js") else { event(["kind": "dm", "error": "No server.js in \(dir). Check the folder in Settings."]); return }
        guard let node = findTool("node") else { event(["kind": "dm", "error": "Couldn't find Node.js. Install it (brew install node), then try again."]); return }
        let p = Process(), out = Pipe()
        p.executableURL = URL(fileURLWithPath: node)
        p.arguments = ["server.js"]
        p.currentDirectoryURL = URL(fileURLWithPath: dir)
        p.environment = toolEnv()
        p.standardInput = FileHandle.nullDevice
        p.standardOutput = out; p.standardError = out
        dmLog = []
        let r = LineReader(out) { [weak self] line in
            guard let self else { return }
            self.dmLog.append(String(line.prefix(400)))
            if self.dmLog.count > 300 { self.dmLog.removeFirst(self.dmLog.count - 300) }
        }
        p.terminationHandler = { [weak self] proc in
            DispatchQueue.main.async {
                MainActor.assumeIsolated {
                    guard let self else { return }
                    self.readers[ObjectIdentifier(proc)] = nil
                    if self.dm === proc { self.dm = nil }
                    self.dmLog.append("— stopped (exit \(proc.terminationStatus)) —")
                    self.dmStatus(m)
                }
            }
        }
        do { try p.run() } catch { event(["kind": "dm", "error": "Couldn't start the server: \(error.localizedDescription)"]); return }
        dm = p
        readers[ObjectIdentifier(p)] = [r]
        DispatchQueue.main.asyncAfter(deadline: .now() + 1.2) { [weak self] in MainActor.assumeIsolated { self?.dmStatus(m) } }
    }

    private func dmStop() { dm?.terminate() }

    // Asks your hosted DM server (https, the address from Settings) for its numbers, or hands it the phone
    // summary. Signs in with the same session cookie the DMs tab uses; redirects aren't followed, so the
    // cookie only ever goes to that address.
    lazy var dmSession = URLSession(configuration: .ephemeral, delegate: NoRedirects(), delegateQueue: nil)
    func dmRequest(_ m: [String: Any], method: String, path: String) -> URLRequest? {
        guard let base = (m["url"] as? String).flatMap({ URL(string: $0) }), Tools.panelAllowed(base), let url = URL(string: path, relativeTo: base),
              let token = Tools.dmToken(for: base, dir: expand(m["dir"] as? String ?? "")) else { return nil }
        var req = URLRequest(url: url, timeoutInterval: 20)
        req.httpMethod = method
        req.httpShouldHandleCookies = false
        req.setValue("autodm_session=\(token)", forHTTPHeaderField: "Cookie")
        return req
    }
    func dmCall(_ m: [String: Any], method: String, path: String, body: Data?, _ done: @escaping @MainActor ([String: Any]?, String?) -> Void) {
        guard let base = (m["url"] as? String).flatMap({ URL(string: $0) }), Tools.panelAllowed(base) else { return }
        guard var req = dmRequest(m, method: method, path: path) else {
            done(nil, "Connect your server again: open DMs and enter its password."); return
        }
        if let body { req.httpBody = body; req.setValue("application/json", forHTTPHeaderField: "Content-Type") }
        dmSession.dataTask(with: req) { data, resp, error in
            let code = (resp as? HTTPURLResponse)?.statusCode ?? 0
            var obj: [String: Any]? = nil, err: String? = nil
            let told = path.hasPrefix("/api/ledger/publish") ? data.flatMap({ (try? JSONSerialization.jsonObject(with: $0)) as? [String: Any] })?["error"] as? String : nil
            if let error { err = error.localizedDescription }
            else if code == 401 { err = "Your server's password has changed. Connect it again in Settings, under DMs." }
            else if code >= 400, let told { err = String(told.prefix(240)) }
            else if code == 404 { err = "Your DM server needs its update first." }
            else if code == 400, let said = data.flatMap({ (try? JSONSerialization.jsonObject(with: $0)) as? [String: Any] })?["error"] as? String { err = String(said.prefix(200)) }
            else if !(200..<300).contains(code) { err = "It answered with an error (\(code))." }
            else if method != "PUT" && code != 204 {
                obj = data.flatMap { (try? JSONSerialization.jsonObject(with: $0)) as? [String: Any] }
                if obj == nil { err = "Its answer couldn't be read." }
            }
            DispatchQueue.main.async { MainActor.assumeIsolated { done(obj, err) } }
        }.resume()
    }

    // MARK: DMs panel

    // Only the dashboard on this Mac (127.0.0.1 / localhost, any port) or an https address.
    static func panelAllowed(_ u: URL) -> Bool {
        if u.scheme == "https", u.host?.isEmpty == false { return true }
        return u.scheme == "http" && (u.host == "127.0.0.1" || u.host == "localhost") && u.port != nil
    }

    // {show: false} hides it (it stays loaded, so it's instant next time); {show: true, url, dark} fills
    // the window with it; {reload: true}.
    func dmView(_ m: [String: Any]) {
        if m["reload"] as? Bool == true { panel?.reload(); return }
        guard m["show"] as? Bool == true, let web = host(), let parent = web.superview,
              let s = m["url"] as? String, let url = URL(string: s), Tools.panelAllowed(url) else { panel?.isHidden = true; return }
        let p: WKWebView
        if let existing = panel { p = existing } else {
            let config = WKWebViewConfiguration()
            config.websiteDataStore = .default()
            config.userContentController.addUserScript(WKUserScript(source: Tools.backScript, injectionTime: .atDocumentEnd, forMainFrameOnly: true))
            config.userContentController.add(panelDelegate, name: "ugcBack")
            p = WKWebView(frame: .zero, configuration: config)
            p.navigationDelegate = panelDelegate
            p.uiDelegate = panelDelegate
            p.autoresizingMask = [.width, .height]
            if #available(macOS 13.3, *) { p.isInspectable = true }
            parent.addSubview(p, positioned: .above, relativeTo: web)   // under the title bar's drag strip
            panel = p
            panelDelegate.back = { [weak self] in
                self?.panel?.isHidden = true
                self?.panelURL = nil   // setup starts from its first open step next time
                self?.send("window.ledgerDmBack && window.ledgerDmBack(); true")
            }
        }
        p.appearance = NSAppearance(named: m["dark"] as? Bool == true ? .darkAqua : .aqua)
        p.frame = parent.bounds
        p.isHidden = false
        p.window?.makeFirstResponder(p)
        let load = { [weak self] in
            guard let self, self.panelURL != url else { return }
            self.panelURL = url
            self.panelDelegate.origin = Tools.origin(url)
            p.load(URLRequest(url: url))
        }
        // The dashboard signs in by itself, on this Mac or hosted (Railway): the same session cookie its login
        // page would set, made from the password in the project's .env (the hosted copy has the same password).
        // The password never leaves this process; only the cookie goes to the dashboard you set in Settings.
        var props: [HTTPCookiePropertyKey: Any] = [.path: "/", .name: "autodm_session",
                                                   .expires: Date().addingTimeInterval(30 * 86400), .init("HttpOnly"): "TRUE"]
        if url.scheme == "https" { props[.secure] = "TRUE" }
        if let host = url.host, let token = Tools.dmToken(for: url, dir: expand(m["dir"] as? String ?? "")),
           let cookie = HTTPCookie(properties: props.merging([.domain: host, .value: token]) { a, _ in a }) {
            p.configuration.websiteDataStore.httpCookieStore.setCookie(cookie) {
                MainActor.assumeIsolated {
                    load()
                    if p.url?.path == "/login" { p.load(URLRequest(url: url)) }   // was waiting on the password page
                }
            }
        } else { load() }
    }

    // The dashboard's session value: HMAC-SHA256 of "dashboard-session" keyed with DASHBOARD_PASSWORD
    // (server.js sessionToken()). Reads .env the way dotenv does for simple lines.
    // Your own server, connected with its address and password: the Keychain keeps its session value (not the
    // password), and it's only ever sent to that address. Otherwise the password in the project's .env.
    static func dmToken(for url: URL, dir: String) -> String? {
        if let s = Keychain.read(DMServer.self, DMServer.key), s.origin == origin(url) { return s.token }
        return dir.isEmpty ? nil : dmSessionToken(dir: dir)
    }
    nonisolated static func sessionValue(_ password: String) -> String {
        HMAC<SHA256>.authenticationCode(for: Data("dashboard-session".utf8), using: SymmetricKey(data: Data(password.utf8))).map { String(format: "%02x", $0) }.joined()
    }

    // {op: "dmPair", url, password}: checks both with the server, then remembers them.
    private func dmPair(_ m: [String: Any]) {
        func fail(_ t: String, _ field: String) { event(["kind": "dmPaired", "error": t, "field": field]) }
        var raw = (m["url"] as? String ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        if !raw.contains("://") { raw = "https://" + raw }
        let password = m["password"] as? String ?? ""
        guard let u = URL(string: raw), Tools.panelAllowed(u), let host = u.host, host.contains(".") || host == "localhost" else { fail("That doesn't look like a web address. It usually ends in .up.railway.app", "url"); return }
        guard !password.isEmpty else { fail("Type the password you chose for your server.", "password"); return }
        let base = "\(u.scheme!)://\(host)\(u.port.map { ":\($0)" } ?? "")", token = Tools.sessionValue(password)
        guard let url = URL(string: base + "/api/ledger") else { return }
        var req = URLRequest(url: url, timeoutInterval: 20)
        req.httpShouldHandleCookies = false
        req.setValue("autodm_session=\(token)", forHTTPHeaderField: "Cookie")
        dmSession.dataTask(with: req) { [weak self] data, resp, error in
            let code = (resp as? HTTPURLResponse)?.statusCode ?? 0
            let obj = data.flatMap { (try? JSONSerialization.jsonObject(with: $0)) as? [String: Any] }
            DispatchQueue.main.async {
                MainActor.assumeIsolated {
                    guard let self else { return }
                    if error != nil { fail("Nothing answered at that address. Check it for typos, and that Railway shows your server as Active.", "url") }
                    else if code == 401 { fail("Your server answered, but that isn't its password.", "password") }
                    else if code == 503 { fail("Your server has no password yet. On Railway, open its Variables and add DASHBOARD_PASSWORD.", "password") }
                    else if code == 502 { fail("Your server is still starting. Wait a minute, then try again.", "url") }
                    else if code == 200, obj?["accounts"] is [Any] {
                        guard Keychain.write(DMServer(origin: Tools.origin(u), token: token), DMServer.key) else { fail("Your Mac's Keychain wouldn't save it. Try again.", "password"); return }
                        self.panelURL = nil   // a dashboard left open from another server isn't shown again
                        self.event(["kind": "dmPaired", "url": base])
                    }
                    else { fail("There's a website at that address, but it isn't an auto-DM server.", "url") }
                }
            }
        }.resume()
    }

    nonisolated static func dmSessionToken(dir: String) -> String? {
        guard let env = try? String(contentsOfFile: "\(dir)/.env", encoding: .utf8) else { return nil }
        for raw in env.split(whereSeparator: \.isNewline) {
            var line = raw.trimmingCharacters(in: .whitespaces)
            if line.hasPrefix("export ") { line = String(line.dropFirst(7)) }
            guard line.hasPrefix("DASHBOARD_PASSWORD") else { continue }
            let rest = line.dropFirst("DASHBOARD_PASSWORD".count).trimmingCharacters(in: .whitespaces)
            guard rest.hasPrefix("=") else { continue }
            var v = rest.dropFirst().trimmingCharacters(in: .whitespaces)
            if let q = v.first, q == "\"" || q == "'" || q == "`", let end = v.dropFirst().firstIndex(of: q) {
                v = String(v[v.index(after: v.startIndex)..<end])
            } else if let hash = v.range(of: " #") { v = v[..<hash.lowerBound].trimmingCharacters(in: .whitespaces) }
            guard !v.isEmpty else { return nil }
            return sessionValue(String(v))
        }
        return nil
    }

    // Added to every dashboard page: room for the window buttons, and a Back item at the top of its sidebar
    // (or a floating Back button where there's no sidebar, like the login page).
    static let backScript = #"""
    (() => {
      if (!window.webkit || !window.webkit.messageHandlers.ugcBack || document.getElementById("ugc-back")) return;
      document.documentElement.classList.add("in-ugc");   // the dashboard's CSS lays itself out like the app
      const css = document.createElement("style");
      css.textContent = `
        #ugc-back { display: flex; align-items: center; gap: 10px; height: 30px; padding: 0 10px; margin: 0 0 -10px; border-radius: 6px;
          font: 500 13px/1 var(--sans, -apple-system, sans-serif); color: var(--graphite, #6B6F79); text-decoration: none; cursor: default; }
        #ugc-back:hover { background: var(--hover, rgba(0,0,0,.04)); color: var(--ink, #1B1C20); }
        #ugc-back svg { width: 16px; height: 16px; fill: none; stroke: currentColor; stroke-width: 1.7; stroke-linecap: round; stroke-linejoin: round; }
        #ugc-back.float { position: fixed; top: 44px; left: 14px; margin: 0; z-index: 1000; }`;
      document.head.appendChild(css);
      const a = document.createElement("a");
      a.id = "ugc-back"; a.href = "#"; a.setAttribute("aria-label", "Back to UGC Ledger");
      a.innerHTML = '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M12 4.5 6.5 10l5.5 5.5"/></svg>Back';
      a.addEventListener("click", (e) => { e.preventDefault(); window.webkit.messageHandlers.ugcBack.postMessage(1); });
      const side = document.querySelector(".sidebar");
      if (side) side.prepend(a); else { a.classList.add("float"); document.body.appendChild(a); }
    })();
    """#

    static func origin(_ u: URL) -> String { "\(u.scheme ?? "")://\(u.host ?? ""):\(u.port ?? (u.scheme == "https" ? 443 : 80))" }
}

struct DMServer: Codable { let origin: String, token: String; static let key = "dm.server" }

final class NoRedirects: NSObject, URLSessionTaskDelegate, @unchecked Sendable {
    func urlSession(_ s: URLSession, task: URLSessionTask, willPerformHTTPRedirection r: HTTPURLResponse, newRequest: URLRequest,
                    completionHandler: @escaping (URLRequest?) -> Void) { completionHandler(nil) }
}

// The dashboard stays on its own server; anything else opens in the browser.
@MainActor
final class DMPanelDelegate: NSObject, WKNavigationDelegate, WKUIDelegate, WKScriptMessageHandler {
    var origin = ""
    var back: (() -> Void)?

    func userContentController(_ uc: WKUserContentController, didReceive message: WKScriptMessage) {
        if message.name == "ugcBack" { back?() }
    }

    func webView(_ w: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url else { decisionHandler(.cancel); return }
        // Setup is done: the replies and numbers are in the app's own DMs page, not the server's dashboard.
        if Tools.origin(url) == origin, url.path == "/dashboard" || url.path.hasPrefix("/dashboard/") { decisionHandler(.cancel); back?(); return }
        if ["about", "blob", "data"].contains(url.scheme ?? "") || Tools.origin(url) == origin { decisionHandler(.allow); return }
        if url.scheme == "http" || url.scheme == "https" { NSWorkspace.shared.open(url) }
        decisionHandler(.cancel)
    }
    func webView(_ w: WKWebView, createWebViewWith c: WKWebViewConfiguration, for action: WKNavigationAction, windowFeatures f: WKWindowFeatures) -> WKWebView? {
        if let url = action.request.url {
            if Tools.origin(url) == origin { w.load(URLRequest(url: url)) }
            else if url.scheme == "http" || url.scheme == "https" { NSWorkspace.shared.open(url) }
        }
        return nil
    }
    func webViewWebContentProcessDidTerminate(_ w: WKWebView) { w.reload() }
    func webView(_ w: WKWebView, runJavaScriptAlertPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
        guard let win = w.window else { completionHandler(); return }
        let a = NSAlert(); a.messageText = message
        a.beginSheetModal(for: win) { _ in completionHandler() }
    }
    func webView(_ w: WKWebView, runJavaScriptConfirmPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        guard let win = w.window else { completionHandler(false); return }
        let a = NSAlert(); a.messageText = message; a.addButton(withTitle: "OK"); a.addButton(withTitle: "Cancel")
        a.beginSheetModal(for: win) { completionHandler($0 == .alertFirstButtonReturn) }
    }
    func webView(_ w: WKWebView, runJavaScriptTextInputPanelWithPrompt prompt: String, defaultText: String?, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (String?) -> Void) {
        guard let win = w.window else { completionHandler(nil); return }
        let a = NSAlert(); a.messageText = prompt; a.addButton(withTitle: "OK"); a.addButton(withTitle: "Cancel")
        let field = NSTextField(frame: NSRect(x: 0, y: 0, width: 280, height: 24)); field.stringValue = defaultText ?? ""
        a.accessoryView = field
        a.beginSheetModal(for: win) { completionHandler($0 == .alertFirstButtonReturn ? field.stringValue : nil) }
    }
    func webView(_ w: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters, initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        guard let win = w.window else { completionHandler(nil); return }
        let p = NSOpenPanel(); p.allowsMultipleSelection = parameters.allowsMultipleSelection; p.canChooseDirectories = false
        p.beginSheetModal(for: win) { completionHandler($0 == .OK ? p.urls : nil) }
    }
}
