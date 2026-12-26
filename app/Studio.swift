// The Studio page: videos you drop in, their covers and player, grading, and posting through your DM server.
//
// Files: a dropped video is copied into <editing folder>/<campaign folder>/raw (an already edited one into
// finished/<date>), so the original is never touched. Only files inside the editing folder are ever played,
// graded or uploaded, and only files you picked or dropped are ever copied in.
// Grading: Claude sees frames of the video and what's said in it. Like `ask`, it has no tools.
import AVFoundation
import AVKit
import Cocoa
import UniformTypeIdentifiers
import WebKit

let VIDEO_EXT: Set<String> = ["mp4", "mov", "m4v"]

// The page's web view, except that video files dropped on it are handed to Studio (a page can't see a file's path).
final class DropWeb: WKWebView {
    var onVideos: ([URL], CGPoint) -> Void = { _, _ in }
    var onHover: (Bool, CGPoint) -> Void = { _, _ in }
    // Where the pointer is on the page, so a clip can land on one of today's slots.
    private func spot(_ i: NSDraggingInfo) -> CGPoint { let p = convert(i.draggingLocation, from: nil); return CGPoint(x: p.x, y: isFlipped ? p.y : bounds.height - p.y) }
    private func videos(_ i: NSDraggingInfo) -> [URL] {
        (i.draggingPasteboard.readObjects(forClasses: [NSURL.self], options: [.urlReadingFileURLsOnly: true]) as? [URL] ?? []).filter { VIDEO_EXT.contains($0.pathExtension.lowercased()) }
    }
    override func draggingEntered(_ i: NSDraggingInfo) -> NSDragOperation { if videos(i).isEmpty { return super.draggingEntered(i) }; onHover(true, spot(i)); return .copy }
    override func draggingUpdated(_ i: NSDraggingInfo) -> NSDragOperation {
        if videos(i).isEmpty { return super.draggingUpdated(i) }
        let p = spot(i); if hypot(p.x - last.x, p.y - last.y) > 3 { last = p; onHover(true, p) }
        return .copy
    }
    private var last = CGPoint.zero
    override func draggingExited(_ i: NSDraggingInfo?) { onHover(false, .zero); super.draggingExited(i) }
    override func prepareForDragOperation(_ i: NSDraggingInfo) -> Bool { videos(i).isEmpty ? super.prepareForDragOperation(i) : true }
    override func performDragOperation(_ i: NSDraggingInfo) -> Bool {
        if videos(i).isEmpty { return super.performDragOperation(i) }
        let v = i.draggingPasteboard.readObjects(forClasses: [NSURL.self], options: [.urlReadingFileURLsOnly: true]) as? [URL] ?? []   // the page sorts out which go where
        onHover(false, .zero); onVideos(v, spot(i)); return true
    }
}

@MainActor
final class StudioFiles {
    var offered: [String: URL] = [:]     // files you picked or dropped, by the token the page knows them by
    var player: NSPanel?
    var uploads: [String: URLSessionTask] = [:]
    var exports: [String: Process] = [:]
    var stopped = Set<String>()           // exports you pressed Stop on
    var phoneSizes: [URL: Int] = [:]      // clips from your phone as last seen, to tell when one has finished arriving
}

// A path the page asks for: a video that exists inside the editing folder, after following links.
func studioVideo(_ path: Any?, root: Any?) -> URL? {
    guard let p = path as? String, let r = root as? String, !p.isEmpty, !r.isEmpty else { return nil }
    let base = URL(fileURLWithPath: expand(r)).resolvingSymlinksInPath().standardizedFileURL.path
    let u = URL(fileURLWithPath: expand(p)).resolvingSymlinksInPath().standardizedFileURL
    var dir: ObjCBool = false
    guard base.count > 1, u.path.hasPrefix(base + "/"), VIDEO_EXT.contains(u.pathExtension.lowercased()),
          FM.fileExists(atPath: u.path, isDirectory: &dir), !dir.boolValue else { return nil }
    return u
}

