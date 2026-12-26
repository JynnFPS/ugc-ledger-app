// What a finished video has in common with the ones already posted, and whether its opening is easy to follow.
//
// Everything is measured from the files on this Mac: small pictures of the frames (the same shot matches even with
// other words on it, or mirrored), the sound, and the pieces saved beside the video. Nothing is sent anywhere, and
// nothing is changed. What the numbers mean is decided in the page (checkSays).
import Accelerate
import AVFoundation
import Cocoa

struct VideoPrint {
    var secs = 0.0
    var shots: [[UInt64]] = []      // four a second: 256 bits each, brighter or darker than the spot beside it
    var flipped: [[UInt64]] = []    // the same, mirrored
    var sound: [Float] = []         // the first 40 seconds, 8,000 a second, evened out
    var texts: [[String: Any]] = []
    var cuts: [Int] = []            // frames, 30 a second
    var pieces = false
}

private let RATE = 8000.0

// A frame as w x h greys, 0 to 255.
private func greys(_ img: CGImage, _ w: Int, _ h: Int) -> [UInt8] {
    var px = [UInt8](repeating: 0, count: w * h)
    px.withUnsafeMutableBytes { b in
        guard let c = CGContext(data: b.baseAddress, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w, space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGImageAlphaInfo.none.rawValue) else { return }
        c.interpolationQuality = .high; c.draw(img, in: CGRect(x: 0, y: 0, width: w, height: h))
    }
    return px
}
private func bits(_ g: [UInt8], mirrored: Bool) -> [UInt64] {
    var out = [UInt64](repeating: 0, count: 4)
    for y in 0..<16 { for x in 0..<16 {
        let a = mirrored ? g[y * 17 + 16 - x] : g[y * 17 + x], b = mirrored ? g[y * 17 + 15 - x] : g[y * 17 + x + 1]
        if b > a { let i = y * 16 + x; out[i / 64] |= 1 << UInt64(i % 64) }
    } }
    return out
}
private func apart(_ a: [UInt64], _ b: [UInt64]) -> Int { var n = 0; for i in 0..<4 { n += (a[i] ^ b[i]).nonzeroBitCount }; return n }

private func maker(_ u: URL, _ size: CGFloat) -> AVAssetImageGenerator {
    let g = AVAssetImageGenerator(asset: AVURLAsset(url: u))
    g.appliesPreferredTrackTransform = true; g.maximumSize = CGSize(width: size, height: size * 2)
    g.requestedTimeToleranceBefore = CMTime(value: 1, timescale: 30); g.requestedTimeToleranceAfter = CMTime(value: 1, timescale: 30)
    return g
}
private func still(_ g: AVAssetImageGenerator, _ t: Double) async -> CGImage? { try? await g.image(at: CMTime(seconds: t, preferredTimescale: 600)).image }

private func heard(_ u: URL) async -> [Float] {
    let asset = AVURLAsset(url: u)
    guard let track = try? await asset.loadTracks(withMediaType: .audio).first, let r = try? AVAssetReader(asset: asset) else { return [] }
    let o = AVAssetReaderTrackOutput(track: track, outputSettings: [AVFormatIDKey: kAudioFormatLinearPCM, AVSampleRateKey: RATE, AVNumberOfChannelsKey: 1, AVLinearPCMBitDepthKey: 32, AVLinearPCMIsFloatKey: true, AVLinearPCMIsBigEndianKey: false, AVLinearPCMIsNonInterleaved: false])
    guard r.canAdd(o) else { return [] }
    r.add(o); r.timeRange = CMTimeRange(start: .zero, duration: CMTime(seconds: 40, preferredTimescale: 600))
    guard r.startReading() else { return [] }
    var out: [Float] = []
    while let s = o.copyNextSampleBuffer() {
        guard let b = CMSampleBufferGetDataBuffer(s) else { continue }
        let n = CMBlockBufferGetDataLength(b) / 4; var part = [Float](repeating: 0, count: n)
        CMBlockBufferCopyDataBytes(b, atOffset: 0, dataLength: n * 4, destination: &part); out += part
    }
    var rms: Float = 0; vDSP_rmsqv(out, 1, &rms, vDSP_Length(out.count))
    return rms > 0.0005 ? vDSP.divide(out, rms) : []   // silent: nothing to compare
}

