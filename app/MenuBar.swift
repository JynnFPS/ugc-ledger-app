// The little menu at the top of the screen: today's money, the month, and what's left to do.
// Only the logo shows until you click it, so your numbers stay out of screen recordings.
import Cocoa

final class MenuBar: NSObject {
    private var item: NSStatusItem?
    private let run: (String) -> Void    // a command for the page, after the window is in front
    private let quit: () -> Void

    init(run: @escaping (String) -> Void, quit: @escaping () -> Void) { self.run = run; self.quit = quit }

    // {on, info: ["Today: …", …], todo: ["…"], more: 2} from the page
    func show(_ b: [String: Any]) {
        guard b["on"] as? Bool == true else {
            if let i = item { NSStatusBar.system.removeStatusItem(i) }
            item = nil; return
        }
        if item == nil {
            let i = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
            i.button?.image = MenuBar.logo()
            i.button?.toolTip = APP_NAME
            i.button?.setAccessibilityLabel(APP_NAME)
            item = i
        }
        let menu = NSMenu(); menu.autoenablesItems = false
        let info = b["info"] as? [String] ?? [], todo = b["todo"] as? [String] ?? [], more = b["more"] as? Int ?? 0
        for t in info { menu.addItem(plain(t)) }
        if !info.isEmpty { menu.addItem(.separator()) }
        if !todo.isEmpty {
            menu.addItem(plain("To do"))
            for (n, t) in todo.enumerated() { menu.addItem(line(t, "bar:\(n)")) }
            if more > 0 { menu.addItem(line("\(more) more", "go:overview")) }
            menu.addItem(.separator())
        }
        menu.addItem(line("Add Videos to Studio…", "studioAdd"))
        menu.addItem(line("Log Payment…", "newPayment"))
        menu.addItem(line("Search…", "find"))
        menu.addItem(.separator())
        menu.addItem(line("Open \(APP_NAME)", ""))
        let q = NSMenuItem(title: "Quit \(APP_NAME)", action: #selector(quitNow), keyEquivalent: ""); q.target = self
        menu.addItem(q)
        item?.menu = menu
    }

    private func plain(_ t: String) -> NSMenuItem {
        let i = NSMenuItem(title: t, action: nil, keyEquivalent: ""); i.isEnabled = false; return i
    }
    private func line(_ t: String, _ cmd: String) -> NSMenuItem {
        let i = NSMenuItem(title: t, action: #selector(picked(_:)), keyEquivalent: "")
        i.target = self; i.representedObject = cmd; return i
    }
    @objc private func picked(_ i: NSMenuItem) { run(i.representedObject as? String ?? "") }
    @objc private func quitNow() { quit() }

    // The Fade mark: three rising strokes, each stronger than the last. A template, so macOS colors it.
    static func logo() -> NSImage {
        let img = NSImage(size: NSSize(width: 18, height: 18), flipped: false) { _ in
            let k: CGFloat = 17.0 / 610.0
            let at = { (x: CGFloat, y: CGFloat) in NSPoint(x: 0.5 + (x - 211) * k, y: 9 - (y - 516) * k) }
            let strokes: [(CGFloat, CGFloat, CGFloat, CGFloat, CGFloat)] = [(252, 619, 301, 570, 0.4), (413, 619, 541, 491, 0.68), (574, 619, 780, 413, 1)]
            for s in strokes {
                let p = NSBezierPath(); p.lineWidth = 82 * k; p.lineCapStyle = .round
                p.move(to: at(s.0, s.1)); p.line(to: at(s.2, s.3))
                NSColor.black.withAlphaComponent(s.4).setStroke(); p.stroke()
            }
            return true
        }
        img.isTemplate = true
        return img
    }
}