private func freeName(_ dir: URL, _ name: String) -> URL {
    let ext = (name as NSString).pathExtension
    var stem = (name as NSString).deletingPathExtension.replacingOccurrences(of: "[^A-Za-z0-9._-]+", with: "_", options: .regularExpression).trimmingCharacters(in: CharacterSet(charactersIn: "._-"))
    if stem.isEmpty { stem = "video" }
    stem = String(stem.prefix(80))
    let dot = ext.isEmpty ? "" : ".\(ext)"
    var u = dir.appendingPathComponent(stem + dot), n = 2
    while FM.fileExists(atPath: u.path) { u = dir.appendingPathComponent("\(stem)_\(n)\(dot)"); n += 1 }
    return u
}

private func jpeg(_ img: CGImage, _ q: Double) -> Data? { NSBitmapImageRep(cgImage: img).representation(using: .jpeg, properties: [.compressionFactor: q]) }

private func frames(_ url: URL, at times: [Double], size: CGFloat) async -> [(Double, Data)] {
    let gen = AVAssetImageGenerator(asset: AVURLAsset(url: url))
    gen.appliesPreferredTrackTransform = true
    gen.maximumSize = CGSize(width: size, height: size * 2)
    gen.requestedTimeToleranceBefore = CMTime(value: 1, timescale: 10); gen.requestedTimeToleranceAfter = CMTime(value: 1, timescale: 10)
    var out: [(Double, Data)] = []
    for t in times { if let img = try? await gen.image(at: CMTime(seconds: t, preferredTimescale: 600)).image, let d = jpeg(img, 0.72) { out.append((t, d)) } }
    return out
}

// New videos in Downloads that came from a phone: AirDropped ones say so in their quarantine note, and the camera
// names its files IMG_1234. Only names and dates are read; nothing is opened or copied until you add it.
func phoneClips(_ dir: URL, days: Double = 2) throws -> [(url: URL, key: String, size: Int)] {
    let keys: [URLResourceKey] = [.addedToDirectoryDateKey, .fileSizeKey, .isRegularFileKey]
    return try FM.contentsOfDirectory(at: dir, includingPropertiesForKeys: keys, options: .skipsHiddenFiles).compactMap { u in
        guard VIDEO_EXT.contains(u.pathExtension.lowercased()), let r = try? u.resourceValues(forKeys: Set(keys)), r.isRegularFile == true,
              let at = r.addedToDirectoryDate, at > Date(timeIntervalSinceNow: -days * 86400), let size = r.fileSize, size > 0 else { return nil }
        let n = getxattr(u.path, "com.apple.quarantine", nil, 0, 0, 0)
        var buf = [UInt8](repeating: 0, count: max(0, n)); if n > 0 { _ = getxattr(u.path, "com.apple.quarantine", &buf, n, 0, 0) }
        let from = String(decoding: buf, as: UTF8.self).lowercased()
        guard from.contains("sharingd") || from.contains("airdrop") || u.lastPathComponent.range(of: "^IMG_\\d{4}\\b", options: [.regularExpression, .caseInsensitive]) != nil else { return nil }
        return (u, "\(u.lastPathComponent)|\(Int(at.timeIntervalSince1970))", size)
    }.sorted { $0.key < $1.key }
}

// What's said in an edit: the editor keeps each video's lines in edits/<name>/edit.txt, cut ones starting with #.
func spokenText(_ video: URL, root: String) -> String {
    let base = URL(fileURLWithPath: expand(root)).resolvingSymlinksInPath().standardizedFileURL.path
    let stem = video.deletingPathExtension().lastPathComponent.replacingOccurrences(of: "_(trial\\d+|hook[A-Z]|preview)$", with: "", options: .regularExpression)
    var dir = video.deletingLastPathComponent()
    while dir.path.hasPrefix(base + "/") {
        for f in [dir.appendingPathComponent("edits/\(stem)/edit.txt"), dir.appendingPathComponent("edit.txt")] {
            if let t = try? String(contentsOf: f, encoding: .utf8) {
                return String(t.split(separator: "\n").filter { !$0.hasPrefix("#") }.joined(separator: "\n").prefix(6000))
            }
        }
        dir.deleteLastPathComponent()
    }
    return ""
}

