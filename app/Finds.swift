// Hooks and sounds to try, from the ugc-editor on this Mac. Both are free and need no account:
//   sounds: TikTok's charts, as `ugc audio trending` last saved them (~/.ugc-editor/audio/library.json)
//   hooks:  the openings of videos that beat their creator's usual views, from creators you pick (`ugc hooks`)
import Foundation

extension Tools {
    // {what: "sounds", refresh} or {what: "hooks", cid, niche, accounts, scan}
    func finds(_ m: [String: Any]) {
        if m["what"] as? String == "sounds" { sounds(refresh: m["refresh"] as? Bool == true) } else { hookFinds(m) }
    }

    private func sounds(refresh: Bool) {
        func say(_ error: String = "") {
            let f = URL(fileURLWithPath: expand("~/.ugc-editor/audio/library.json"))
            let o = (try? Data(contentsOf: f)).flatMap { (try? JSONSerialization.jsonObject(with: $0)) as? [String: Any] }
            let list = (o?["tracks"] as? [[String: Any]] ?? []).filter { $0["own"] as? Bool != true && $0["trending"] as? Bool == true && $0["tiktok"] as? Bool == true && ["rising", "new"].contains($0["momentum"] as? String ?? "") }
                .map { t -> [String: Any] in
                    ["title": t["title"] as? String ?? "", "artist": t["artist"] as? String ?? "", "genre": t["genre"] as? String ?? "", "is": t["momentum"] as? String ?? "", "rank": t["rank"] as? Int ?? 999,
                     "charts": Set(t["countries"] as? [String] ?? []).count, "used": t["used"] as? [[String: Any]] ?? []]
                }
            event(["kind": "finds", "what": "sounds", "at": o?["refreshed"] as? String ?? "", "list": Array(list.prefix(80)), "error": error])
        }
        guard refresh else { say(); return }
        guard studio.exports["finds:sounds"] == nil else { return }
        studio.exports["finds:sounds"] = ugc(["trending", "--no-download"], tool: "audio", done: { [weak self] ok, text in
            self?.studio.exports["finds:sounds"] = nil
            say(ok ? "" : String((text.split(separator: "\n").last ?? "The charts couldn't be read.").prefix(200)))
        })
    }

    private func hookFinds(_ m: [String: Any]) {
        guard let cid = m["cid"] as? String, let niche = m["niche"] as? String, niche.range(of: "^[a-z0-9]{1,40}$", options: .regularExpression) != nil else { return }
        let key = "finds:hooks"
        func say(_ x: [String: Any]) { event(x.merging(["kind": "finds", "what": "hooks", "cid": cid]) { a, _ in a }) }
        func list(_ skipped: [String], _ error: String = "") {
            _ = ugc(["suggest", niche], tool: "hooks", done: { ok, text in
                let o = (try? JSONSerialization.jsonObject(with: Data(text.utf8))) as? [String: Any]
                say(["type": "list", "list": o?["proven_hooks"] as? [[String: Any]] ?? [], "skipped": skipped, "error": error.isEmpty && !ok ? String(text.suffix(200)) : error])
            })
        }
        guard m["scan"] as? Bool == true else { list([]); return }
        let who = (m["accounts"] as? [String] ?? []).filter { $0.range(of: "^(tiktok|instagram):@[A-Za-z0-9_.]{1,40}$", options: .regularExpression) != nil }.prefix(8)
        guard !who.isEmpty else { return }
        guard studio.exports[key] == nil else { say(["type": "list", "list": [], "error": "It's still looking at another campaign's creators. Try again in a few minutes."]); return }
        var skipped: [String] = []
        studio.exports[key] = ugc(["scan", niche] + who + ["-n", "30", "--top", "5"], tool: "hooks", line: { s in
            guard let r = s.range(of: "^(tiktok|instagram) @[A-Za-z0-9_.]+", options: .regularExpression) else { return }
            let name = String(s[r].split(separator: " ")[1])
            if s.contains("skipped") { skipped.append(name) } else if s.contains("median") { say(["type": "at", "who": name]) }
        }, done: { [weak self] ok, text in
            guard let self else { return }
            let stopped = self.studio.stopped.remove(key) != nil
            self.studio.exports[key] = nil
            list(skipped, ok || stopped ? "" : String((text.split(separator: "\n").last ?? "Their videos couldn't be read.").prefix(200)))
        })
    }
    func findsStop() { studio.stopped.insert("finds:hooks"); studio.exports["finds:hooks"]?.terminate() }
}
