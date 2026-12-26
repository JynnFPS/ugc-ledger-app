// Linked accounts: signs in to TikTok, Instagram and YouTube with your own developer apps, then fetches
// your recent videos with their views, likes, comments and shares. Each platform can have several accounts
// connected (one per brand account you post on); every video says which account it came from. The page
// decides which campaign and post each video belongs to; this file only signs in and fetches.
//
// App keys and sign-in tokens live in the macOS Keychain (service "com.jynn.ugcledger.social"), never
// in data.json and never in the page. Sign-in:
//   YouTube, TikTok: your browser, coming back to http://127.0.0.1:53682/callback/ (PKCE). Another app can
//                    be holding that port for a moment (it's in the range macOS hands out for connections),
//                    so 53683 and 53684 are tried next; TikTok needs all three registered.
//   Instagram:       a small sign-in window in the app; its redirect is caught there and never loaded
import Cocoa
import WebKit
import Network
import CryptoKit
import Security

enum Platform: String, CaseIterable { case tiktok, instagram, youtube }

let LOOPBACK_PORTS: [UInt16] = [53682, 53683, 53684]
func loopbackRedirect(_ port: UInt16) -> String { "http://127.0.0.1:\(port)/callback/" }
let LOOPBACK_REDIRECT = loopbackRedirect(LOOPBACK_PORTS[0])
let INSTAGRAM_REDIRECT = "https://localhost/ugcledger/instagram/"

struct SocialError: LocalizedError {
    let message: String
    var relink = false   // the sign-in itself has expired or was revoked
    init(_ message: String, relink: Bool = false) { self.message = message; self.relink = relink }
    var errorDescription: String? { message }
    // Too many calls for now: asking again another way would only make it worse.
    var limited: Bool { let m = message.lowercased(); return m.contains("limit reached") || m.contains("too many calls") }
}

struct AppKeys: Codable { var clientId: String; var clientSecret: String; var redirect: String? }
struct Tokens: Codable {
    var access: String
    var refresh: String?
    var expires: Date
    var issued: Date
    var userId: String?
    var name: String?
    var via: String?        // signed in through your Connect server (no keys on this Mac); TikTok renews there too
}

struct Video {
    var id: String, url: String, title: String, postedOn: String
    var views: Int?, likes: Int?, comments: Int?, shares: Int?
    var at: Int? = nil         // when it was posted, in seconds
    var skip: Double? = nil    // Reels: the percent of plays that left in the first 3 seconds
    var watch: Double? = nil   // Reels: seconds watched on average
    var thumb: String? = nil   // the cover picture's address; it stops working after a few days
    var json: [String: Any] {
        var d: [String: Any] = ["id": id, "url": url, "title": title, "postedOn": postedOn]
        if let views { d["views"] = views }
        if let likes { d["likes"] = likes }
        if let comments { d["comments"] = comments }
        if let shares { d["shares"] = shares }
        if let skip { d["skip"] = skip }
        if let watch { d["watch"] = watch }
        if let at { d["at"] = at }
        if let thumb { d["thumb"] = thumb }
        return d
    }
}

// MARK: - Keychain

enum Keychain {
    // UGC_LEDGER_TRY names a separate, empty set of accounts and data, for trying the app as a new person.
    static let service = "com.jynn.ugcledger.social" + (TRY_AS.map { ".try.\($0)" } ?? "")
    // macOS may put up its password box for each read after an update (the item is tied to the build that saved it),
    // so each item is read once and kept in memory while the app is open. After a Deny it isn't asked for again
    // until you connect something yourself or reopen the app.
    nonisolated(unsafe) private static var cache: [String: Data?] = [:]   // nil: looked, nothing saved
    nonisolated(unsafe) private(set) static var locked = Set<String>()    // saved, but macOS wouldn't hand it over
    private static let lock = NSRecursiveLock()
    static func askAgain() { lock.lock(); locked = []; lock.unlock() }
    static func read<T: Decodable>(_ type: T.Type, _ account: String) -> T? {
        lock.lock(); defer { lock.unlock() }
        if let kept = cache[account] { return kept.flatMap { try? JSONDecoder().decode(T.self, from: $0) } }
        if locked.contains(account) { return nil }
        let q: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service,
                                kSecAttrAccount as String: account, kSecReturnData as String: true, kSecMatchLimit as String: kSecMatchLimitOne]
        var out: AnyObject?
        let status = SecItemCopyMatching(q as CFDictionary, &out)
        if status == errSecItemNotFound { cache[account] = .some(nil); return nil }
        guard status == errSecSuccess, let data = out as? Data else { locked.insert(account); return nil }
        cache[account] = data
        // Saved again as it is: that makes this build the item's owner, so one approval (even plain Allow) lasts
        // until the next update. "Always Allow" alone doesn't stick with a local certificate.
        SecItemUpdate([kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service,
                       kSecAttrAccount as String: account] as CFDictionary, [kSecValueData as String: data] as CFDictionary)
        return try? JSONDecoder().decode(T.self, from: data)
    }
    @discardableResult
    static func write<T: Encodable>(_ value: T?, _ account: String) -> Bool {
        lock.lock(); defer { lock.unlock() }
        let base: [String: Any] = [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service,
                                   kSecAttrAccount as String: account]
        guard let value, let data = try? JSONEncoder().encode(value) else {
            // An item an older build made can't be deleted by this one (errSecInvalidOwnerEdit), so it's emptied instead.
            var gone = SecItemDelete(base as CFDictionary)
            if gone != errSecSuccess, gone != errSecItemNotFound { gone = SecItemUpdate(base as CFDictionary, [kSecValueData as String: Data("null".utf8)] as CFDictionary) }
            cache[account] = nil; locked.remove(account)
            return gone == errSecSuccess || gone == errSecItemNotFound
        }
        if locked.contains(account) { return false }   // never write over what couldn't be read
        cache[account] = data                          // good for this run even if saving fails
        let status = SecItemUpdate(base as CFDictionary, [kSecValueData as String: data] as CFDictionary)
        if status == errSecItemNotFound {
            var add = base; add[kSecValueData as String] = data
            add[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlock
            return SecItemAdd(add as CFDictionary, nil) == errSecSuccess
        }
        return status == errSecSuccess
    }
}