// What a file is, with a small picture of it. Pictures Claude can't open (an iPhone's HEIC, TIFF…) become JPEGs.
private func describe(_ file: URL, _ name: String) async -> [String: Any] {
    var u = file, thumb: Data?
    let t = UTType(filenameExtension: file.pathExtension.lowercased())
    var kind = "file"
    if t?.conforms(to: .image) == true, t?.conforms(to: .svg) != true, let src = CGImageSourceCreateWithURL(file as CFURL, nil) {
        kind = "picture"
        func made(_ px: Int) -> CGImage? { CGImageSourceCreateThumbnailAtIndex(src, 0, [kCGImageSourceCreateThumbnailFromImageAlways: true, kCGImageSourceCreateThumbnailWithTransform: true, kCGImageSourceThumbnailMaxPixelSize: px] as CFDictionary) }
        if let i = made(64) { thumb = jpeg(i, 0.6) }
        if !["png", "jpg", "jpeg", "gif", "webp"].contains(file.pathExtension.lowercased()), let i = made(4096), let d = jpeg(i, 0.92) {
            let to = freeName(file.deletingLastPathComponent(), file.deletingPathExtension().lastPathComponent + ".jpg")
            if (try? d.write(to: to, options: .atomic)) != nil { try? FM.removeItem(at: file); u = to }
        }
    } else if t?.conforms(to: .movie) == true { kind = "video"; thumb = await frames(file, at: [0.5], size: 64).first?.1 }
    else if t?.conforms(to: .audio) == true { kind = "sound" }
    return ["path": u.path, "name": name, "kind": kind, "thumb": thumb.map { "data:image/jpeg;base64," + $0.base64EncodedString() } ?? ""]
}

extension Tools {
    private func token(_ u: URL) -> String {
        if let t = studio.offered.first(where: { $0.value == u })?.key { return t }
        let t = UUID().uuidString; studio.offered[t] = u; return t
    }
    func offer(_ urls: [URL], at p: CGPoint? = nil) {
        let list = urls.prefix(40).map { u -> [String: Any] in ["token": token(u), "name": u.lastPathComponent] }
        var e: [String: Any] = ["kind": "studioFiles", "files": list]
        if let p { e["x"] = Double(p.x); e["y"] = Double(p.y) }
        if !list.isEmpty { event(e) }
    }