// How much of the shorter sound is in the other one, wherever it starts: 1 is the same recording.
func soundMatch(_ a: [Float], _ b: [Float]) -> Double {
    let short = min(a.count, b.count); guard short > Int(RATE) else { return 0 }
    var log2n = vDSP_Length(1); while (1 << log2n) < a.count + b.count { log2n += 1 }
    let n = 1 << Int(log2n), half = n / 2
    guard let fft = vDSP_create_fftsetup(log2n, FFTRadix(kFFTRadix2)) else { return 0 }
    defer { vDSP_destroy_fftsetup(fft) }
    var ar = a + [Float](repeating: 0, count: n - a.count), ai = [Float](repeating: 0, count: n)
    var br = b + [Float](repeating: 0, count: n - b.count), bi = [Float](repeating: 0, count: n)
    _ = half
    return ar.withUnsafeMutableBufferPointer { arp in ai.withUnsafeMutableBufferPointer { aip in br.withUnsafeMutableBufferPointer { brp in bi.withUnsafeMutableBufferPointer { bip in
        var x = DSPSplitComplex(realp: arp.baseAddress!, imagp: aip.baseAddress!), y = DSPSplitComplex(realp: brp.baseAddress!, imagp: bip.baseAddress!)
        vDSP_fft_zip(fft, &x, 1, log2n, FFTDirection(FFT_FORWARD)); vDSP_fft_zip(fft, &y, 1, log2n, FFTDirection(FFT_FORWARD))
        vDSP_zvmul(&x, 1, &y, 1, &x, 1, vDSP_Length(n), -1)   // conj(x) * y
        vDSP_fft_zip(fft, &x, 1, log2n, FFTDirection(FFT_INVERSE))
        var top: Float = 0; vDSP_maxmgv(x.realp, 1, &top, vDSP_Length(n))
        return min(1, Double(top) / Double(n) / Double(short))
    } } } }
}

// The share of one video's frames that are in the other one.
func sameShots(_ a: VideoPrint, _ b: VideoPrint) -> Double {
    guard !a.shots.isEmpty, !b.shots.isEmpty else { return 0 }
    let near = 30   // of 256
    func share(_ x: [[UInt64]]) -> Double { Double(x.filter { f in b.shots.contains { apart(f, $0) <= near } }.count) / Double(x.count) }
    return max(share(a.shots), share(a.flipped))
}

private func piecesOf(_ u: URL) -> [String: Any]? {
    (try? Data(contentsOf: u.deletingPathExtension().appendingPathExtension("timeline.json"))).flatMap { (try? JSONSerialization.jsonObject(with: $0)) as? [String: Any] }
}
private func number(_ v: Any?) -> Double { (v as? NSNumber)?.doubleValue ?? 0 }

func videoPrint(_ u: URL) async -> VideoPrint? {
    var v = VideoPrint()
    v.secs = (try? await AVURLAsset(url: u).load(.duration).seconds) ?? 0
    guard v.secs.isFinite, v.secs > 0.5 else { return nil }
    let g = maker(u, 120), step = max(0.25, v.secs / 160)
    var t = 0.05
    while t < v.secs {
        if let img = await still(g, t) {
            let a = greys(img, 17, 16), lo = a.min() ?? 0, hi = a.max() ?? 0
            if hi - lo > 40 { v.shots.append(bits(a, mirrored: false)); v.flipped.append(bits(a, mirrored: true)) }   // a plain screen says nothing
        }
        t += step
    }
    v.sound = await heard(u)
    if let p = piecesOf(u) {
        v.pieces = true; v.texts = p["texts"] as? [[String: Any]] ?? []
        var at = 0; for s in p["shots"] as? [[String: Any]] ?? [] { at += Int(number(s["frames"])); v.cuts.append(at) }
        if !v.cuts.isEmpty { v.cuts.removeLast() }
    }
    return v
}

private func words(_ t: Any?) -> String { String((t as? String ?? "").lowercased().unicodeScalars.filter { CharacterSet.alphanumerics.contains($0) }) }
func sameWords(_ a: VideoPrint, _ b: VideoPrint) -> Double {   // what's on screen after the hook
    func later(_ v: VideoPrint) -> [String] { v.texts.filter { number($0["start"]) > 15 }.map { words($0["text"]) }.filter { $0.count > 2 } }
    let x = later(a), y = Set(later(b)); return x.count < 2 || y.isEmpty ? 0 : Double(x.filter { y.contains($0) }.count) / Double(x.count)
}
func sameCuts(_ a: VideoPrint, _ b: VideoPrint) -> Double {
    a.cuts.count < 2 || b.cuts.count < 2 ? 0 : Double(a.cuts.filter { c in b.cuts.contains { abs($0 - c) <= 4 } }.count) / Double(max(a.cuts.count, b.cuts.count))
}