let LOCKED = SocialError("Your Mac kept the saved sign-in locked. Quit and reopen UGC Ledger, then choose Allow when your Mac asks.")

// MARK: - PKCE

struct PKCE {
    let verifier: String
    init() {
        let chars = Array("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")
        verifier = String((0..<64).map { _ in chars[Int(randomByte()) % chars.count] })
    }
    init(verifier: String) { self.verifier = verifier }
    // RFC 7636: base64url of SHA-256. TikTok's desktop flow wants the SHA-256 as hex instead.
    func challenge(hex: Bool) -> String {
        let digest = Array(SHA256.hash(data: Data(verifier.utf8)))
        if hex { return digest.map { String(format: "%02x", $0) }.joined() }
        return Data(digest).base64EncodedString()
            .replacingOccurrences(of: "+", with: "-").replacingOccurrences(of: "/", with: "_").replacingOccurrences(of: "=", with: "")
    }
}
func randomByte() -> UInt8 { var b: UInt8 = 0; _ = SecRandomCopyBytes(kSecRandomDefault, 1, &b); return b }
func randomState() -> String { (0..<24).map { _ in String(format: "%02x", randomByte()) }.joined() }

// MARK: - Loopback receiver (YouTube, TikTok)

// Listens on 127.0.0.1 only, for the one browser request that carries the sign-in code.
// All of its state is touched only on its own serial queue.
final class LoopbackReceiver: @unchecked Sendable {
    private let queue = DispatchQueue(label: "ugcledger.loopback")
    private var listener: NWListener?
    private var continuation: CheckedContinuation<[String: String], Error>?
    private var early: Result<[String: String], Error>?
    private var done = false
    private(set) var port: UInt16 = 0
    var redirect: String { loopbackRedirect(port) }

    // Listens on the first of LOOPBACK_PORTS that's free. (No endpoint reuse: on current macOS it makes
    // the bind fail even when the port is free.)
    func start() async throws {
        // Only touched on the listener's queue.
        final class Attempt: @unchecked Sendable { var answered = false; var error = "" }
        var last = ""
        for p in LOOPBACK_PORTS {
            let params = NWParameters.tcp
            params.requiredLocalEndpoint = .hostPort(host: "127.0.0.1", port: NWEndpoint.Port(rawValue: p)!)
            let l = try NWListener(using: params)
            l.newConnectionHandler = { [weak self] c in self?.handle(c) }
            let attempt = Attempt()
            let ok: Bool = await withCheckedContinuation { cont in
                l.stateUpdateHandler = { [weak self] state in
                    switch state {
                    case .ready: if !attempt.answered { attempt.answered = true; cont.resume(returning: true) }
                    case .failed(let e):
                        attempt.error = e.localizedDescription
                        if !attempt.answered { attempt.answered = true; cont.resume(returning: false) }
                        else { self?.finish(.failure(SocialError("The sign-in listener stopped (\(e.localizedDescription)). Try again."))) }
                    default: break
                    }
                }
                l.start(queue: queue)
            }
            last = queue.sync { attempt.error }
            if ok { queue.sync { listener = l; port = p }; return }
            l.cancel()
        }
        throw SocialError("Couldn't listen for the sign-in on ports \(LOOPBACK_PORTS.map(String.init).joined(separator: ", ")) (\(last)). Try again in a minute.")
    }

    // The query of the callback request (code, state, or error).
    func wait(timeout: TimeInterval = 300) async throws -> [String: String] {
        try await withCheckedThrowingContinuation { cont in
            queue.async {
                if let early = self.early { cont.resume(with: early); return }
                self.continuation = cont
                self.queue.asyncAfter(deadline: .now() + timeout) {
                    self.finish(.failure(SocialError("Sign-in timed out. Try again.")))
                }
            }
        }
    }

    func cancel() { queue.async { self.finish(.failure(SocialError("Sign-in cancelled."))) } }

    private func finish(_ result: Result<[String: String], Error>) {
        guard !done else { return }
        done = true
        listener?.cancel(); listener = nil
        if let c = continuation { continuation = nil; c.resume(with: result) } else { early = result }
    }

    private func handle(_ c: NWConnection) {
        c.start(queue: queue)
        c.receive(minimumIncompleteLength: 1, maximumLength: 32768) { [weak self] data, _, _, _ in
            guard let self else { c.cancel(); return }
            let head = data.flatMap { String(data: $0, encoding: .utf8) } ?? ""
            let target = head.split(separator: " ", maxSplits: 2).dropFirst().first.map(String.init) ?? ""
            let comps = URLComponents(string: "http://127.0.0.1\(target)")
            guard let comps, comps.path == "/callback/" || comps.path == "/callback" else {
                self.reply(c, status: "404 Not Found", body: "Not found"); return
            }
            var q: [String: String] = [:]
            comps.queryItems?.forEach { q[$0.name] = $0.value ?? "" }
            let ok = q["code"] != nil
            self.reply(c, status: "200 OK", body: """
                <!doctype html><meta charset="utf-8"><title>UGC Ledger</title>
                <body style="font:16px -apple-system,sans-serif;background:#F6F5F3;color:#1C1B1A;display:grid;place-items:center;height:90vh;margin:0">
                <div style="text-align:center"><h2 style="margin:0 0 8px">\(ok ? "You're signed in" : "Sign-in didn't finish")</h2>
                <p style="color:#6F6E6B;margin:0">You can close this tab and go back to UGC Ledger.</p></div>
                """)
            self.finish(.success(q))
        }
    }