    func studioOp(_ op: String, _ m: [String: Any]) {
        let id = m["id"] as? String ?? "", root = m["root"] as? String ?? ""
        func gone(_ t: String = "That video isn't in your editing folder any more.") { event(["kind": "studio", "id": id, "type": "error", "text": t]) }
        if op.hasPrefix("tl") { timelineOp(op, m); return }   // the editor (Timeline.swift)
        switch op {
        case "studioPick":
            let p = NSOpenPanel()
            p.allowsMultipleSelection = true; p.canChooseDirectories = false
            p.allowedContentTypes = [.movie, .mpeg4Movie, .quickTimeMovie]; p.prompt = "Add"
            guard let w = window() else { return }
            p.beginSheetModal(for: w) { [weak self] r in if r == .OK { self?.offer(p.urls) } }
        case "studioRoot":
            let p = NSOpenPanel()
            p.canChooseDirectories = true; p.canChooseFiles = false; p.canCreateDirectories = true
            p.message = "Pick the folder your videos should live in. Each campaign gets its own folder inside it."; p.prompt = "Use this folder"
            guard let w = window() else { return }
            p.beginSheetModal(for: w) { [weak self] r in if r == .OK, let u = p.url { self?.event(["kind": "studioRoot", "path": (u.path as NSString).abbreviatingWithTildeInPath]) } }
        case "studioAdd": studioAdd(m)
        case "attAdd": attAdd(m)
        case "studioCover":
            guard let u = studioVideo(m["path"], root: root) else { event(["kind": "studio", "id": id, "type": "cover", "which": m["which"] as? String ?? "", "missing": true]); return }
            let which = m["which"] as? String ?? ""
            Task { [weak self] in
                let secs = (try? await AVURLAsset(url: u).load(.duration).seconds) ?? 0
                let want = m["at"] as? Double ?? 0
                let f = await frames(u, at: [want > 0 && want < secs ? want : min(0.6, secs / 2)], size: 360).first?.1
                var e: [String: Any] = ["kind": "studio", "id": id, "type": "cover", "which": which, "path": u.path, "secs": secs.isFinite ? secs : 0]
                if let f { e["data"] = "data:image/jpeg;base64," + f.base64EncodedString() }
                self?.event(e)
            }
        case "studioWatch":   // to play it in the page
            guard let asked = m["path"] as? String else { return }
            guard let u = studioVideo(asked, root: root) else { event(["kind": "studio", "id": id, "type": "watch", "asked": asked, "missing": true]); return }
            event(["kind": "studio", "id": id, "type": "watch", "asked": asked, "url": media.offer(u)])
        case "studioFrame":   // the cover you chose, as a picture beside the video, for apps you post to by hand
            guard let u = studioVideo(m["path"], root: root) else { gone(); return }
            let at = m["at"] as? Double ?? 0
            Task { [weak self] in
                let to = u.deletingPathExtension().appendingPathExtension("cover.jpg")
                guard let d = await frames(u, at: [at], size: 1080).first?.1, (try? d.write(to: to, options: .atomic)) != nil else { self?.event(["kind": "studio", "id": id, "type": "error", "text": "The cover couldn't be saved."]); return }
                NSWorkspace.shared.activateFileViewerSelecting([to])
            }
        case "phoneLook":
            let dir = FM.urls(for: .downloadsDirectory, in: .userDomainMask)[0]
            DispatchQueue.global(qos: .utility).async {
                let r = Result { try phoneClips(dir) }
                DispatchQueue.main.async { MainActor.assumeIsolated { [weak self] in
                    guard let self else { return }
                    switch r {
                    case .failure: self.event(["kind": "phoneClips", "error": "UGC Ledger isn't allowed to look in Downloads. Turn it on in System Settings, under Privacy & Security, Files and Folders."])
                    case .success(let all):   // one still arriving waits until its size stops changing
                        let ready = all.filter { self.studio.phoneSizes[$0.url] == $0.size }
                        let settled = ready.count == all.count
                        self.studio.phoneSizes = Dictionary(all.map { ($0.url, $0.size) }, uniquingKeysWith: { a, _ in a })
                        self.event(["kind": "phoneClips", "files": ready.map { ["token": self.token($0.url), "name": $0.url.lastPathComponent, "key": $0.key] }])
                        if !settled { DispatchQueue.main.asyncAfter(deadline: .now() + 3) { MainActor.assumeIsolated { [weak self] in self?.studioOp("phoneLook", m) } } }
                    }
                } }
            }
        case "studioPlay":
            guard let u = studioVideo(m["path"], root: root) else { gone(); return }
            play(u)
        case "studioReveal":
            guard let u = studioVideo(m["path"], root: root) else { gone(); return }
            NSWorkspace.shared.activateFileViewerSelecting([u])
        case "studioGrade": studioGrade(m)
        case "studioCheck": studioCheck(m)
        case "studioScreen": studioScreen(m)
        case "pubList": dmCall(m, method: "GET", path: "/api/ledger/publish", body: nil) { [weak self] obj, err in
            var e = obj ?? [:]; e["kind"] = "pubList"; e["error"] = err; self?.event(e)
        }
        case "pubSend": pubSend(m)
        case "pubCancel":
            guard id.range(of: "^[A-Za-z0-9_-]{6,64}$", options: .regularExpression) != nil else { return }
            studio.uploads[id]?.cancel()
            dmCall(m, method: "DELETE", path: "/api/ledger/publish/\(id)", body: nil) { [weak self] _, err in
                var e: [String: Any] = ["kind": "studio", "id": id, "type": "taken"]; e["text"] = err; self?.event(e)
            }
        case "mcpAdd": mcpAdd()
        default: break
        }
    }

