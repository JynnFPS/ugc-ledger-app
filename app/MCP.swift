// `UGCLedger --mcp`: lets Claude read your ledger (never change it). Claude starts it and talks to it over
// stdin/stdout, one JSON message a line. It reads data.json fresh for every question.
import Foundation

enum LedgerMCP {
    static let tools: [[String: Any]] = [
        ["name": "ledger_campaigns", "description": "UGC campaigns: status, pay rules (base pay, per 1,000 views, bonuses by views), content rules, posts per day, posting times, and what's been paid.", "inputSchema": ["type": "object", "properties": [String: Any]()]],
        ["name": "ledger_videos", "description": "Posted videos with views, likes, comments, skipRate (percent who left in the first 3 seconds, lower is better), watchSecs (average seconds watched), campaign, platform, date and link. Newest first unless sorted by views.", "inputSchema": ["type": "object", "properties": [
            "campaign": ["type": "string", "description": "Only this campaign (part of its name)"], "days": ["type": "integer", "description": "Only videos posted in the last N days"],
            "sort": ["type": "string", "enum": ["newest", "views"]], "limit": ["type": "integer", "description": "Default 30, at most 200"]] as [String: Any]]],
        ["name": "ledger_studio", "description": "Videos being worked on (to edit, to grade, ready to post, scheduled) and what's planned in the calendar.", "inputSchema": ["type": "object", "properties": [String: Any]()]],
    ]

    static func pick(_ x: [String: Any], _ keys: [String]) -> [String: Any] {
        x.filter { k, v in keys.contains(k) && !(v is NSNull) && (v as? String) != "" && (v as? [Any])?.isEmpty != true }
    }
    static func call(_ name: String, _ a: [String: Any]) -> Any? {
        guard let d = try? Data(contentsOf: DATA_URL), let o = ledgerObject(d) else { return ["error": "The ledger is empty."] }
        func list(_ k: String) -> [[String: Any]] { o[k] as? [[String: Any]] ?? [] }
        let names = Dictionary(list("campaigns").map { ($0["id"] as? String ?? "", $0["name"] as? String ?? "") }, uniquingKeysWith: { x, _ in x })
        func named(_ x: [String: Any]) -> String { names[x["campaignId"] as? String ?? ""] ?? "" }
        func number(_ v: Any?) -> Double { (v as? NSNumber)?.doubleValue ?? Double(v as? String ?? "") ?? 0 }
        let f = DateFormatter(); f.locale = Locale(identifier: "en_US_POSIX"); f.dateFormat = "yyyy-MM-dd"
        switch name {
        case "ledger_campaigns":
            return ["monthlyGoal": (o["settings"] as? [String: Any])?["goal"] ?? 0, "campaigns": list("campaigns").map { c -> [String: Any] in
                var r = pick(c, ["name", "brand", "status", "start", "end", "base", "minViews", "cpm", "cap", "maxVideos", "flat", "tiers", "tierMode", "postsPerDay", "slotDays", "slotTimes", "payEvery", "payDay", "rules", "platforms"])
                r["paid"] = list("payments").filter { $0["campaignId"] as? String == c["id"] as? String }.reduce(0.0) { $0 + number($1["amount"]) }
                return r
            }] as [String: Any]
        case "ledger_videos":
            var v = list("posts")
            if let c = (a["campaign"] as? String)?.lowercased(), !c.isEmpty { v = v.filter { named($0).lowercased().contains(c) } }
            if let n = a["days"] as? Int, n > 0 { let from = f.string(from: Date().addingTimeInterval(-Double(n) * 86400)); v = v.filter { ($0["postedOn"] as? String ?? "") >= from } }
            if a["sort"] as? String == "views" { v.sort { number($0["views"]) > number($1["views"]) } } else { v.sort { ($0["postedOn"] as? String ?? "") > ($1["postedOn"] as? String ?? "") } }
            return ["total": v.count, "videos": v.prefix(max(1, min(200, a["limit"] as? Int ?? 30))).map { x -> [String: Any] in
                var r = pick(x, ["title", "platform", "postedOn", "views", "likes", "comments", "shares", "skipRate", "watchSecs", "trial", "url", "secs", "topic", "hook"]); r["campaign"] = named(x); return r
            }] as [String: Any]
        case "ledger_studio":
            return ["studio": list("studio").map { x -> [String: Any] in
                var r = pick(x, ["title", "caption", "when", "ok", "posted", "made", "trial", "stats"]); r["campaign"] = named(x)
                r["edited"] = (x["out"] as? String ?? "") != ""; r["score"] = (x["grade"] as? [String: Any])?["score"]; r["posting"] = (x["job"] as? [String: Any])?["status"]; return r
            }, "planned": list("plans").filter { ($0["postId"] as? String ?? "").isEmpty }.map { x -> [String: Any] in var r = pick(x, ["title", "date", "script"]); r["campaign"] = named(x); return r }] as [String: Any]
        default: return nil
        }
    }

    static func answer(_ line: String) -> [String: Any]? {
        guard let m = (try? JSONSerialization.jsonObject(with: Data(line.utf8))) as? [String: Any], let id = m["id"], !(id is NSNull) else { return nil }
        let p = m["params"] as? [String: Any] ?? [:]
        var out: [String: Any] = ["jsonrpc": "2.0", "id": id]
        switch m["method"] as? String {
        case "initialize": out["result"] = ["protocolVersion": p["protocolVersion"] as? String ?? "2025-06-18", "capabilities": ["tools": [String: Any]()], "serverInfo": ["name": "ugc-ledger", "version": Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String ?? "0"]] as [String: Any]
        case "ping": out["result"] = [String: Any]()
        case "tools/list": out["result"] = ["tools": tools]
        case "tools/call":
            if let r = call(p["name"] as? String ?? "", p["arguments"] as? [String: Any] ?? [:]), let d = try? JSONSerialization.data(withJSONObject: r, options: [.sortedKeys]) {
                out["result"] = ["content": [["type": "text", "text": String(data: d, encoding: .utf8) ?? ""]]]
            } else { out["error"] = ["code": -32602, "message": "No such tool"] as [String: Any] }
        default: out["error"] = ["code": -32601, "message": "Not supported"] as [String: Any]
        }
        return out
    }

    static func run() {
        while let line = readLine() {
            guard let a = answer(line), let d = try? JSONSerialization.data(withJSONObject: a) else { continue }
            FileHandle.standardOutput.write(d + Data("\n".utf8))
        }
    }
}