// White words on a background nearly as bright: the lines of each text that are hard to read, and when.
// Text with its own outline is left alone. The background is the middle brightness of the box the line sits in.
func faintText(_ u: URL, _ v: VideoPrint) async -> [[String: Any]] {
    let g = maker(u, 270); var out: [[String: Any]] = []
    for x in v.texts.prefix(40) where (x["outline"] as? Bool) != true {
        let a = number(x["start"]) / 30, z = min(v.secs, number(x["end"]) / 30), size = number(x["size"]), lines = (x["text"] as? String ?? "").components(separatedBy: "\n")
        guard z > a, size > 0 else { continue }
        var bad: [Int: Int] = [:], seen = 0
        for k in [0.2, 0.5, 0.8] {
            guard let img = await still(g, a + (z - a) * k) else { continue }
            seen += 1; let w = 270, h = 480, px = greys(img, w, h), f = Double(w) / 1080
            for (i, line) in lines.enumerated() where line.contains(where: { $0.isLetter }) {
                let cy = (number(x["y"]) + (Double(i) - Double(lines.count - 1) / 2) * size * 1.12) * f, half = Double(line.count) * size * 0.27 * f, cx = number(x["x"]) * f
                let x0 = max(0, Int(cx - half)), x1 = min(w - 1, Int(cx + half)), y0 = max(0, Int(cy - size * 0.55 * f)), y1 = min(h - 1, Int(cy + size * 0.55 * f))
                guard x1 > x0, y1 > y0 else { continue }
                var box: [UInt8] = []; for y in y0...y1 { box += px[(y * w + x0)...(y * w + x1)] }
                box.sort()
                let mid = Double(box[box.count * 2 / 5]) / 255, lum = mid <= 0.04045 ? mid / 12.92 : pow((mid + 0.055) / 1.055, 2.4)
                if 1.05 / (lum + 0.05) < 2 { bad[i, default: 0] += 1 }
            }
        }
        let weak = bad.filter { $0.value * 2 > seen }.keys.sorted()
        if !weak.isEmpty { out.append(["text": weak.map { lines[$0] }.joined(separator: " "), "at": (a * 10).rounded() / 10]) }
    }
    return out
}

// Seconds until the picture looks clearly different from its first frame, up to 3.
func firstMove(_ u: URL, _ secs: Double) async -> Double {
    let g = maker(u, 120); guard let f0 = await still(g, 0) else { return 0 }
    let a = greys(f0, 27, 48)
    for i in 1...15 {
        let t = Double(i) / 5; if t >= secs { break }
        guard let img = await still(g, t) else { continue }
        let b = greys(img, 27, 48); var d = 0; for k in 0..<a.count { d += abs(Int(a[k]) - Int(b[k])) }
        if Double(d) / Double(a.count) > 5 { return t }
    }
    return 3
}

actor Prints {   // kept while the app is open, so checking the next video only looks at what's new
    static let shared = Prints()
    private var known: [String: VideoPrint] = [:]
    func of(_ u: URL) async -> VideoPrint? {
        let a = try? FM.attributesOfItem(atPath: u.path), key = "\(u.path)|\(a?[.size] ?? 0)|\((a?[.modificationDate] as? Date)?.timeIntervalSince1970 ?? 0)"
        if let v = known[key] { return v }
        let v = await videoPrint(u); if let v { known[key] = v }
        return v
    }
}

func checkVideo(_ u: URL, _ past: [(String, URL)]) async -> [String: Any]? {
    guard let v = await Prints.shared.of(u) else { return nil }
    var list: [[String: Any]] = []
    for (k, p) in past {
        guard let o = await Prints.shared.of(p) else { continue }
        list.append(["k": k, "footage": sameShots(v, o), "sound": soundMatch(v.sound, o.sound), "words": sameWords(v, o), "cuts": sameCuts(v, o), "secs": o.secs])
    }
    let first = v.texts.map { number($0["start"]) / 30 }.min()
    var out: [String: Any] = ["secs": v.secs, "pieces": v.pieces, "moves": await firstMove(u, v.secs), "faint": await faintText(u, v), "past": list, "silent": v.sound.isEmpty]
    if let first { out["firstText"] = first }
    return out
}

extension Tools {
    // {id, path, root, past: [{k, path}]}
    func studioCheck(_ m: [String: Any]) {
        let id = m["id"] as? String ?? "", root = m["root"]
        guard let u = studioVideo(m["path"], root: root) else { event(["kind": "studio", "id": id, "type": "check", "path": m["path"] as? String ?? "", "text": "That video isn't in your editing folder any more."]); return }
        let past = (m["past"] as? [[String: Any]] ?? []).prefix(12).compactMap { x -> (String, URL)? in
            guard let k = x["k"] as? String, let p = studioVideo(x["path"], root: root), p != u else { return nil }
            return (k, p)
        }
        let asked = m["path"] as? String ?? ""
        Task.detached(priority: .utility) { [weak self] in
            let r = await checkVideo(u, past), data = r.flatMap { try? JSONSerialization.data(withJSONObject: $0) }
            await MainActor.run { [weak self] in
                let o = data.flatMap { (try? JSONSerialization.jsonObject(with: $0)) as? [String: Any] }
                self?.event(["kind": "studio", "id": id, "type": "check", "path": asked].merging(o.map { ["data": $0] } ?? ["text": "Couldn't read that video."]) { a, _ in a })
            }
        }
    }
}