    // Files that go along with a message to Claude: picked, dropped or pasted, copied into <editing folder>/.studio-files/<date>
    // so they're still there when a later edit needs them. Always answers once, also when nothing was added.
    private func attAdd(_ m: [String: Any]) {
        let key = m["key"] as? String ?? ""
        func answer(_ files: [[String: Any]], _ error: String = "") { event(["kind": "att", "key": key, "files": files, "error": error]) }
        let rootURL = URL(fileURLWithPath: expand(m["root"] as? String ?? "")).resolvingSymlinksInPath().standardizedFileURL
        var isDir: ObjCBool = false
        guard let r = m["root"] as? String, !r.isEmpty, FM.fileExists(atPath: rootURL.path, isDirectory: &isDir), isDir.boolValue else { answer([], "Your editing folder wasn't found. Check it in Settings, under Editing."); return }
        let dir = rootURL.appendingPathComponent(".studio-files/\(stamp("yyyy-MM-dd"))", isDirectory: true)
        func bring(_ urls: [URL], _ pasted: (String, Data)? = nil) {
            Task.detached(priority: .userInitiated) { [weak self] in
                var done: [[String: Any]] = [], bad: [String] = []
                try? FM.createDirectory(at: dir, withIntermediateDirectories: true)
                for u in urls.prefix(20) {
                    var d: ObjCBool = false
                    guard FM.fileExists(atPath: u.path, isDirectory: &d), !d.boolValue else { bad.append(u.lastPathComponent); continue }
                    do { let to = freeName(dir, u.lastPathComponent); try FM.copyItem(at: u, to: to); done.append(await describe(to, u.lastPathComponent)) } catch { bad.append(u.lastPathComponent) }
                }
                if let (name, data) = pasted {
                    do { let to = freeName(dir, name); try data.write(to: to, options: .atomic); done.append(await describe(to, name)) } catch { bad.append(name) }
                }
                let (files, missed) = (done, bad)
                await MainActor.run { [weak self] in self?.event(["kind": "att", "key": key, "files": files, "error": missed.isEmpty ? "" : "Couldn't add \(missed.joined(separator: ", "))."]) }
            }
        }
        if let b = m["data"] as? String {
            guard b.count < 90_000_000, let d = Data(base64Encoded: b), !d.isEmpty else { answer([], "That file couldn't be read."); return }
            bring([], (((m["name"] as? String ?? "pasted.png") as NSString).lastPathComponent, d)); return
        }
        if let t = m["tokens"] as? [String] { bring(t.compactMap { studio.offered.removeValue(forKey: $0) }); return }
        guard let w = window() else { answer([]); return }
        let p = NSOpenPanel()
        p.allowsMultipleSelection = true; p.canChooseDirectories = false; p.prompt = "Add"; p.message = "Pick images, clips, songs or documents to give Claude."
        p.beginSheetModal(for: w) { r in if r == .OK { bring(p.urls) } else { answer([]) } }
    }

