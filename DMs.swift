// The DMs page (Results, Automations, People, Activity). The page itself is in index.html; the server that
// answers comments day and night stays where it is, and this only asks it for numbers and saves your settings.
// Only the requests listed here can be made, and the server's password or session value never reaches the page.
import Foundation

extension Tools {
    // {op: "dmRead", what, account, key, days?, q?, limit?}: `key` comes back untouched, so the page knows which question this answers.
    func dmRead(_ m: [String: Any]) {
        guard let what = m["what"] as? String, let path = Tools.dmReadPath(what, m) else { return }
        dmJSON(m, method: "GET", path: path, body: nil) { [weak self] data, err, _ in
            var e: [String: Any] = ["kind": "dmGot", "what": what, "account": m["account"] as? String ?? "", "key": m["key"] as? String ?? "", "from": m["url"] as? String ?? ""]
            e["data"] = data; e["error"] = err
            self?.event(e)
        }
    }
    static func dmReadPath(_ what: String, _ m: [String: Any]) -> String? {
        if what == "accounts" { return "/api/accounts" }
        guard ["stats", "config", "media", "ab"].contains(what), let id = dmAccount(m) else { return nil }
        var path = "/api/\(what)?account=\(id)"
        let n = { (k: String, most: Int) in min(most, max(1, (m[k] as? NSNumber)?.intValue ?? 1)) }
        if what == "stats" { path += "&days=\(n("days", 30))" }
        return path
    }
    private static func dmAccount(_ m: [String: Any]) -> String? {
        guard let id = m["account"] as? String, (1...40).contains(id.count), id.allSatisfy({ $0.isASCII && $0.isNumber }) else { return nil }
        return id
    }

    // {op: "dmSave", account, json}: one account's automations. The server checks them and answers with what it kept.
    func dmSave(_ m: [String: Any]) {
        guard let id = Tools.dmAccount(m), let json = m["json"] as? String, json.utf8.count < 400_000 else { return }
        let body = Data(json.utf8)
        guard (try? JSONSerialization.jsonObject(with: body)) is [String: Any] else { return }
        dmJSON(m, method: "PUT", path: "/api/config?account=\(id)", body: body) { [weak self] data, err, _ in
            var e: [String: Any] = ["kind": "dmSaved", "account": id, "from": m["url"] as? String ?? ""]
            e["data"] = data; e["error"] = err
            self?.event(e)
        }
    }

    // {op: "dmToken", token, igId}: adds an Instagram account with a token pasted from Meta. It's sent on once and not kept here.
    func dmToken(_ m: [String: Any]) {
        guard let token = m["token"] as? String, let body = try? JSONSerialization.data(withJSONObject: ["token": token, "igId": m["igId"] as? String ?? ""]) else { return }
        dmJSON(m, method: "POST", path: "/api/accounts", body: body) { [weak self] data, err, raw in
            let d = data as? [String: Any]
            var e: [String: Any] = ["kind": "dmTokened", "account": d?["ig_id"] as? String ?? "", "name": d?["username"] as? String ?? "", "needId": raw?["needId"] as? Bool ?? false]
            e["error"] = err
            self?.event(e)
        }
    }

    // Like dmCall, for answers that can be lists, and with the server's own words when it says no.
    // done(answer, what went wrong, the server's refusal)
    private func dmJSON(_ m: [String: Any], method: String, path: String, body: Data?, _ done: @escaping @MainActor (Any?, String?, [String: Any]?) -> Void) {
        guard var req = dmRequest(m, method: method, path: path) else { done(nil, "Connect your server again in Settings, under DMs.", nil); return }
        if let body { req.httpBody = body; req.setValue("application/json", forHTTPHeaderField: "Content-Type") }
        dmSession.dataTask(with: req) { data, resp, error in
            let code = (resp as? HTTPURLResponse)?.statusCode ?? 0
            let got = data.flatMap { try? JSONSerialization.jsonObject(with: $0) }
            var err: String?
            let refusal = (200..<300).contains(code) ? nil : got as? [String: Any]
            if let error { err = error.localizedDescription }
            else if code == 401 { err = "Your server's password has changed. Connect it again in Settings, under DMs." }
            else if let list = refusal?["errors"] as? [String], !list.isEmpty { err = String(list.joined(separator: ". ").prefix(600)) }
            else if let said = refusal?["error"] as? String { err = String(said.prefix(300)) }
            else if !(200..<300).contains(code) { err = "Your server answered with an error (\(code))." }
            else if got == nil { err = "Your server's answer couldn't be read." }
            DispatchQueue.main.async { MainActor.assumeIsolated { done(err == nil ? got : nil, err, refusal) } }
        }.resume()
    }
}