    private func reply(_ c: NWConnection, status: String, body: String) {
        let data = Data(body.utf8)
        let head = "HTTP/1.1 \(status)\r\nContent-Type: text/html; charset=utf-8\r\nContent-Length: \(data.count)\r\nConnection: close\r\n\r\n"
        c.send(content: Data(head.utf8) + data, completion: .contentProcessed { _ in c.cancel() })
    }
}

// MARK: - Instagram sign-in window

// Shows Instagram's sign-in page in a small window and catches the redirect before it loads anywhere.
final class InAppSignIn: NSObject, WKNavigationDelegate, NSWindowDelegate {
    private var panel: NSPanel?
    private var continuation: CheckedContinuation<[String: String], Error>?
    private let redirect: String

    init(redirect: String) { self.redirect = redirect }

    @MainActor
    func run(_ url: URL, over parent: NSWindow?) async throws -> [String: String] {
        try await withCheckedThrowingContinuation { cont in
            continuation = cont
            let config = WKWebViewConfiguration()
            config.websiteDataStore = .nonPersistent()   // starts signed out every time, so another account can sign in
            let web = WKWebView(frame: NSRect(x: 0, y: 0, width: 480, height: 680), configuration: config)
            web.navigationDelegate = self
            web.customUserAgent = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Safari/605.1.15"
            let p = NSPanel(contentRect: web.frame, styleMask: [.titled, .closable], backing: .buffered, defer: false)
            p.title = "Connect Instagram"
            p.isReleasedWhenClosed = false
            p.contentView = web
            p.delegate = self
            if let parent { let f = parent.frame; p.setFrameOrigin(NSPoint(x: f.midX - 240, y: f.midY - 340)) } else { p.center() }
            p.makeKeyAndOrderFront(nil)
            panel = p
            web.load(URLRequest(url: url))
        }
    }

    private func finish(_ result: Result<[String: String], Error>) {
        guard let c = continuation else { return }
        continuation = nil
        panel?.delegate = nil
        panel?.close(); panel = nil
        c.resume(with: result)
    }

    func webView(_ w: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url, url.absoluteString.hasPrefix(redirect) else { decisionHandler(.allow); return }
        decisionHandler(.cancel)
        var q: [String: String] = [:]
        URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems?.forEach { q[$0.name] = $0.value ?? "" }
        if let code = q["code"], code.hasSuffix("#_") { q["code"] = String(code.dropLast(2)) }
        finish(.success(q))
    }
    func windowWillClose(_ n: Notification) { finish(.failure(SocialError("Sign-in cancelled."))) }
}

// MARK: - HTTP

enum HTTP {
    static func call(_ urlString: String, method: String = "GET", query: [String: String] = [:], form: [String: String]? = nil,
                     json: [String: Any]? = nil, bearer: String? = nil) async throws -> [String: Any] {
        guard var comps = URLComponents(string: urlString) else { throw SocialError("Bad address: \(urlString)") }
        if !query.isEmpty { comps.percentEncodedQuery = [comps.percentEncodedQuery, encode(query)].compactMap { $0 }.filter { !$0.isEmpty }.joined(separator: "&") }
        guard let url = comps.url else { throw SocialError("Bad address: \(urlString)") }
        var req = URLRequest(url: url, timeoutInterval: 30)
        req.httpMethod = method
        if let bearer { req.setValue("Bearer \(bearer)", forHTTPHeaderField: "Authorization") }
        if let form {
            req.setValue("application/x-www-form-urlencoded", forHTTPHeaderField: "Content-Type")
            req.httpBody = Data(encode(form).utf8)
        } else if let json {
            req.setValue("application/json", forHTTPHeaderField: "Content-Type")
            req.httpBody = try JSONSerialization.data(withJSONObject: json)
        }
        let (data, resp) = try await URLSession.shared.data(for: req)
        let code = (resp as? HTTPURLResponse)?.statusCode ?? 0
        let body = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] ?? [:]
        if !(200..<300).contains(code) || apiError(body) != nil {
            let msg = apiError(body) ?? "HTTP \(code)"
            let relink = code == 401 || msg.contains("invalid_grant") || msg.lowercased().contains("expired") || msg.contains("access_token_invalid")
            throw SocialError(msg, relink: relink)
        }
        return body
    }

    // Strict form/query encoding: everything but A-Z a-z 0-9 - . _ ~ is escaped (a bare "+" would read as a space).
    static func encode(_ pairs: [String: String]) -> String {
        let ok = CharacterSet(charactersIn: "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")
        return pairs.sorted { $0.key < $1.key }.map {
            "\($0.key.addingPercentEncoding(withAllowedCharacters: ok) ?? "")=\($0.value.addingPercentEncoding(withAllowedCharacters: ok) ?? "")"
        }.joined(separator: "&")
    }

    // The error message in Google's, TikTok's or Meta's error shapes, or nil when there's no error.
    static func apiError(_ b: [String: Any]) -> String? {
        if let e = b["error"] as? [String: Any] {
            let code = e["code"] as? String
            if code == "ok" { return nil }
            return (e["message"] as? String).flatMap { $0.isEmpty ? nil : $0 } ?? code ?? "Unknown error"
        }
        if let e = b["error"] as? String { return [e, b["error_description"] as? String].compactMap { $0 }.joined(separator: ": ") }
        if let m = b["error_message"] as? String { return m }
        return nil
    }
}

func int(_ v: Any?) -> Int? {
    if let n = v as? NSNumber { return n.intValue }
    if let s = v as? String { return Int(s) }
    return nil
}
func day(_ date: Date) -> String { let f = DateFormatter(); f.locale = Locale(identifier: "en_US_POSIX"); f.dateFormat = "yyyy-MM-dd"; return f.string(from: date) }
func isoDate(_ s: String) -> Date? {
    let f = ISO8601DateFormatter()
    if let d = f.date(from: s) { return d }
    f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
    if let d = f.date(from: s) { return d }
    let g = DateFormatter(); g.locale = Locale(identifier: "en_US_POSIX"); g.dateFormat = "yyyy-MM-dd'T'HH:mm:ssZ"
    return g.date(from: s)
}
func isoDay(_ s: String?) -> String { s.map { isoDate($0).map(day) ?? String($0.prefix(10)) } ?? "" }
func isoSecs(_ s: String?) -> Int? { s.flatMap(isoDate).map { Int($0.timeIntervalSince1970) } }