    private func studioAdd(_ m: [String: Any]) {
        let id = m["id"] as? String ?? "", edited = m["edited"] as? Bool ?? false
        func fail(_ t: String) { event(["kind": "studio", "id": id, "type": "error", "text": t, "add": true]) }
        guard let token = m["token"] as? String, let src = studio.offered[token] else { fail("Drop that video in again."); return }
        let rootURL = URL(fileURLWithPath: expand(m["root"] as? String ?? "")).resolvingSymlinksInPath().standardizedFileURL
        var isDir: ObjCBool = false
        guard let folder = m["folder"] as? String, !folder.isEmpty, !folder.hasPrefix("."), !folder.contains("/"), !folder.contains(":"), folder.count < 100,
              m["root"] as? String != "", FM.fileExists(atPath: rootURL.path, isDirectory: &isDir), isDir.boolValue else { fail("Your editing folder wasn't found. Check it in Settings, under Editing."); return }
        studio.offered[token] = nil
        let home = rootURL.appendingPathComponent(folder, isDirectory: true)
        let dir = edited ? home.appendingPathComponent("\(FM.fileExists(atPath: home.path + "/finished videos") ? "finished videos" : "finished")/\(stamp("yyyy-MM-dd"))", isDirectory: true) : home.appendingPathComponent("raw", isDirectory: true)
        let real = src.resolvingSymlinksInPath().standardizedFileURL
        if real.path.hasPrefix(home.path + "/") { event(["kind": "studio", "id": id, "type": "added", "path": real.path]); return }   // already there
        DispatchQueue.global(qos: .userInitiated).async {
            var path = "", problem = ""
            do {
                try FM.createDirectory(at: dir, withIntermediateDirectories: true)
                let to = freeName(dir, src.lastPathComponent)
                try FM.copyItem(at: src, to: to); path = to.path
            } catch { problem = "Couldn't copy \(src.lastPathComponent): \(error.localizedDescription)" }
            let (done, bad) = (path, problem)
            DispatchQueue.main.async { MainActor.assumeIsolated { [weak self] in
                self?.event(bad.isEmpty ? ["kind": "studio", "id": id, "type": "added", "path": done] : ["kind": "studio", "id": id, "type": "error", "text": bad, "add": true])
            } }
        }
    }

    private func play(_ u: URL) {
        let v = AVPlayerView(); v.player = AVPlayer(url: u); v.controlsStyle = .floating
        let h = min(760, (window()?.screen?.visibleFrame.height ?? 800) - 80)
        (studio.player?.contentView as? AVPlayerView)?.player?.pause()
        let p = studio.player ?? NSPanel(contentRect: NSRect(x: 0, y: 0, width: h * 9 / 16, height: h), styleMask: [.titled, .closable, .resizable, .utilityWindow], backing: .buffered, defer: false)
        if studio.player == nil {
            p.isReleasedWhenClosed = false; p.center(); studio.player = p
            NotificationCenter.default.addObserver(forName: NSWindow.willCloseNotification, object: p, queue: .main) { n in
                MainActor.assumeIsolated { (((n.object as? NSWindow)?.contentView) as? AVPlayerView)?.player?.pause() }
            }
        }
        p.title = u.lastPathComponent; p.contentView = v
        p.makeKeyAndOrderFront(nil); v.player?.play()
    }

