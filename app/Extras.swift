// Notifications, the payout statement's PDF, and the QR code for the phone view.
import Cocoa
import CoreImage
import PDFKit
@preconcurrency import UserNotifications
import WebKit

// Bonus and auto-DM alerts. macOS asks once, the first time there's something to say.
@MainActor
final class Notifier: NSObject, UNUserNotificationCenterDelegate {
    func setUp() { UNUserNotificationCenter.current().delegate = self }

    func show(title: String, body: String, id: String) {
        let c = UNUserNotificationCenter.current()
        c.requestAuthorization(options: [.alert, .sound]) { ok, error in
            if let error { NSLog("UGC Ledger: notifications: \(error.localizedDescription)") }
            guard ok else { return }
            let n = UNMutableNotificationContent()
            n.title = String(title.prefix(120)); n.body = String(body.prefix(240)); n.sound = .default
            c.add(UNNotificationRequest(identifier: String(id.prefix(160)), content: n, trigger: nil))
        }
    }

    // Shown even while the app is in front.
    nonisolated func userNotificationCenter(_ c: UNUserNotificationCenter, willPresent n: UNNotification,
                                            withCompletionHandler done: @escaping (UNNotificationPresentationOptions) -> Void) { done([.banner, .list, .sound]) }
    nonisolated func userNotificationCenter(_ c: UNUserNotificationCenter, didReceive r: UNNotificationResponse,
                                            withCompletionHandler done: @escaping () -> Void) {
        DispatchQueue.main.async { NSApp.activate(ignoringOtherApps: true) }
        done()
    }
}

// Turns the statement page (US Letter sheets, 816 x 1056 points, stacked) into a PDF, one sheet a page.
// The page is made by the app itself; scripts are off and nothing is loaded from the web.
@MainActor
final class StatementPDF: NSObject, WKNavigationDelegate {
    private static var running: [StatementPDF] = []
    private let web: WKWebView
    private let done: (Data?, String?) -> Void
    private let size = CGSize(width: 816, height: 1056)

    static func make(html: String, done: @escaping (Data?, String?) -> Void) {
        let s = StatementPDF(done: done)
        running.append(s)
        s.web.loadHTMLString(html, baseURL: nil)
    }
    private init(done: @escaping (Data?, String?) -> Void) {
        let c = WKWebViewConfiguration()
        c.defaultWebpagePreferences.allowsContentJavaScript = false
        c.websiteDataStore = .nonPersistent()
        web = WKWebView(frame: CGRect(x: 0, y: 0, width: 816, height: 1056), configuration: c)
        self.done = done
        super.init()
        web.navigationDelegate = self
    }
    func webView(_ w: WKWebView, didFinish n: WKNavigation!) {
        Task { @MainActor in
            do {
                let count = (try await w.evaluateJavaScript("document.querySelectorAll('.sheet').length") as? Int) ?? 1
                let out = PDFDocument()
                for i in 0..<max(1, min(count, 60)) {
                    let conf = WKPDFConfiguration()
                    conf.rect = CGRect(x: 0, y: CGFloat(i) * size.height, width: size.width, height: size.height)
                    let data = try await w.pdf(configuration: conf)
                    if let p = PDFDocument(data: data)?.page(at: 0) { out.insert(p, at: out.pageCount) }
                }
                finish(out.pageCount > 0 ? out.dataRepresentation() : nil, out.pageCount > 0 ? nil : "the page came out empty")
            } catch { finish(nil, error.localizedDescription) }
        }
    }
    func webView(_ w: WKWebView, didFail n: WKNavigation!, withError e: Error) { finish(nil, e.localizedDescription) }
    func webView(_ w: WKWebView, didFailProvisionalNavigation n: WKNavigation!, withError e: Error) { finish(nil, e.localizedDescription) }
    private func finish(_ d: Data?, _ err: String?) { done(d, err); StatementPDF.running.removeAll { $0 === self } }
}

func qrPNG(_ text: String) -> String? {
    guard let f = CIFilter(name: "CIQRCodeGenerator") else { return nil }
    f.setValue(Data(text.utf8), forKey: "inputMessage"); f.setValue("M", forKey: "inputCorrectionLevel")
    guard let img = f.outputImage?.transformed(by: CGAffineTransform(scaleX: 8, y: 8)),
          let cg = CIContext().createCGImage(img, from: img.extent) else { return nil }
    return NSBitmapImageRep(cgImage: cg).representation(using: .png, properties: [:])?.base64EncodedString()
}
