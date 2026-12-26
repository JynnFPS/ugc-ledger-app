// What a raw clip shows on screens, read before it's edited: the same demo filmed again has the same words on it,
// even when the take, the light and the angle are new.
//
// macOS reads the words (Vision), on this Mac. Nothing is sent anywhere. What it read is kept in screens.json, so
// each clip is only read once. What a match means is decided in the page (rawSays).
import AVFoundation
import Cocoa
import Vision

struct ScreenLine: Codable { var t: String; var n: Int; var from: Double; var to: Double }
struct ScreenText: Codable { var step: Double; var lines: [ScreenLine]; var at: Double }

private func plainLine(_ t: String) -> String { String(t.lowercased().unicodeScalars.filter { CharacterSet.alphanumerics.contains($0) }) }
private func fileKey(_ u: URL) -> String {
    let a = try? FM.attributesOfItem(atPath: u.path)
    return "\(u.lastPathComponent)|\(a?[.size] ?? 0)|\(Int((a?[.modificationDate] as? Date)?.timeIntervalSince1970 ?? 0))"
}

// The sentences on screen, with how long each stayed: three words or more, so buttons and menus drop out.
func readScreens(_ u: URL) async -> ScreenText? {
    let asset = AVURLAsset(url: u), secs = (try? await asset.load(.duration).seconds) ?? 0
    guard secs.isFinite, secs > 0.5 else { return nil }
    let g = AVAssetImageGenerator(asset: asset); g.appliesPreferredTrackTransform = true; g.maximumSize = CGSize(width: 1080, height: 1920)
    g.requestedTimeToleranceBefore = CMTime(value: 1, timescale: 4); g.requestedTimeToleranceAfter = CMTime(value: 1, timescale: 4)
    let step = max(0.75, secs / 40); var seen: [String: ScreenLine] = [:], t = 0.3, looked = 0
    while t < secs {
        if let img = try? await g.image(at: CMTime(seconds: t, preferredTimescale: 600)).image {
            looked += 1
            let r = VNRecognizeTextRequest(); r.recognitionLevel = .accurate; r.usesLanguageCorrection = true; r.minimumTextHeight = 0.006
            try? VNImageRequestHandler(cgImage: img).perform([r])
            var here = Set<String>()
            for o in r.results ?? [] {
                guard let c = o.topCandidates(1).first, c.confidence >= 0.5 else { continue }
                let s = c.string.trimmingCharacters(in: CharacterSet.alphanumerics.inverted.subtracting(CharacterSet(charactersIn: "?!."))), k = plainLine(s)
                guard k.count >= 12, s.split(separator: " ").filter({ $0.contains(where: \.isLetter) }).count >= 3, here.insert(k).inserted else { continue }
                if var l = seen[k] { l.n += 1; l.to = t; seen[k] = l } else { seen[k] = ScreenLine(t: String(s.prefix(120)), n: 1, from: t, to: t) }
            }
        }
        t += step
    }
    return looked == 0 ? nil : ScreenText(step: step, lines: seen.values.filter { $0.n >= 2 }.sorted { $0.n > $1.n }.prefix(40).map { $0 }, at: Date().timeIntervalSince1970)
}

actor Screens {
    static let shared = Screens()
    private var known: [String: ScreenText]?
    private var going: [String: Task<ScreenText?, Never>] = [:]
    private var file: URL { SUPPORT.appendingPathComponent("screens.json") }
    func of(_ u: URL) async -> ScreenText? {
        if known == nil { known = (try? Data(contentsOf: file)).flatMap { try? JSONDecoder().decode([String: ScreenText].self, from: $0) } ?? [:] }
        let k = fileKey(u)
        if let x = known?[k] { return x }
        if let t = going[k] { return await t.value }
        let t = Task.detached(priority: .utility) { await readScreens(u) }
        going[k] = t; let x = await t.value; going[k] = nil
        if let x {
            known?[k] = x
            if let all = known, all.count > 120 { known = Dictionary(uniqueKeysWithValues: all.sorted { $0.value.at > $1.value.at }.prefix(100).map { ($0.key, $0.value) }) }
            if let d = try? JSONEncoder().encode(known) { try? d.write(to: file, options: .atomic) }
        }
        return x
    }
}

// Each sentence in the new clip, with the earlier ones it was also in.
func compareScreens(_ u: URL, _ past: [(String, URL)]) async -> [String: Any]? {
    // Read side by side, three at a time, so a first look at several clips doesn't take minutes or the whole Mac.
    await withTaskGroup(of: Void.self) { g in
        for (i, x) in ([u] + past.map(\.1)).enumerated() { if i >= 3 { await g.next() }; g.addTask { _ = await Screens.shared.of(x) } }
    }
    guard let v = await Screens.shared.of(u) else { return nil }
    let size = (try? FM.attributesOfItem(atPath: u.path))?[.size] as? Int ?? 0
    var had: [String: [String]] = [:], n = 0, same: [String] = []
    for (k, p) in past {
        if size > 0, p.pathExtension == u.pathExtension, (try? FM.attributesOfItem(atPath: p.path))?[.size] as? Int == size, FM.contentsEqual(atPath: p.path, andPath: u.path) { same.append(k) }
        guard let o = await Screens.shared.of(p) else { continue }
        n += 1; let theirs = Set(o.lines.map { plainLine($0.t) })
        for l in v.lines where theirs.contains(plainLine(l.t)) { had[l.t, default: []].append(k) }
    }
    return ["n": n, "same": same, "lines": v.lines.compactMap { l -> [String: Any]? in had[l.t].map { ["t": l.t, "secs": Double(l.n) * v.step, "from": l.from, "to": l.to, "in": $0] } }]
}

extension Tools {
    // {id, path, root, past: [{k, raw, out}]}: each earlier video by its raw clip, or its finished file if that's gone
    func studioScreen(_ m: [String: Any]) {
        let id = m["id"] as? String ?? "", root = m["root"], asked = m["path"] as? String ?? ""
        guard let u = studioVideo(m["path"], root: root) else { event(["kind": "studio", "id": id, "type": "screen", "path": asked]); return }
        let past = (m["past"] as? [[String: Any]] ?? []).prefix(8).compactMap { x -> (String, URL)? in
            guard let k = x["k"] as? String, let p = studioVideo(x["raw"], root: root) ?? studioVideo(x["out"], root: root), p != u else { return nil }
            return (k, p)
        }
        Task.detached(priority: .utility) { [weak self] in
            let data = await compareScreens(u, past).flatMap { try? JSONSerialization.data(withJSONObject: $0) }
            await MainActor.run { [weak self] in
                let o = data.flatMap { (try? JSONSerialization.jsonObject(with: $0)) as? [String: Any] }
                self?.event(["kind": "studio", "id": id, "type": "screen", "path": asked].merging(o.map { ["data": $0] } ?? [:]) { a, _ in a })
            }
        }
    }
}