// MARK: - Social

@MainActor
final class Social {
    let send: (String) -> Void          // runs JS in the page
    let parent: () -> NSWindow?
    private var busy = Set<Platform>()
    private var syncing = false
    private var receiver: LoopbackReceiver?
    // Your Connect server (the auto-DM server on Railway): it holds the app secrets, so Connect needs no keys here.
    private var host: String?
    private var hosted = Set<Platform>()
    private var hostedCancel = false

    init(send: @escaping (String) -> Void, parent: @escaping () -> NSWindow?) { self.send = send; self.parent = parent }

    func keys(_ p: Platform) -> AppKeys? { Keychain.read(AppKeys.self, "\(p.rawValue).keys") }
    // Every account connected on a platform. Older versions kept one under "<platform>.tokens"; it moves over.
    func accounts(_ p: Platform) -> [Tokens] {
        if let list = Keychain.read([Tokens].self, "\(p.rawValue).accounts") { return list }
        if let t = Keychain.read(Tokens.self, "\(p.rawValue).tokens") {
            if Keychain.write([t], "\(p.rawValue).accounts") { Keychain.write(Optional<Tokens>.none, "\(p.rawValue).tokens") }
            return [t]
        }
        return []
    }
    func isLocked(_ p: Platform) -> Bool { Keychain.locked.contains("\(p.rawValue).accounts") }
    private var toldLocked = false
    func saveAccounts(_ p: Platform, _ list: [Tokens]) {
        if list.isEmpty { Keychain.write(Optional<[Tokens]>.none, "\(p.rawValue).accounts") } else { Keychain.write(list, "\(p.rawValue).accounts") }
    }
    // A short id for an account that's safe to hand to the page: its user id, or its name.
    static func accountId(_ t: Tokens) -> String {
        let raw = t.userId ?? t.name ?? "account"
        let ok = Set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_.-")
        return String(String(raw.map { ok.contains($0) ? $0 : "_" }).prefix(80))
    }

