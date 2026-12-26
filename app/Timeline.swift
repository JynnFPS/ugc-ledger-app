// Studio's editor: opening, saving and exporting a video's timeline, and light copies of its clips to play.
//
// A finished video has its pieces beside it (<name>.timeline.json, written by the ugc-editor). Your changes are kept
// in <name>.draft.json until you export, which makes a new version next to the old one: nothing is written over.
// The page plays files only through ledger-media://m/<token>, and only files handed out here have a token.
import Cocoa
import UniformTypeIdentifiers
import WebKit

let SONG_EXT: Set<String> = ["mp3", "m4a", "wav", "aac", "aif", "aiff", "caf", "flac"]
private let UGC = "~/.claude/skills/ugc-editor/bin/ugc"

final class MediaFiles: NSObject, WKURLSchemeHandler {
    static let scheme = "ledger-media"
    private var files: [String: URL] = [:], stopped = Set<ObjectIdentifier>()
    func offer(_ u: URL) -> String {
        if let t = files.first(where: { $0.value == u })?.key { return "\(MediaFiles.scheme)://m/\(t)" }
        let t = UUID().uuidString; files[t] = u
        return "\(MediaFiles.scheme)://m/\(t)"
    }
    func webView(_ w: WKWebView, start task: WKURLSchemeTask) {
        guard let url = task.request.url, let f = files[url.lastPathComponent] else { task.didFailWithError(URLError(.fileDoesNotExist)); return }
        let id = ObjectIdentifier(task)
        DispatchQueue.global(qos: .userInitiated).async {
            let data = try? Data(contentsOf: f, options: .mappedIfSafe)
            let type = UTType(filenameExtension: f.pathExtension)?.preferredMIMEType ?? "application/octet-stream"
            DispatchQueue.main.async { MainActor.assumeIsolated {
                if self.stopped.remove(id) != nil { return }
                guard let data, let r = HTTPURLResponse(url: url, statusCode: 200, httpVersion: "HTTP/1.1", headerFields: ["Content-Type": type, "Content-Length": "\(data.count)", "Access-Control-Allow-Origin": "*", "Cache-Control": "no-store"])
                else { task.didFailWithError(URLError(.cannotOpenFile)); return }
                task.didReceive(r); task.didReceive(data); task.didFinish()
            } }
        }
    }
    func webView(_ w: WKWebView, stop task: WKURLSchemeTask) { stopped.insert(ObjectIdentifier(task)) }
}

extension Tools {
    private func beside(_ video: URL, _ end: String) -> URL { video.deletingPathExtension().appendingPathExtension(end) }

    // The next free version: my_video_v16.mp4 -> my_video_v17.mp4, in today's finished folder of the same client.
    static func nextVersion(_ video: URL, today: String) -> URL {
        var dir = video.deletingLastPathComponent()
        if dir.lastPathComponent.range(of: "^\\d{4}-\\d{2}-\\d{2}$", options: .regularExpression) != nil { dir = dir.deletingLastPathComponent().appendingPathComponent(today, isDirectory: true) }
        var stem = video.deletingPathExtension().lastPathComponent, n = 1
        if let r = stem.range(of: "_v\\d{1,4}$", options: .regularExpression) { n = Int(stem[r].dropFirst(2)) ?? 1; stem = String(stem[..<r.lowerBound]) }
        // past every version in both folders, so v18 never means two videos
        for d in Set([dir, video.deletingLastPathComponent()]) {
            for f in (try? FM.contentsOfDirectory(atPath: d.path)) ?? [] where f.hasPrefix(stem + "_v") {
                if let k = Int(f.dropFirst(stem.count + 2).prefix { $0.isNumber }) { n = max(n, k) }
            }
        }
        return dir.appendingPathComponent("\(stem)_v\(n + 1).mp4")
    }

    // The other versions of this video in its folder: my_video_v14.mp4, my_video_v15.mp4…
    static func versions(_ video: URL) -> [String] {
        let dir = video.deletingLastPathComponent(), stem = video.deletingPathExtension().lastPathComponent
        guard let r = stem.range(of: "_v\\d{1,4}$", options: .regularExpression) else { return [] }
        return ((try? FM.contentsOfDirectory(atPath: dir.path)) ?? []).filter { VIDEO_EXT.contains(($0 as NSString).pathExtension.lowercased()) && ($0 as NSString).deletingPathExtension.range(of: "^" + NSRegularExpression.escapedPattern(for: String(stem[..<r.lowerBound])) + "_v\\d{1,4}$", options: .regularExpression) != nil }.map { dir.appendingPathComponent($0).path }
    }

