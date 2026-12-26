// UGC Ledger for Windows. The same page as the Mac app (page/index.html, made by page.js), in a normal window, with
// this file and lib/ doing what App.swift and the other Swift files do there. No server: your data is kept in
//   %APPDATA%\UGC Ledger\data.json      with a dated copy saved every day in the backups folder beside it
const { app, BrowserWindow, WebContentsView, Menu, Tray, Notification, dialog, ipcMain, nativeImage, nativeTheme, net, powerMonitor, protocol, screen, session, shell } = require("electron");
const fs = require("node:fs"), path = require("node:path"), { Readable } = require("node:stream"), { spawn } = require("node:child_process"), { pathToFileURL } = require("node:url");
const core = require("./lib/core"), { Social } = require("./lib/social"), { WIN, SUPPORT, str, isObj, expand, isDir } = core;
const NAME = "UGC Ledger", HOME = "ledger-app://app/", LIGHT = "#F6F5F3", DARK = "#191918", MIN = { width: 980, height: 620 };
const file = (...p) => path.join(__dirname, ...p), web = (u) => { try { return ["http:", "https:"].includes(new URL(u).protocol); } catch { return false; } }, open = (u) => { if (web(u)) shell.openExternal(u); };

app.setName(NAME); app.setPath("userData", path.join(SUPPORT, "browser")); app.setAppUserModelId("com.jynn.ugcledger");
if (!WIN) app.commandLine.appendSwitch("use-mock-keychain");   // only when it's being worked on from a Mac
protocol.registerSchemesAsPrivileged([{ scheme: "ledger-app", privileges: { standard: true, secure: true, supportFetchAPI: true, stream: true } }]);

let win, tray, worker, panel, panelUrl = "", ready = false, dark = false;
const js = (code) => win && !win.isDestroyed() ? win.webContents.executeJavaScript(code).catch(() => {}) : Promise.resolve();
const lit = (x) => JSON.stringify(x).replace(/</g, "\\u003c"), tell = (fn, ...a) => js(`window.${fn} && window.${fn}(${a.map((x) => lit(x ?? null)).join(", ")}); true`), emit = (e) => tell("ledgerTool", e);