    // {id, path, root, system, prompt, schema}: frames from the first seconds and the rest, what's said, and your question.
    private func studioGrade(_ m: [String: Any]) {
        let id = m["id"] as? String ?? "", what = m["as"] as? String == "point" ? "point" : "grade", key = "\(what):" + id
        func answer(_ x: [String: Any]) { event(x.merging(["kind": "studio", "id": id, "type": what]) { a, _ in a }) }
        guard let system = m["system"] as? String, let prompt = m["prompt"] as? String, let schema = m["schema"] as? String, asks[key] == nil else { return }
        guard let u = studioVideo(m["path"], root: m["root"]) else { answer(["text": "That video isn't in your editing folder any more."]); return }
        guard let claude = findTool("claude") else { answer(["text": "Couldn't find the claude command. Install Claude Code, then try again."]); return }
        let said = spokenText(u, root: m["root"] as? String ?? "")
        let p = Process(), input = Pipe(), out = Pipe()
        asks[key] = p   // holds the place while the frames are read
        Task { [weak self] in
            let secs = (try? await AVURLAsset(url: u).load(.duration).seconds) ?? 0
            guard secs.isFinite, secs > 0.5 else { self?.asks[key] = nil; answer(["text": "Couldn't read that video."]); return }
            // In small steps: older Swift compilers give up on it as one expression.
            var times: [Double] = [0.05, 0.8, 1.6, 2.5]
            for i in 1...10 { let step: Double = (secs - 2.7) * Double(i) / 10; times.append(2.5 + step) }
            times = times.filter { (t: Double) -> Bool in t < secs && t >= 0 }
            let shots = await frames(u, at: times, size: 420)
            guard let self, !shots.isEmpty else { self?.asks[key] = nil; answer(["text": "Couldn't read that video."]); return }
            var content: [[String: Any]] = []
            for (t, d) in shots {
                content.append(["type": "text", "text": String(format: "Frame at %.1f s:", t)])
                content.append(["type": "image", "source": ["type": "base64", "media_type": "image/jpeg", "data": d.base64EncodedString()]])
            }
            let long: String = String(format: "\n\nThe video is %.0f seconds long.", secs)
            let heard: String = said.isEmpty ? "\nThere's no transcript: go by the captions you can read in the frames, and don't guess at what isn't shown." : "\n<said>\n\(said)\n</said>"
            content.append(["type": "text", "text": prompt + long + heard])
            let message: [String: Any] = ["role": "user", "content": content], turn: [String: Any] = ["type": "user", "message": message]
            guard let line = try? JSONSerialization.data(withJSONObject: turn) else { self.asks[key] = nil; return }
            let dir = FM.temporaryDirectory.appendingPathComponent("ugc-ledger-ask", isDirectory: true)
            try? FM.createDirectory(at: dir, withIntermediateDirectories: true)
            p.executableURL = URL(fileURLWithPath: claude)
            p.arguments = ["-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--tools", "", "--strict-mcp-config", "--setting-sources", "",
                           "--no-session-persistence", "--system-prompt", system, "--json-schema", schema]
            p.currentDirectoryURL = dir; p.environment = toolEnv()
            p.standardInput = input; p.standardOutput = out; p.standardError = FileHandle.nullDevice
            do { try p.run() } catch { self.asks[key] = nil; answer(["text": "Couldn't start claude: \(error.localizedDescription)"]); return }
            DispatchQueue.global().async { try? input.fileHandleForWriting.write(contentsOf: line + Data("\n".utf8)); try? input.fileHandleForWriting.close() }
            DispatchQueue.global().async {
                let data = out.fileHandleForReading.readDataToEndOfFile(); p.waitUntilExit()
                let stopped = p.terminationReason == .uncaughtSignal
                DispatchQueue.main.async { MainActor.assumeIsolated {
                    self.asks[key] = nil
                    let o = data.split(separator: 10).compactMap { (try? JSONSerialization.jsonObject(with: Data($0))) as? [String: Any] }.last { $0["type"] as? String == "result" }
                    if let r = o?["structured_output"] as? [String: Any] { answer(["data": r, "heard": !said.isEmpty]) }
                    else if stopped { answer(["stopped": true]) }
                    else { answer(["text": String((o?["result"] as? String ?? "Claude didn't answer. Open Claude Code once to check you're signed in.").prefix(300))]) }
                } }
            }
        }
    }