    // Runs `ugc timeline …` (or another of its tools): each line it prints, then how it went.
    func ugc(_ args: [String], tool what: String = "timeline", line: @escaping (String) -> Void = { _ in }, done: @escaping (Bool, String) -> Void) -> Process? {
        let tool = expand(UGC)
        guard FM.isExecutableFile(atPath: tool) else { done(false, what == "timeline" ? "The ugc-editor isn't installed on this Mac, so this video can't be opened here." : "This needs the ugc-editor, which isn't installed on this Mac."); return nil }
        let p = Process(), out = Pipe(), err = Pipe()
        p.executableURL = URL(fileURLWithPath: tool); p.arguments = [what] + args
        p.environment = toolEnv().merging(["PYTHONUNBUFFERED": "1"]) { _, b in b }
        p.standardInput = FileHandle.nullDevice; p.standardOutput = out; p.standardError = err
        do { try p.run() } catch { done(false, error.localizedDescription); return nil }
        DispatchQueue.global(qos: .userInitiated).async {
            var bad = Data(); let g = DispatchGroup(); g.enter()
            DispatchQueue.global().async { bad = err.fileHandleForReading.readDataToEndOfFile(); g.leave() }
            var buf = Data(), all = Data()
            while case let d = out.fileHandleForReading.availableData, !d.isEmpty {
                buf.append(d); all.append(d)
                while let i = buf.firstIndex(of: 10) { let s = String(decoding: buf[buf.startIndex..<i], as: UTF8.self); buf.removeSubrange(buf.startIndex...i); DispatchQueue.main.async { MainActor.assumeIsolated { line(s) } } }
            }
            p.waitUntilExit(); g.wait()
            let ok = p.terminationStatus == 0, said = String(decoding: ok ? all : bad, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
            DispatchQueue.main.async { MainActor.assumeIsolated { done(ok, said) } }
        }
        return p
    }

    func timelineOp(_ op: String, _ m: [String: Any]) {
        let id = m["id"] as? String ?? ""
        func say(_ x: [String: Any]) { event(x.merging(["kind": "timeline", "id": id]) { a, _ in a }) }
        guard let video = studioVideo(m["path"], root: m["root"]) else { say(["type": "error", "text": "That video isn't in your editing folder any more."]); return }
        let saved = beside(video, "timeline.json"), draft = beside(video, "draft.json")
        // What the page sends back: checked by the ugc-editor before anything uses it.
        func json() -> Data? { (m["t"] as? [String: Any]).flatMap { try? JSONSerialization.data(withJSONObject: $0, options: [.prettyPrinted, .withoutEscapingSlashes]) } }
        switch op {
        case "tlHas":
            let t = (try? Data(contentsOf: saved)).flatMap { (try? JSONSerialization.jsonObject(with: $0)) as? [String: Any] }
            say(["type": "has", "files": Tools.versions(video), "texts": t?["texts"] as? [[String: Any]] ?? []])
        case "tlHooks":   // the same video once per hook: only one text differs
            guard studio.exports[id] == nil, let hooks = m["hooks"] as? [String], (1...5).contains(hooks.count), let which = m["text"] as? String,
                  let t = (try? Data(contentsOf: saved)).flatMap({ (try? JSONSerialization.jsonObject(with: $0)) as? [String: Any] }),
                  let texts = t["texts"] as? [[String: Any]], let k = texts.firstIndex(where: { $0["id"] as? String == which }) else { say(["type": "hook", "n": 0, "text": "This video's pieces changed. Close this and try again."]); say(["type": "hook", "done": true]); return }
            studio.stopped.remove(id); hookNext(id, video, t, texts, k, hooks, 0)
        case "tlOpen":
            let fresh = m["fresh"] as? Bool == true
            if fresh { try? FM.removeItem(at: draft) }   // "Start over": only ever your unsaved changes
            let from = FM.fileExists(atPath: draft.path) ? draft : saved
            guard FM.fileExists(atPath: from.path) else { say(["type": "none"]); return }
            tlPrep(id, from, draft: from == draft)
        case "tlPrep", "tlSave":
            guard let d = json(), d.count < 4_000_000 else { return }
            do { try d.write(to: draft, options: .atomic) } catch { say(["type": "error", "text": "Couldn't save your changes: \(error.localizedDescription)"]); return }
            if op == "tlPrep" { tlPrep(id, draft, draft: true) }
        case "tlPick":
            let song = m["what"] as? String == "song", p = NSOpenPanel()
            p.allowedContentTypes = song ? [.audio, .mpeg4Movie] : [.movie, .mpeg4Movie, .quickTimeMovie]; p.prompt = "Add"
            p.message = song ? "Pick the song or sound for this video." : "Pick a clip to add to this video."
            guard let w = window() else { return }
            p.beginSheetModal(for: w) { r in if r == .OK, let u = p.url { say(["type": "picked", "what": song ? "song" : "clip", "path": u.path, "name": u.deletingPathExtension().lastPathComponent]) } }
        case "tlExport":
            guard studio.exports[id] == nil, let d = json() else { return }
            do { try d.write(to: draft, options: .atomic) } catch { say(["type": "failed", "text": "Couldn't save your changes: \(error.localizedDescription)"]); return }
            let out = Tools.nextVersion(video, today: stamp("yyyy-MM-dd"))
            studio.exports[id] = ugc(["render", draft.path, out.path, "--progress"], line: { s in
                if s.hasPrefix("progress "), let f = Double(s.dropFirst(9)) { say(["type": "progress", "at": f]) }
            }, done: { [weak self] ok, text in
                let stopped = self?.studio.stopped.remove(id) != nil
                self?.studio.exports[id] = nil
                if ok, FM.fileExists(atPath: out.path) { try? FM.removeItem(at: draft); say(["type": "exported", "path": out.path]) }
                else { say(["type": "failed", "stopped": stopped, "text": String(text.split(separator: "\n").last ?? "It couldn't be exported.").prefix(300).description]) }
            })
        case "tlStop": studio.stopped.insert(id); studio.exports[id]?.terminate()
        default: break
        }
    }

    // my_video_v16.mp4 -> my_video_v16_hookA.mp4, the next letter that's free.
    static func hookName(_ video: URL) -> URL? {
        let base = video.deletingPathExtension().lastPathComponent.replacingOccurrences(of: "_hook[A-Z]$", with: "", options: .regularExpression), dir = video.deletingLastPathComponent()
        return "ABCDEFGHIJKLMNOPQRSTUVWXYZ".map { dir.appendingPathComponent("\(base)_hook\($0).mp4") }.first { !FM.fileExists(atPath: $0.path) }
    }
    private func hookNext(_ id: String, _ video: URL, _ t: [String: Any], _ texts: [[String: Any]], _ k: Int, _ hooks: [String], _ n: Int) {
        func say(_ x: [String: Any]) { event(x.merging(["kind": "timeline", "type": "hook", "id": id, "n": n]) { a, _ in a }) }
        guard n < hooks.count, studio.stopped.remove(id) == nil, let out = Tools.hookName(video) else { say(["done": true]); return }
        var t2 = t, list = texts; list[k]["text"] = String(hooks[n].prefix(400)); t2["texts"] = list; t2["hook"] = hooks[n].replacingOccurrences(of: "\n", with: " ")
        let tmp = video.deletingLastPathComponent().appendingPathComponent(".\(out.deletingPathExtension().lastPathComponent).pieces.json")   // beside the video: its paths start there
        guard let d = try? JSONSerialization.data(withJSONObject: t2), (try? d.write(to: tmp, options: .atomic)) != nil else { say(["text": "Couldn't write to the video's folder."]); say(["done": true]); return }
        say(["progress": 0])
        studio.exports[id] = ugc(["render", tmp.path, out.path, "--progress"], line: { s in
            if s.hasPrefix("progress "), let f = Double(s.dropFirst(9)) { say(["progress": f]) }
        }, done: { [weak self] ok, text in
            try? FM.removeItem(at: tmp)
            guard let self else { return }
            self.studio.exports[id] = nil
            if ok, FM.fileExists(atPath: out.path) { say(["path": out.path]) }
            else if !self.studio.stopped.contains(id) { say(["text": String(text.split(separator: "\n").last ?? "It couldn't be made.").prefix(240).description]) }
            self.hookNext(id, video, t, texts, k, hooks, n + 1)
        })
    }

    // Light copies of the clips and the song, made once, then the timeline with where to play them from.
    private func tlPrep(_ id: String, _ file: URL, draft: Bool) {
        func say(_ x: [String: Any]) { event(x.merging(["kind": "timeline", "id": id]) { a, _ in a }) }
        _ = ugc(["prep", file.path], done: { [weak self] ok, text in
            guard let self else { return }
            guard ok, let o = (try? JSONSerialization.jsonObject(with: Data((text.split(separator: "\n").last ?? "").utf8))) as? [String: Any], let t = o["timeline"] as? [String: Any] else {
                say(["type": "error", "text": String(text.split(separator: "\n").last ?? "This video's pieces couldn't be opened.").prefix(300).description]); return
            }
            @MainActor func link(_ x: Any?, _ keys: [String]) -> [String: Any]? {
                guard var d = x as? [String: Any] else { return nil }
                for k in keys { if let p = d[k] as? String { d[k] = self.media.offer(URL(fileURLWithPath: p)) } }
                return d
            }
            var e: [String: Any] = ["type": "open", "t": t, "draft": draft, "sources": (o["sources"] as? [String: Any] ?? [:]).compactMapValues { x in link(x, ["video", "strip"]) }]
            e["music"] = link(o["music"], ["audio"])
            e["fixed"] = o["fixed"] as? [String] ?? []
            let font = URL(fileURLWithPath: expand("~/.claude/skills/ugc-editor/assets/fonts/TikTokSans-Variable.ttf"))
            if FM.fileExists(atPath: font.path) { e["font"] = self.media.offer(font) }
            say(e)
        })
    }
}