    // Messages from the page: {op: "status"|"configure"|"forget"|"link"|"unlink"|"sync"|"cancel", platform, account, clientId, clientSecret, redirect}
    func handle(_ m: [String: Any]) {
        let p = (m["platform"] as? String).flatMap(Platform.init(rawValue:))
        switch m["op"] as? String {
        case "status": status()
        case "hosted":
            // {op: "hosted", url}: an https address; we ask it which platforms it can connect.
            let raw = ((m["url"] as? String) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
            guard let u = URL(string: raw), u.scheme == "https", let h = u.host, !h.isEmpty else { host = nil; hosted = []; status(); return }
            let base = "https://\(h)\(u.port.map { ":\($0)" } ?? "")"
            host = base
            Task {
                let r = try? await HTTP.call("\(base)/connect/platforms")
                self.hosted = Set(Platform.allCases.filter { r?[$0.rawValue] as? Bool == true })
                self.status()
            }
        case "configure":
            guard let p, let id = (m["clientId"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines), !id.isEmpty,
                  let secret = (m["clientSecret"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines), !secret.isEmpty else {
                event(["type": "error", "platform": p?.rawValue ?? "", "message": "Fill in both the app ID and the secret."]); return
            }
            let r = (m["redirect"] as? String)?.trimmingCharacters(in: .whitespacesAndNewlines)
            Keychain.write(AppKeys(clientId: id, clientSecret: secret, redirect: r?.isEmpty == false ? r : nil), "\(p.rawValue).keys")
            status()
        case "forget":
            guard let p else { return }
            Keychain.write(Optional<AppKeys>.none, "\(p.rawValue).keys"); Keychain.write(Optional<Tokens>.none, "\(p.rawValue).tokens")
            saveAccounts(p, [])
            status()
        case "unlink":
            // One account (by its id), or all of the platform's accounts when none is named.
            guard let p else { return }
            if let id = m["account"] as? String, !id.isEmpty {
                Keychain.askAgain(); _ = accounts(p)
                if isLocked(p) { fail(p, LOCKED); return }   // an unread list isn't an empty one
                saveAccounts(p, accounts(p).filter { Social.accountId($0) != id })
            } else { saveAccounts(p, []) }
            status()
        case "link": if let p { Task { await link(p) } }
        case "cancel": receiver?.cancel(); hostedCancel = true
        case "sync": Task { await sync(only: p) }
        case "unlock": Keychain.askAgain(); for x in Platform.allCases { _ = accounts(x) }; status()   // "Is everything working?" > Ask again
        default: break
        }
    }

    func status() {
        var out: [String: Any] = [:]
        for p in Platform.allCases {
            let k = keys(p), list = accounts(p)
            var a: [String: Any] = ["configured": k != nil, "hosted": k == nil && hosted.contains(p), "linked": !list.isEmpty, "busy": busy.contains(p),
                                    "redirect": p == .instagram ? (k?.redirect ?? INSTAGRAM_REDIRECT) : LOOPBACK_REDIRECT,
                                    "redirects": p == .instagram ? [] : LOOPBACK_PORTS.map(loopbackRedirect),
                                    "list": list.map { ["id": Social.accountId($0), "name": $0.name ?? ""] }]
            if let id = k?.clientId { a["clientId"] = id }
            if let name = list.first?.name { a["name"] = name }
            out[p.rawValue] = a
        }
        event(["type": "status", "accounts": out, "syncing": syncing])
        if !toldLocked, let p = Platform.allCases.first(where: isLocked) { toldLocked = true; fail(p, LOCKED) }
    }

    private func event(_ payload: [String: Any]) {
        guard let data = try? JSONSerialization.data(withJSONObject: payload), let json = String(data: data, encoding: .utf8) else { return }
        DispatchQueue.main.async { self.send("window.ledgerSocial && window.ledgerSocial(\(json)); true") }
    }
    private func fail(_ p: Platform?, _ error: Error) {
        let e = error as? SocialError
        event(["type": "error", "platform": p?.rawValue ?? "", "message": e?.message ?? error.localizedDescription, "relink": e?.relink ?? false])
    }

    // MARK: sign in

    func link(_ p: Platform) async {
        let k = keys(p)
        guard k != nil || (hosted.contains(p) && host != nil) else { fail(p, SocialError("Set up \(p == .youtube ? "YouTube" : p == .tiktok ? "TikTok" : "Instagram") first.")); return }
        guard !busy.contains(p) else { return }
        busy.insert(p); status()
        defer { busy.remove(p); status() }
        do {
            let t: Tokens
            if let k {
                switch p {
                case .youtube: t = try await linkYouTube(k)
                case .tiktok: t = try await linkTikTok(k)
                case .instagram: t = try await linkInstagram(k)
                }
            } else {
                t = try await linkHosted(p, host!)
            }
            // Signing in to an account that's already connected refreshes it; a new one is added.
            Keychain.askAgain(); _ = accounts(p)
            if isLocked(p) { throw LOCKED }
            var list = accounts(p).filter { Social.accountId($0) != Social.accountId(t) }
            list.append(t)
            saveAccounts(p, list)
            event(["type": "linked", "platform": p.rawValue, "name": t.name ?? "", "account": "\(p.rawValue):\(Social.accountId(t))"])
            busy.remove(p)
            await sync(only: p)
        } catch {
            fail(p, error)
        }
    }

    // An account your own server already has (set up on its setup page): same sign-in, no Meta page.
    func adopt(_ p: Platform, _ t: Tokens) {
        Keychain.askAgain(); _ = accounts(p)
        if isLocked(p) { fail(p, LOCKED); return }
        saveAccounts(p, accounts(p).filter { Social.accountId($0) != Social.accountId(t) } + [t])
        status()
        event(["type": "linked", "platform": p.rawValue, "name": t.name ?? "", "account": "\(p.rawValue):\(Social.accountId(t))"])
        Task { await sync(only: p) }
    }

    // Through your Connect server: open its start page in the browser (it shows the platform's permission screen),
    // then pick the finished sign-in up with the random state only we know. Up to 10 minutes.
    private func linkHosted(_ p: Platform, _ host: String) async throws -> Tokens {
        let state = randomState()
        hostedCancel = false
        guard let start = URL(string: "\(host)/connect/\(p.rawValue)?state=\(state)") else { throw SocialError("Bad Connect server address.") }
        _ = await MainActor.run { NSWorkspace.shared.open(start) }
        try await Task.sleep(nanoseconds: 2_000_000_000)
        let until = Date().addingTimeInterval(600)
        while Date() < until {
            if hostedCancel { throw SocialError("Cancelled.") }
            let r = try await HTTP.call("\(host)/connect/result", query: ["state": state])
            if let access = r["access"] as? String {
                return Tokens(access: access, refresh: r["refresh"] as? String,
                              expires: Date().addingTimeInterval(Double(int(r["expires_in"]) ?? 86400)), issued: Date(),
                              userId: (r["user_id"] as? String).flatMap { $0.isEmpty ? nil : $0 }, name: r["name"] as? String, via: host)
            }
            try await Task.sleep(nanoseconds: 2_000_000_000)
        }
        throw SocialError("Sign-in timed out. Press Connect again.")
    }

    // Opens the sign-in page in your browser and waits for it to come back. Returns the code and the
    // redirect address it came back to (the token request has to name the same one).
    private func browserCode(state: String, _ authURL: (String) -> URL) async throws -> (code: String, redirect: String) {
        let r = LoopbackReceiver()
        try await r.start()
        receiver = r
        defer { receiver = nil }
        let redirect = r.redirect
        _ = await MainActor.run { NSWorkspace.shared.open(authURL(redirect)) }
        return (try checkCallback(try await r.wait(), state: state), redirect)
    }
    private func checkCallback(_ q: [String: String], state: String) throws -> String {
        if let e = q["error"] { throw SocialError("Sign-in was declined: \([e, q["error_description"]].compactMap { $0 }.joined(separator: " – "))") }
        guard q["state"] == state else { throw SocialError("Sign-in came back from the wrong request. Try again.") }
        guard let code = q["code"], !code.isEmpty else { throw SocialError("Sign-in didn't return a code. Try again.") }
        return code
    }

    private func linkYouTube(_ k: AppKeys) async throws -> Tokens {
        let pkce = PKCE(), state = randomState()
        let (code, redirect) = try await browserCode(state: state) { redirect in
            var c = URLComponents(string: "https://accounts.google.com/o/oauth2/v2/auth")!
            c.queryItems = [.init(name: "client_id", value: k.clientId), .init(name: "redirect_uri", value: redirect),
                            .init(name: "response_type", value: "code"), .init(name: "scope", value: "https://www.googleapis.com/auth/youtube.readonly"),
                            .init(name: "code_challenge", value: pkce.challenge(hex: false)), .init(name: "code_challenge_method", value: "S256"),
                            .init(name: "state", value: state), .init(name: "access_type", value: "offline"), .init(name: "prompt", value: "consent select_account")]
            return c.url!
        }
        let r = try await HTTP.call("https://oauth2.googleapis.com/token", method: "POST", form: [
            "client_id": k.clientId, "client_secret": k.clientSecret, "code": code, "code_verifier": pkce.verifier,
            "grant_type": "authorization_code", "redirect_uri": redirect])
        guard let access = r["access_token"] as? String else { throw SocialError("YouTube didn't return a token.") }
        var t = Tokens(access: access, refresh: r["refresh_token"] as? String, expires: Date().addingTimeInterval(Double(int(r["expires_in"]) ?? 3600)), issued: Date())
        let ch = try await HTTP.call("https://www.googleapis.com/youtube/v3/channels", query: ["part": "snippet", "mine": "true"], bearer: access)
        guard let item = (ch["items"] as? [[String: Any]])?.first else { throw SocialError("That Google account has no YouTube channel.") }
        t.userId = item["id"] as? String
        t.name = (item["snippet"] as? [String: Any])?["title"] as? String
        return t
    }

    private func linkTikTok(_ k: AppKeys) async throws -> Tokens {
        let pkce = PKCE(), state = randomState()
        let (code, redirect) = try await browserCode(state: state) { redirect in
            var c = URLComponents(string: "https://www.tiktok.com/v2/auth/authorize/")!
            c.queryItems = [.init(name: "client_key", value: k.clientId), .init(name: "response_type", value: "code"),
                            .init(name: "scope", value: "user.info.basic,video.list"), .init(name: "redirect_uri", value: redirect),
                            .init(name: "state", value: state), .init(name: "code_challenge", value: pkce.challenge(hex: true)),
                            .init(name: "code_challenge_method", value: "S256"), .init(name: "disable_auto_auth", value: "1")]
            return c.url!
        }
        let r = try await HTTP.call("https://open.tiktokapis.com/v2/oauth/token/", method: "POST", form: [
            "client_key": k.clientId, "client_secret": k.clientSecret, "code": code, "grant_type": "authorization_code",
            "redirect_uri": redirect, "code_verifier": pkce.verifier])
        var t = try tiktokTokens(r)
        let u = try await HTTP.call("https://open.tiktokapis.com/v2/user/info/", query: ["fields": "open_id,display_name"], bearer: t.access)
        t.name = ((u["data"] as? [String: Any])?["user"] as? [String: Any])?["display_name"] as? String
        return t
    }
    private func tiktokTokens(_ r: [String: Any]) throws -> Tokens {
        guard let access = r["access_token"] as? String else { throw SocialError("TikTok didn't return a token.") }
        return Tokens(access: access, refresh: r["refresh_token"] as? String,
                      expires: Date().addingTimeInterval(Double(int(r["expires_in"]) ?? 7200)), issued: Date(), userId: r["open_id"] as? String)
    }

    private func linkInstagram(_ k: AppKeys) async throws -> Tokens {
        let redirect = k.redirect ?? INSTAGRAM_REDIRECT, state = randomState()
        var c = URLComponents(string: "https://www.instagram.com/oauth/authorize")!
        c.queryItems = [.init(name: "client_id", value: k.clientId), .init(name: "redirect_uri", value: redirect),
                        .init(name: "response_type", value: "code"), .init(name: "scope", value: "instagram_business_basic,instagram_business_manage_insights"),
                        .init(name: "state", value: state)]
        let signIn = InAppSignIn(redirect: redirect)
        let parentWindow = await MainActor.run { parent() }
        let q = try await signIn.run(c.url!, over: parentWindow)
        let code = try checkCallback(q, state: state)
        var r = try await HTTP.call("https://api.instagram.com/oauth/access_token", method: "POST", form: [
            "client_id": k.clientId, "client_secret": k.clientSecret, "grant_type": "authorization_code", "redirect_uri": redirect, "code": code])
        if let first = (r["data"] as? [[String: Any]])?.first { r = first }
        guard let short = r["access_token"] as? String else { throw SocialError("Instagram didn't return a token.") }
        let long = try await HTTP.call("https://graph.instagram.com/access_token", query: [
            "grant_type": "ig_exchange_token", "client_secret": k.clientSecret, "access_token": short])
        guard let access = long["access_token"] as? String else { throw SocialError("Instagram didn't return a long-lived token.") }
        var t = Tokens(access: access, refresh: nil, expires: Date().addingTimeInterval(Double(int(long["expires_in"]) ?? 5_184_000)), issued: Date())
        let me = try await HTTP.call("https://graph.instagram.com/me", query: ["fields": "user_id,username", "access_token": access])
        t.userId = (me["user_id"] as? String) ?? int(me["user_id"]).map(String.init) ?? (me["id"] as? String) ?? int(r["user_id"]).map(String.init)
        t.name = me["username"] as? String
        return t
    }

    // MARK: tokens

    private func fresh(_ p: Platform, _ current: Tokens) async throws -> Tokens {
        var t = current
        switch p {
        case .youtube, .tiktok:
            guard t.expires.timeIntervalSinceNow < 300 else { return t }
            guard let refresh = t.refresh else { throw SocialError("Sign-in expired. Connect again.", relink: true) }
            if p == .tiktok, let via = t.via {
                let r = try await HTTP.call("\(via)/connect/tiktok/refresh", method: "POST", form: ["refresh_token": refresh])
                guard let a = r["access"] as? String else { throw SocialError("TikTok sign-in expired. Connect again.", relink: true) }
                t.access = a; t.expires = Date().addingTimeInterval(Double(int(r["expires_in"]) ?? 86400))
                if let rt = r["refresh"] as? String { t.refresh = rt }
                return t
            }
            guard let k = keys(p) else { throw SocialError("Set up this platform again.", relink: true) }
            if p == .youtube {
                let r = try await HTTP.call("https://oauth2.googleapis.com/token", method: "POST", form: [
                    "client_id": k.clientId, "client_secret": k.clientSecret, "refresh_token": refresh, "grant_type": "refresh_token"])
                guard let a = r["access_token"] as? String else { throw SocialError("YouTube sign-in expired. Connect again.", relink: true) }
                t.access = a; t.expires = Date().addingTimeInterval(Double(int(r["expires_in"]) ?? 3600))
                if let rt = r["refresh_token"] as? String { t.refresh = rt }
            } else {
                let r = try await HTTP.call("https://open.tiktokapis.com/v2/oauth/token/", method: "POST", form: [
                    "client_key": k.clientId, "client_secret": k.clientSecret, "grant_type": "refresh_token", "refresh_token": refresh])
                let n = try tiktokTokens(r)
                t.access = n.access; t.expires = n.expires; t.refresh = n.refresh ?? t.refresh
            }
        case .instagram:
            // Long-lived tokens last 60 days and can be renewed once they're a day old.
            if t.expires.timeIntervalSinceNow <= 0 { throw SocialError("Instagram sign-in expired. Connect again.", relink: true) }
            guard t.access.hasPrefix("IG") || t.via == nil else { return t }   // Facebook tokens last 60 days; Connect again renews them
            guard t.expires.timeIntervalSinceNow < 30 * 86400, Date().timeIntervalSince(t.issued) > 86400 else { return t }
            let r = try await HTTP.call("https://graph.instagram.com/refresh_access_token", query: ["grant_type": "ig_refresh_token", "access_token": t.access])
            guard let a = r["access_token"] as? String else { return t }
            t.access = a; t.issued = Date(); t.expires = Date().addingTimeInterval(Double(int(r["expires_in"]) ?? 5_184_000))
        }
        let id = Social.accountId(t)
        saveAccounts(p, accounts(p).map { Social.accountId($0) == id ? t : $0 })
        return t
    }

    // MARK: fetch

    func sync(only: Platform? = nil) async {
        let targets = Platform.allCases.filter { (only == nil || $0 == only) && !accounts($0).isEmpty }
        guard !targets.isEmpty, !syncing else { if targets.isEmpty { event(["type": "syncDone"]) }; return }
        syncing = true; status()
        for p in targets {
            var all: [[String: Any]] = [], failed = false
            for account in accounts(p) {
                let id = "\(p.rawValue):\(Social.accountId(account))", name = account.name ?? ""
                do {
                    let t = try await fresh(p, account)
                    let videos: [Video]
                    switch p {
                    case .youtube: videos = try await youtubeVideos(t)
                    case .tiktok: videos = try await tiktokVideos(t)
                    case .instagram: videos = try await instagramVideos(t)
                    }
                    all += videos.map { var j = $0.json; j["account"] = id; j["accountName"] = name; return j }
                } catch {
                    failed = true
                    let e = error as? SocialError
                    let msg = (name.isEmpty ? "" : "\(name): ") + (e?.message ?? error.localizedDescription)
                    event(["type": "error", "platform": p.rawValue, "account": id, "message": msg, "relink": e?.relink ?? false])
                }
            }
            // One answer per platform with every account's videos, so the page sees the whole list at once.
            if !all.isEmpty || !failed { event(["type": "videos", "platform": p.rawValue, "videos": all]) }
        }
        syncing = false
        event(["type": "syncDone"]); status()
    }

    private func youtubeVideos(_ t: Tokens) async throws -> [Video] {
        let ch = try await HTTP.call("https://www.googleapis.com/youtube/v3/channels", query: ["part": "contentDetails", "mine": "true"], bearer: t.access)
        guard let uploads = (((ch["items"] as? [[String: Any]])?.first?["contentDetails"] as? [String: Any])?["relatedPlaylists"] as? [String: Any])?["uploads"] as? String else { return [] }
        var ids: [String] = [], page: String? = nil
        for _ in 0..<2 {
            var q = ["part": "contentDetails", "playlistId": uploads, "maxResults": "50"]
            if let page { q["pageToken"] = page }
            let r = try await HTTP.call("https://www.googleapis.com/youtube/v3/playlistItems", query: q, bearer: t.access)
            ids += ((r["items"] as? [[String: Any]]) ?? []).compactMap { ($0["contentDetails"] as? [String: Any])?["videoId"] as? String }
            page = r["nextPageToken"] as? String
            if page == nil { break }
        }
        var out: [Video] = []
        for chunk in stride(from: 0, to: ids.count, by: 50).map({ Array(ids[$0..<min($0 + 50, ids.count)]) }) {
            let r = try await HTTP.call("https://www.googleapis.com/youtube/v3/videos", query: ["part": "snippet,statistics", "id": chunk.joined(separator: ",")], bearer: t.access)
            out += Parse.youtube(r["items"] as? [[String: Any]] ?? [])
        }
        return out
    }

    private func tiktokVideos(_ t: Tokens) async throws -> [Video] {
        var out: [Video] = [], cursor: Int? = nil
        let fields = "id,create_time,title,video_description,share_url,view_count,like_count,comment_count,share_count,cover_image_url"
        for _ in 0..<5 {
            var body: [String: Any] = ["max_count": 20]
            if let cursor { body["cursor"] = cursor }
            let r = try await HTTP.call("https://open.tiktokapis.com/v2/video/list/", method: "POST", query: ["fields": fields], json: body, bearer: t.access)
            let data = r["data"] as? [String: Any] ?? [:]
            out += Parse.tiktok(data["videos"] as? [[String: Any]] ?? [])
            guard data["has_more"] as? Bool == true, let next = int(data["cursor"]) else { break }
            cursor = next
        }
        return out
    }

    private func instagramVideos(_ t: Tokens) async throws -> [Video] {
        let who = t.userId ?? "me"
        // Instagram tokens (IG…) read on graph.instagram.com; Facebook ones (EAA…, Meta's Unified login) on graph.facebook.com.
        let g = t.access.hasPrefix("IG") || t.via == nil ? "https://graph.instagram.com" : "https://graph.facebook.com/v21.0"
        // Every page, newest first, up to 500 posts. Views and shares come along inside each page: asking per post
        // used a call each, and those count toward the same hourly limit as your auto-DMs. If Instagram refuses that
        // for a page (a post from before the account was professional does it), that page is read without them, and
        // only the 30 newest posts are then asked one by one.
        let base = "id,permalink,timestamp,media_type,thumbnail_url,like_count,comments_count", inside = ",insights.metric(views,shares)"
        // Skip rate and watch time only exist on Reels, and a page with anything else on it can be refused for asking.
        // Then the page is read the usual way, and the newest Reels are asked one by one.
        let reels = "ig_reels_avg_watch_time,reels_skip_rate", richer = ",insights.metric(views,shares,\(reels))"
        var rich = true, askEach = 12
        var caption = ",caption", out: [Video] = [], after: String? = nil, seen = Set<String>(), position = 0
        func page(_ fields: String) async throws -> [String: Any] {
            var q = ["fields": fields, "limit": "50", "access_token": t.access]
            if let after { q["after"] = after }
            return try await HTTP.call("\(g)/\(who)/media", query: q)
        }
        for n in 0..<20 {
            var r: [String: Any]
            do {
                do {
                    if rich {
                        do { r = try await page(base + caption + richer) }
                        catch let e as SocialError where !e.relink && !e.limited { rich = false; r = try await page(base + caption + inside) }
                    } else { r = try await page(base + caption + inside) }
                }
                catch let e as SocialError where !e.relink && !e.limited {
                    do { r = try await page(base + caption) }
                    catch let e as SocialError where !e.relink && !e.limited && !caption.isEmpty {
                        caption = ""   // some account types don't allow caption
                        r = try await page(base)
                    }
                }
            } catch {
                if n == 0 { throw error }
                break   // keep the pages that did arrive; the next sync tries the rest again
            }
            for m in (r["data"] as? [[String: Any]]) ?? [] {
                guard var v = Parse.instagram(m), seen.insert(v.id).inserted else { continue }
                if let ins = m["insights"] as? [String: Any] { Parse.insights(ins, into: &v) }
                else if position < 30, m["media_type"] as? String != "CAROUSEL_ALBUM",
                        let ins = try? await HTTP.call("\(g)/\(v.id)/insights", query: ["metric": "views,shares", "access_token": t.access]) {
                    Parse.insights(ins, into: &v)
                }
                if !rich, askEach > 0, v.skip == nil, m["media_type"] as? String == "VIDEO" {
                    askEach -= 1
                    do { Parse.insights(try await HTTP.call("\(g)/\(v.id)/insights", query: ["metric": reels, "access_token": t.access]), into: &v) }
                    catch let e as SocialError where e.relink || e.limited { askEach = 0 }
                    catch {}   // too new, or not a Reel
                }
                position += 1
                out.append(v)
            }
            // "next" says there's more. A page can be short, or even empty, before the last one.
            let paging = r["paging"] as? [String: Any]
            guard paging?["next"] != nil, let c = (paging?["cursors"] as? [String: Any])?["after"] as? String, c != after, out.count < 500 else { break }
            after = c
        }
        return out
    }
}

// Turning each platform's API answer into videos. Kept apart so it can be tested without signing in.
enum Parse {
    static func youtube(_ items: [[String: Any]]) -> [Video] {
        items.compactMap { v in
            guard let id = v["id"] as? String else { return nil }
            let s = v["snippet"] as? [String: Any] ?? [:], st = v["statistics"] as? [String: Any] ?? [:]
            return Video(id: id, url: "https://www.youtube.com/watch?v=\(id)", title: s["title"] as? String ?? "",
                         postedOn: isoDay(s["publishedAt"] as? String), views: int(st["viewCount"]), likes: int(st["likeCount"]),
                         comments: int(st["commentCount"]), shares: nil, at: isoSecs(s["publishedAt"] as? String), thumb: "https://i.ytimg.com/vi/\(id)/mqdefault.jpg")
        }
    }
    static func tiktok(_ videos: [[String: Any]]) -> [Video] {
        videos.compactMap { v in
            guard let id = (v["id"] as? String) ?? int(v["id"]).map(String.init) else { return nil }
            let title = [(v["title"] as? String), (v["video_description"] as? String)].compactMap { $0 }.first { !$0.isEmpty } ?? ""
            let posted = int(v["create_time"]).map { day(Date(timeIntervalSince1970: Double($0))) } ?? ""
            return Video(id: id, url: (v["share_url"] as? String) ?? "https://www.tiktok.com/video/\(id)", title: title, postedOn: posted,
                         views: int(v["view_count"]), likes: int(v["like_count"]), comments: int(v["comment_count"]), shares: int(v["share_count"]), at: int(v["create_time"]), thumb: v["cover_image_url"] as? String)
        }
    }
    static func instagram(_ m: [String: Any]) -> Video? {
        guard let id = (m["id"] as? String) ?? int(m["id"]).map(String.init) else { return nil }
        return Video(id: id, url: m["permalink"] as? String ?? "", title: String((m["caption"] as? String ?? "").prefix(120)),
                     postedOn: isoDay(m["timestamp"] as? String), views: nil, likes: int(m["like_count"]), comments: int(m["comments_count"]), shares: nil, at: isoSecs(m["timestamp"] as? String), thumb: m["thumbnail_url"] as? String)
    }
    static func insights(_ ins: [String: Any], into v: inout Video) {
        for row in (ins["data"] as? [[String: Any]]) ?? [] {
            let value = int((row["values"] as? [[String: Any]])?.first?["value"]) ?? int((row["total_value"] as? [String: Any])?["value"])
            let raw = (((row["values"] as? [[String: Any]])?.first?["value"] ?? (row["total_value"] as? [String: Any])?["value"]) as? NSNumber)?.doubleValue ?? 0
            // 0 means Instagram hasn't worked it out yet. A share comes as 38.2 or 0.382, a time in milliseconds.
            if row["name"] as? String == "reels_skip_rate", raw > 0 { v.skip = min(100, raw <= 1 ? raw * 100 : raw) }
            if row["name"] as? String == "ig_reels_avg_watch_time", raw > 0 { v.watch = raw >= 200 ? raw / 1000 : raw }
            if row["name"] as? String == "views" { v.views = value }
            if row["name"] as? String == "shares" { v.shares = value }
        }
    }
}