/* ---------- pages and videos ---------- */
const CSP = "default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob: https:; media-src 'self' blob:; connect-src 'self' data:; frame-src 'none'; object-src 'none'; base-uri 'none'";
const MIME = { ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".mjs": "text/javascript", ".woff2": "font/woff2", ".png": "image/png" };
const OWN = { "/": ["page", "index.html"], "/plusjakarta.woff2": ["page", "plusjakarta.woff2"], "/worker/": ["worker", "index.html"], "/worker/worker.js": ["worker", "worker.js"], "/pdf.mjs": ["node_modules", "pdfjs-dist", "build", "pdf.min.mjs"], "/pdf.worker.mjs": ["node_modules", "pdfjs-dist", "build", "pdf.worker.min.mjs"] };
function serve(q) {
  const u = new URL(q.url), headers = { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" }; if (u.host !== "app") return new Response(null, { status: 404 });
  if (u.pathname.startsWith("/media/")) return film(q, studio.media.get(u.pathname.slice(7)), headers);
  const own = OWN[u.pathname]; if (!own) return new Response(null, { status: 404 }); const type = MIME[path.extname(own.at(-1))];
  if (u.pathname !== "/") return new Response(fs.readFileSync(file(...own)), { headers: { ...headers, "Content-Type": type } });
  // The data that's on disk right now goes in with the page, so it never starts from an old copy and saves over newer data.
  const saved = core.load(), html = fs.readFileSync(file(...own), "utf8").replace("<!--LEDGER-->", () => `<script>window.__LEDGER__ = ${saved.json.replace(/</g, "\\u003c")}; window.__NATIVE__ = true; window.__WIN__ = true;</script>`);
  return new Response(html, { headers: { ...headers, "Content-Type": type, "Content-Security-Policy": CSP } });
}
// A video, or the part of it the player asks for.
function film(q, f, headers) {
  let size; try { size = fs.statSync(f).size; } catch { return new Response(null, { status: 404 }); }
  const type = studio.TYPES[path.extname(f).toLowerCase()] || "application/octet-stream", m = (q.headers.get("range") || "").match(/^bytes=(\d*)-(\d*)$/); let a = 0, b = size - 1, status = 200;
  if (m && (m[1] || m[2])) { status = 206; if (m[1]) { a = Number(m[1]); if (m[2]) b = Math.min(b, Number(m[2])); } else a = Math.max(0, size - Number(m[2])); }
  if (a > b) return new Response(null, { status: 416, headers: { "Content-Range": `bytes */${size}` } });
  return new Response(Readable.toWeb(fs.createReadStream(f, { start: a, end: b })), { status, headers: { ...headers, "Content-Type": type, "Accept-Ranges": "bytes", "Content-Length": String(b - a + 1), ...(status === 206 ? { "Content-Range": `bytes ${a}-${b}/${size}` } : {}) } });
}
// The hidden page that reads pictures, sound and PDFs. One job at a time, and it closes when it's been idle a while.
let turn = Promise.resolve(), idle = null;
function work(what, args) {
  const run = async () => {
    clearTimeout(idle);
    if (!worker || worker.isDestroyed()) { worker = new BrowserWindow({ show: false, webPreferences: { sandbox: true, contextIsolation: true, backgroundThrottling: false } }); guard(worker.webContents); await worker.loadURL(HOME + "worker/"); }
    const w = worker; let t; try { return await Promise.race([w.webContents.executeJavaScript(`go(${lit(what)}, ${lit(args)})`), new Promise((_, no) => { t = setTimeout(() => { if (!w.isDestroyed()) w.destroy(); no(new Error("It took too long.")); }, 120e3); })]); }
    finally { clearTimeout(t); idle = setTimeout(() => { if (worker && !worker.isDestroyed()) worker.destroy(); worker = null; }, 10 * 60e3); idle.unref?.(); }
  };
  const p = turn.then(run, run); turn = p.catch(() => {}); return p;
}
// Nothing but our own page is ever shown here. Links open in your browser.
function guard(wc) {
  wc.setWindowOpenHandler(({ url }) => { open(url); return { action: "deny" }; });
  wc.on("will-navigate", (e) => { if (!e.url.startsWith(HOME)) { e.preventDefault(); open(e.url); } }); wc.on("will-attach-webview", (e) => e.preventDefault());
}

/* ---------- the parts ---------- */
const pick = async (title, filters, extra = []) => (await dialog.showOpenDialog(win, { title, filters, properties: ["openFile", ...extra] })).filePaths;
const claude = require("./lib/claude")({ emit, openTerminal, notes: () => Notification.isSupported() });
const social = new Social({ send: (e) => tell("ledgerSocial", e), open, signIn });
const dms = require("./lib/dms")({ emit, social });
const studio = require("./lib/studio")({
  emit, worker: work, dms, question: claude.question, downloads: app.getPath("downloads"),
  pick: (t, f) => pick(t, f, ["multiSelections"]), pickFolder: async (title) => (await dialog.showOpenDialog(win, { title, buttonLabel: "Use this folder", properties: ["openDirectory", "createDirectory"] })).filePaths[0],
  reveal: (f) => shell.showItemInFolder(f), play, picture: (f, n) => { const i = nativeImage.createFromPath(f); return i.isEmpty() ? "" : i.resize(i.getAspectRatio() > 1 ? { width: n } : { height: n }).toDataURL(); },
});
function play(url, name) {
  const w = new BrowserWindow({ parent: win, width: 420, height: 780, title: name, backgroundColor: "#000000", autoHideMenuBar: true, webPreferences: { sandbox: true } }); guard(w.webContents); w.on("page-title-updated", (e) => e.preventDefault());
  w.webContents.on("before-input-event", (e, i) => { if (i.type === "keyDown" && i.key === "Escape") w.close(); }); w.loadURL(url); w.setMenu(null);
}
function openTerminal(cmd) {
  if (!WIN) return; const line = cmd.map((x) => `"${x}"`).join(" ");
  spawn("cmd.exe", ["/d", "/c", `start "Sign in to Claude" cmd.exe /d /k "${line}"`], { env: core.toolEnv(/electron|UGC Ledger/i.test(cmd[0]) ? { ELECTRON_RUN_AS_NODE: "1" } : {}), windowsVerbatimArguments: true, detached: true, stdio: "ignore" }).unref();
}
// Instagram's sign-in, in a window of its own that forgets everything when it closes. Its answer is caught, never loaded.
function signIn(url, redirect) {
  return new Promise((done) => {
    const ses = session.fromPartition(`signin-${Date.now()}`), w = new BrowserWindow({ parent: win, width: 480, height: 760, title: "Connect Instagram", autoHideMenuBar: true, webPreferences: { session: ses, sandbox: true, contextIsolation: true } }); w.setMenu(null);
    ses.setUserAgent(ses.getUserAgent().replace(/ (UGC ?Ledger|ugc-ledger|Electron)\/\S+/gi, "")); let over = false; const end = (q) => { if (over) return; over = true; done(q); if (!w.isDestroyed()) w.destroy(); };
    const back = new URL(redirect), caught = (e, to) => { let u; try { u = new URL(to); } catch { return; } if (u.origin !== back.origin || u.pathname.replace(/\/$/, "") !== back.pathname.replace(/\/$/, "")) return; if (e && e.preventDefault) e.preventDefault(); end(Object.fromEntries(u.searchParams)); return true; };
    w.webContents.on("will-redirect", (e) => caught(e, e.url)); w.webContents.on("will-navigate", (e) => caught(e, e.url)); ses.webRequest.onBeforeRequest((d, cb) => cb({ cancel: d.resourceType === "mainFrame" && !!caught(null, d.url) }));
    w.webContents.setWindowOpenHandler(({ url: u }) => { if (web(u)) w.loadURL(u); return { action: "deny" }; }); w.on("closed", () => end(null)); w.loadURL(url).catch(() => {});
  });
}
// Your server's own setup page, over the whole window, with a Back item. Signed in with the session the app keeps.
const BACK = `(() => { if (document.getElementById("ugc-back")) return; document.documentElement.classList.add("in-ugc"); const css = document.createElement("style");
  css.textContent = "body::after{content:'';position:fixed;top:0;left:0;right:0;height:32px;z-index:2147483000;-webkit-app-region:drag}#ugc-back{display:flex;align-items:center;gap:10px;height:30px;padding:0 10px;margin:0 0 -10px;border-radius:6px;font:500 13px/1 var(--sans,'Segoe UI',sans-serif);color:var(--graphite,#6B6F79);text-decoration:none;cursor:default}#ugc-back:hover{background:var(--hover,rgba(0,0,0,.04));color:var(--ink,#1B1C20)}#ugc-back svg{width:16px;height:16px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}#ugc-back.float{position:fixed;top:44px;left:14px;margin:0;z-index:1000}"; document.head.appendChild(css);
  const a = document.createElement("a"); a.id = "ugc-back"; a.href = "ledger-back://back"; a.setAttribute("aria-label", "Back to UGC Ledger"); a.innerHTML = '<svg viewBox="0 0 20 20" aria-hidden="true"><path d="M12 4.5 6.5 10l5.5 5.5"/></svg>Back';
  const side = document.querySelector(".sidebar"); if (side) side.prepend(a); else { a.classList.add("float"); document.body.appendChild(a); } })()`;
const size = () => { if (panel) { const [width, height] = win.getContentSize(); panel.setBounds({ x: 0, y: 0, width, height }); } };
function hidePanel() { if (panel) panel.setVisible(false); }
function panelBack() { hidePanel(); panelUrl = ""; win.webContents.focus(); tell("ledgerDmBack"); }
async function dmView(m) {
  if (m.reload && panel) { panel.webContents.reload(); return; } let u; try { u = new URL(m.url); } catch {} if (!m.show || !dms.allowed(u)) { hidePanel(); return; }
  if (!panel) {
    panel = new WebContentsView({ webPreferences: { partition: "persist:dms", sandbox: true, contextIsolation: true } }); win.contentView.addChildView(panel); const wc = panel.webContents;
    const go = (e) => { let t; try { t = new URL(e.url); } catch { e.preventDefault(); return; } const own = t.origin === new URL(panelUrl || "ledger-app://none").origin; if (t.protocol === "ledger-back:" || (own && /^\/dashboard(\/|$)/.test(t.pathname))) { e.preventDefault(); panelBack(); } else if (!own) { e.preventDefault(); open(e.url); } };
    wc.on("will-navigate", go); wc.on("will-redirect", (e) => { if (e.isMainFrame) go(e); }); wc.on("dom-ready", () => wc.executeJavaScript(BACK).catch(() => {})); wc.setWindowOpenHandler(({ url }) => { let same = false; try { same = new URL(url).origin === new URL(panelUrl).origin; } catch {} if (same) wc.loadURL(url).catch(() => {}); else open(url); return { action: "deny" }; });
  }
  size(); panel.setVisible(true); panel.webContents.focus(); if (panelUrl === u.href) return; panelUrl = u.href;
  const token = dms.tokenFor(u, expand(str(m.dir))); if (token) await session.fromPartition("persist:dms").cookies.set({ url: u.origin, name: "autodm_session", value: token, path: "/", httpOnly: true, secure: u.protocol === "https:", sameSite: "lax", expirationDate: Date.now() / 1000 + 30 * 86400 }).catch(() => {});
  panel.webContents.loadURL(u.href).catch(() => {});
}

/* ---------- small jobs for the page ---------- */
const COVERS = [".cdninstagram.com", ".fbcdn.net", ".tiktokcdn.com", ".tiktokcdn-us.com", ".ytimg.com"];
function thumbs(m) {
  const dir = path.join(SUPPORT, "covers"); fs.mkdirSync(dir, { recursive: true });
  for (const it of (Array.isArray(m.items) ? m.items : []).slice(0, 40)) {
    if (!isObj(it) || !/^[a-z]{3,12}:[A-Za-z0-9_-]{3,60}$/.test(it.k || "")) continue; const f = path.join(dir, it.k.replace(":", "_") + ".jpg"), send = (b) => emit({ kind: "thumb", k: it.k, data: "data:image/jpeg;base64," + b.toString("base64") });
    try { const b = fs.readFileSync(f); if (b.length) { send(b); continue; } } catch {}
    let u; try { u = new URL(it.url); } catch { continue; } if (u.protocol !== "https:" || !COVERS.some((h) => u.hostname.endsWith(h))) continue;
    fetch(u, { signal: AbortSignal.timeout(20000) }).then(async (r) => { const b = Buffer.from(await r.arrayBuffer()); if (r.status !== 200 || b.length > 12e6) return; const d = Buffer.from((await work("shrink", { data: b.toString("base64"), size: 240 })).split(",")[1], "base64"); core.writeAtomic(f, d); send(d); }).catch(() => {});
  }
}
async function readDoc() {
  const [f] = await pick("Pick the brief", [{ name: "Documents", extensions: ["pdf", "docx", "txt", "md", "rtf", "html", "htm"] }]); if (!f) return; const name = path.basename(f); let t = "";
  try { t = (await require("./lib/docs").readText(f, (x) => work("pdf", { data: fs.readFileSync(x).toString("base64") }))).trim(); } catch (e) { console.error("couldn't read a document:", e.message); }
  emit(t ? { kind: "doc", name, text: t.slice(0, 60000) } : { kind: "doc", error: `Couldn't find any text in ${name}. If it's a scan, paste the text instead.` });
}
async function statement({ name, html }) {
  let w; try {
    w = new BrowserWindow({ show: false, width: 816, height: 1056, webPreferences: { javascript: false, sandbox: true, partition: "statement" } }); w.webContents.on("will-navigate", (e) => e.preventDefault()); w.webContents.setWindowOpenHandler(() => ({ action: "deny" }));
    w.webContents.session.webRequest.onBeforeRequest((d, cb) => cb({ cancel: !/^(data|file|devtools):/.test(d.url) || (d.url.startsWith("file:") && d.resourceType !== "mainFrame") })); const tmp = path.join(app.getPath("temp"), `ugc-statement-${process.pid}.html`);
    fs.writeFileSync(tmp, html); let pdf; try { await w.loadFile(tmp); pdf = await w.webContents.printToPDF({ printBackground: true, margins: { top: 0, bottom: 0, left: 0, right: 0 }, pageSize: { width: 8.5, height: 11 } }); } finally { fs.rmSync(tmp, { force: true }); }
    const to = process.env.UGC_LEDGER_PDF || (await dialog.showSaveDialog(win, { defaultPath: path.join(app.getPath("documents"), name), filters: [{ name: "PDF", extensions: ["pdf"] }] })).filePath;
    if (!to) { tell("ledgerPdf", false, ""); return; } core.writeAtomic(to, pdf); tell("ledgerPdf", true, ""); if (!process.env.UGC_LEDGER_PDF) shell.openPath(to);
  } catch (e) { tell("ledgerPdf", false, e.message); } finally { if (w && !w.isDestroyed()) w.destroy(); }
}
const OPS = {
  ...claude.ops, ...dms.ops, ...studio.ops, dmView, thumbs, readDoc, findsStop() {},
  qr: (m) => require("qrcode").toDataURL(str(m.text, 300), { errorCorrectionLevel: "M", scale: 8, margin: 1 }).then((png) => emit({ kind: "qr", png })), notesOpen: () => { if (WIN) shell.openExternal("ms-settings:notifications"); },
  openFolder: (m) => { const p = expand(str(m.path)); if (m.path && isDir(p)) shell.openPath(p); },
};
const oops = (e) => console.error("something went wrong:", e && e.message);
function tool(m) { const f = Object.hasOwn(OPS, m.op) ? OPS[m.op] : /^tl[A-Z]/.test(m.op || "") ? studio.timeline : null; if (f) try { Promise.resolve(f(m)).catch(oops); } catch (e) { oops(e); } }
const sorry = (message, detail) => dialog.showMessageBox(win, { type: "warning", message, detail, buttons: ["OK"] });
const DO = {
  save: (j) => tell("ledgerSaved", core.save(j)), snapshot: core.snapshot, theme: (t) => theme(t === "dark"), social: (s) => { if (isObj(s)) social.handle(s); }, tool: (t) => { if (isObj(t)) tool(t); }, bar: (b) => { if (isObj(b)) corner(b); },
  notify: (n) => { if (!isObj(n) || !n.title || !Notification.isSupported()) return; const x = new Notification({ title: str(n.title, 120), body: str(n.body, 240), icon: file("page", "icon.png") }); x.on("click", () => bring()); x.show(); },
  pdf: (p) => { if (isObj(p) && str(p.name) && str(p.html)) statement({ name: path.basename(p.name), html: p.html }); },
  exportFile: async (f) => { if (!isObj(f) || !str(f.name) || typeof f.text !== "string") return; const { filePath: to } = await dialog.showSaveDialog(win, { defaultPath: path.join(app.getPath("documents"), path.basename(f.name)) }); if (to) try { core.writeAtomic(to, f.text); } catch (e) { sorry(`Couldn't save ${path.basename(to)}`, e.message); } },
  importFile: async () => { const [f] = await pick("Import a backup", [{ name: "UGC Ledger backup", extensions: ["json"] }]); if (f) try { tell("ledgerImport", fs.readFileSync(f, "utf8")); } catch { sorry(`Couldn't read ${path.basename(f)}`, "It needs to be a UGC Ledger backup (.json)."); } },
};
const ours = (e) => win && e.sender === win.webContents && e.senderFrame === win.webContents.mainFrame && e.senderFrame.url.startsWith(HOME);
ipcMain.on("ledger", (e, m) => { if (ours(e) && isObj(m)) for (const k of Object.keys(m)) if (Object.hasOwn(DO, k)) try { Promise.resolve(DO[k](m[k])).catch(oops); } catch (x) { oops(x); } });
ipcMain.on("hover", (e, on, x, y) => { if (ours(e)) tell("ledgerHover", !!on, Number(x) || 0, Number(y) || 0); });
ipcMain.on("drop", (e, files, x, y) => { if (ours(e) && Array.isArray(files)) studio.offer(files.filter((f) => typeof f === "string"), { x: Number(x) || 0, y: Number(y) || 0 }); });

/* ---------- the window ---------- */
const overlay = () => ({ color: "#00000000", symbolColor: dark ? "#E9E7E3" : "#3A3936", height: 32 });
function theme(on) { dark = on; nativeTheme.themeSource = on ? "dark" : "light"; win.setBackgroundColor(on ? DARK : LIGHT); if (WIN) win.setTitleBarOverlay(overlay()); }
const PLACE = path.join(SUPPORT, "window.json");
function place() {
  let b; try { b = JSON.parse(fs.readFileSync(PLACE, "utf8")); } catch {} if (!isObj(b) || ![b.x, b.y, b.width, b.height].every(Number.isFinite)) return { width: 1320, height: 860 };
  const a = screen.getDisplayMatching(b).workArea; return b.x + b.width < a.x + 80 || b.x > a.x + a.width - 80 || b.y < a.y - 10 || b.y > a.y + a.height - 40 ? { width: 1320, height: 860 } : { x: b.x, y: b.y, width: b.width, height: b.height, big: b.big === true };
}
// Asks the page for edits it hasn't handed over yet, even in a field you're still typing in, and writes them now.
const flush = () => Promise.race([js("window.ledgerFlush ? window.ledgerFlush() : null"), new Promise((r) => setTimeout(r, 1500))]).then((j) => { if (typeof j === "string") core.save(j); });
const loadPage = () => { hidePanel(); panelUrl = ""; return win.loadURL(HOME).catch(oops); };
const bring = (cmd) => { if (!win || win.isDestroyed()) return; if (win.isMinimized()) win.restore(); win.show(); win.focus(); if (cmd) command(cmd); }, command = (cmd) => tell("ledgerCommand", cmd);
// The icon next to the clock: today's money, the month, and what's left to do. Only the logo shows until you click it.
function corner(b) {
  if (b.on !== true) { if (tray) tray.destroy(); tray = null; return; }
  if (!tray) { tray = new Tray(nativeImage.createFromPath(file("page", "icon.png")).resize({ width: 32, height: 32, quality: "best" })); tray.setToolTip(NAME); tray.on("click", () => bring()); }
  const L = (x) => Array.isArray(x) ? x.filter((t) => typeof t === "string") : [], info = L(b.info), todo = L(b.todo), more = Number(b.more) || 0, line = (label, cmd) => ({ label: label.replace(/&/g, "&&"), click: () => bring(cmd) }), gap = { type: "separator" };
  tray.setContextMenu(Menu.buildFromTemplate([...info.map((t) => ({ label: t.replace(/&/g, "&&"), enabled: false })), ...(info.length ? [gap] : []), ...(todo.length ? [{ label: "To do", enabled: false }, ...todo.map((t, i) => line(t, `bar:${i}`)), ...(more > 0 ? [line(`${more} more`, "go:overview")] : []), gap] : []), line("Add videos to Studio…", "studioAdd"), line("Log payment…", "newPayment"), line("Search…", "find"), gap, line(`Open ${NAME}`, ""), { label: `Quit ${NAME}`, click: () => app.quit() }]));
}
// Windows shows no menu bar here (Alt does nothing), but its shortcuts work.
function shortcuts() {
  const go = (label, accelerator, cmd) => ({ label, accelerator, click: () => command(cmd) }), pages = [["Home", "overview"], ["Studio", "studio"], ["Videos", "analytics"], ["Campaigns", "campaigns"], ["Calendar", "plan"], ["Earnings", "earnings"], ["Auto-DMs", "dms"]];
  return Menu.buildFromTemplate([
    { label: "File", submenu: [go("New Campaign", "Ctrl+N", "newCampaign"), go("Log Post", "Ctrl+Shift+P", "newPost"), go("Log Payment", "Ctrl+Shift+Y", "newPayment"), go("Export Backup…", "Ctrl+Shift+E", "exportJSON"), go("Import Backup…", "Ctrl+Shift+I", "importJSON"), go("Settings…", "Ctrl+,", "settings"), { role: "quit", accelerator: "Ctrl+Q" }] },
    { label: "Edit", submenu: ["undo", "redo", "cut", "copy", "paste", "selectAll"].map((role) => ({ role })) },
    { label: "View", submenu: [{ label: "Reload", accelerator: "Ctrl+R", click: () => flush().then(loadPage) }, { role: "togglefullscreen" }] },
    { label: "Go", submenu: [go("Search…", "Ctrl+K", "find"), go("Back", "Ctrl+[", "back"), ...pages.map(([t, v], i) => go(t, `Ctrl+${i + 1}`, `go:${v}`))] }, { label: "Window", submenu: [{ role: "close", accelerator: "Ctrl+W" }, { role: "minimize", accelerator: "Ctrl+M" }] },
  ]);
}
function start() {
  fs.mkdirSync(core.BACKUPS, { recursive: true }); protocol.handle("ledger-app", (q) => { try { return serve(q); } catch (e) { oops(e); return new Response(null, { status: 500 }); } });
  const may = (p) => ["clipboard-sanitized-write", "fullscreen"].includes(p); session.defaultSession.setPermissionRequestHandler((_w, p, cb) => cb(may(p))); session.defaultSession.setPermissionCheckHandler((_w, p) => may(p));
  dark = core.load().dark; const { big, ...where } = place(); nativeTheme.themeSource = dark ? "dark" : "light"; Menu.setApplicationMenu(shortcuts());
  win = new BrowserWindow({ ...where, minWidth: MIN.width, minHeight: MIN.height, show: false, title: NAME, icon: file("page", "icon.png"), backgroundColor: dark ? DARK : LIGHT, titleBarStyle: "hidden", ...(WIN ? { titleBarOverlay: overlay() } : {}), webPreferences: { preload: file("preload.js"), sandbox: true, contextIsolation: true, nodeIntegration: false, backgroundThrottling: false, spellcheck: true } });
  win.setMenuBarVisibility(false); if (big) win.maximize(); guard(win.webContents); win.once("ready-to-show", () => process.env.UGC_LEDGER_TEST ? win.showInactive() : win.show()); win.on("resize", size); win.on("page-title-updated", (e) => e.preventDefault());
  win.on("close", (e) => {
    try { core.writeAtomic(PLACE, JSON.stringify({ ...win.getNormalBounds(), big: win.isMaximized() })); } catch {} if (ready) return; e.preventDefault();
    flush().finally(() => { ready = true; core.stopAll(); if (tray) tray.destroy(); if (worker && !worker.isDestroyed()) worker.destroy(); app.quit(); });
  });
  win.on("query-session-end", () => { flush(); }); win.webContents.on("render-process-gone", (_e, d) => { if (d.reason !== "clean-exit" && !ready) loadPage(); });
  win.webContents.on("context-menu", (_e, p) => {   // cut, copy and paste with the right button, and spelling
    const items = [...p.dictionarySuggestions.slice(0, 5).map((s) => ({ label: s, click: () => win.webContents.replaceMisspelling(s) })), ...(p.dictionarySuggestions.length ? [{ type: "separator" }] : []), ...(p.isEditable ? [{ role: "cut", enabled: p.editFlags.canCut }] : []), ...(p.isEditable || p.selectionText ? [{ role: "copy", enabled: p.editFlags.canCopy }] : []), ...(p.isEditable ? [{ role: "paste", enabled: p.editFlags.canPaste }, { role: "selectAll" }] : [])];
    if (items.length) Menu.buildFromTemplate(items).popup({ window: win });
  });
  // Keeps your numbers coming in while the window is covered, and right after the computer wakes. See ledgerTick in the page.
  setInterval(() => tell("ledgerTick"), 60e3); powerMonitor.on("resume", () => setTimeout(() => tell("ledgerTick"), 15e3)); loadPage();
}
if (!app.requestSingleInstanceLock()) app.quit(); else { app.on("second-instance", () => bring()); app.on("window-all-closed", () => app.quit()); app.on("will-quit", () => core.stopAll()); app.whenReady().then(start); }