    // Saves the job on your server, then uploads the video to it. Already uploaded (`keep`): only its time and caption change.
    private func pubSend(_ m: [String: Any]) {
        let id = m["id"] as? String ?? ""
        func say(_ x: [String: Any]) { event(x.merging(["kind": "studio", "id": id, "type": "job"]) { a, _ in a }) }
        guard id.range(of: "^[A-Za-z0-9_-]{6,64}$", options: .regularExpression) != nil, studio.uploads[id] == nil else { return }
        guard let u = studioVideo(m["path"], root: m["root"]) else { say(["status": "failed", "error": "That video isn't in your editing folder any more."]); return }
        guard let body = try? JSONSerialization.data(withJSONObject: ["id": id, "account": m["account"] as? String ?? "", "caption": m["caption"] as? String ?? "", "cover": m["cover"] as? Double ?? 0, "due": m["due"] as? Double ?? 0, "trial": m["trial"] as? String ?? ""] as [String: Any]) else { return }
        dmCall(m, method: "POST", path: "/api/ledger/publish", body: body) { [weak self] obj, err in
            guard let self else { return }
            if let err { say(["status": "failed", "error": err]); return }
            // A server from before trial reels would post it to everyone: take it back while it still has no video.
            if let want = m["trial"] as? String, !want.isEmpty, obj?["trial"] as? String != want {
                self.dmCall(m, method: "DELETE", path: "/api/ledger/publish/\(id)", body: nil) { _, _ in }
                say(["status": "failed", "error": "Your DM server needs its update before it can post trial reels. Nothing was posted."]); return
            }
            if obj?["status"] as? String == "queued" { say(obj ?? [:]); return }
            guard var req = self.dmRequest(m, method: "PUT", path: "/api/ledger/publish/\(id)/video") else { return }
            req.timeoutInterval = 1200
            req.setValue("video/mp4", forHTTPHeaderField: "Content-Type")
            let t = self.dmSession.uploadTask(with: req, fromFile: u) { data, resp, error in
                let code = (resp as? HTTPURLResponse)?.statusCode ?? 0, o = data.flatMap { (try? JSONSerialization.jsonObject(with: $0)) as? [String: Any] }
                let cancelled = (error as? URLError)?.code == .cancelled
                let problem = error?.localizedDescription ?? (code == 200 ? nil : o?["error"] as? String ?? "The upload stopped (\(code)).")
                DispatchQueue.main.async { MainActor.assumeIsolated {
                    self.studio.uploads[id] = nil
                    if cancelled { return }
                    if let problem { say(["status": "failed", "error": String(problem.prefix(240))]) } else { say(o ?? [:]) }
                } }
            }
            self.studio.uploads[id] = t; say(["status": "uploading"]); t.resume()
        }
    }

    // Settings > "Ask Claude about your numbers": registers this app as a read-only tool in Claude Code.
    private func mcpAdd() {
        guard let claude = findTool("claude"), let me = Bundle.main.executablePath else { event(["kind": "mcp", "error": "Couldn't find the claude command. Install Claude Code, then try again."]); return }
        DispatchQueue.global().async {
            func run(_ a: [String]) -> (Int32, String) {
                let p = Process(), out = Pipe(); p.executableURL = URL(fileURLWithPath: claude); p.arguments = a; p.environment = toolEnv()
                p.currentDirectoryURL = FM.temporaryDirectory; p.standardInput = FileHandle.nullDevice; p.standardOutput = out; p.standardError = out
                do { try p.run() } catch { return (1, error.localizedDescription) }
                let d = out.fileHandleForReading.readDataToEndOfFile(); p.waitUntilExit()
                return (p.terminationStatus, String(data: d, encoding: .utf8) ?? "")
            }
            _ = run(["mcp", "remove", "--scope", "user", "ugc-ledger"])   // an older copy of this same entry
            let (code, text) = run(["mcp", "add", "--scope", "user", "ugc-ledger", "--", me, "--mcp"])
            DispatchQueue.main.async { MainActor.assumeIsolated { [weak self] in
                self?.event(code == 0 ? ["kind": "mcp", "ok": true] : ["kind": "mcp", "error": String(text.prefix(200))])
            } }
        }
    }
}
