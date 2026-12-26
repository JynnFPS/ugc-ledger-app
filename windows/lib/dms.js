// Talks to your auto-DM server: its numbers, your automations, the phone page, and posting. A port of DMs.swift and
// the server half of Tools.swift. The page never sees the server's password or its session value, and only the
// requests listed here can be made.
const fs = require("node:fs"), path = require("node:path"), crypto = require("node:crypto"), https = require("node:https"), http = require("node:http");
const { Secret, parse, isObj, str, expand, isFile, isDir, findTool, run, stop } = require("./core");
const KEY = "dm.server";

const url = (s) => { try { return new URL(s); } catch { return null; } };
// Only an https address, or the server on this computer.
const allowed = (u) => !!u && ((u.protocol === "https:" && !!u.hostname) || (u.protocol === "http:" && ["127.0.0.1", "localhost"].includes(u.hostname) && !!u.port));
const session = (password) => crypto.createHmac("sha256", password).update("dashboard-session").digest("hex");
// The password in a local server's own .env, read the way dotenv does for simple lines.
function envValue(dir, name) {
  let t = ""; try { t = fs.readFileSync(path.join(dir, ".env"), "utf8"); } catch { return ""; }
  for (const l of t.split(/\r?\n/)) {
    const m = l.trim().replace(/^export /, "").match(new RegExp(`^${name}\\s*=\\s*(.*)$`)); if (!m) continue;
    const q = m[1].match(/^(["'`])(.*?)\1/); return q ? q[2] : m[1].split(" #")[0].trim();
  }
  return "";
}
function tokenFor(u, dir) {
  const s = Secret.read(KEY); if (s && s.origin === u.origin) return s.token;
  const p = dir ? envValue(dir, "DASHBOARD_PASSWORD") : ""; return p ? session(p) : "";
}
// {code, data, error}. Redirects aren't followed, so the session only ever goes to the address you set.
async function ask(m, method, where, body) {
  const base = url(m.url); if (!allowed(base)) return { code: 0, error: "" };
  const token = tokenFor(base, expand(str(m.dir))); if (!token) return { code: -1 };
  try {
    const r = await fetch(new URL(where, base.origin), { method, redirect: "manual", body, signal: AbortSignal.timeout(20000), headers: { Cookie: `autodm_session=${token}`, ...(body ? { "Content-Type": "application/json" } : {}) } });
    return { code: r.status, data: parse(await r.text()) };
  } catch (e) { return { code: 0, error: e.name === "TimeoutError" ? "Your server took too long to answer." : "Couldn't reach your server. Check your internet connection." }; }
}
const CHANGED = "Your server's password has changed. Connect it again in Settings, under DMs.", ok = (c) => c >= 200 && c < 300;
// [answer, what went wrong] in the page's words
async function call(m, method, where, body) {
  const r = await ask(m, method, where, body), said = isObj(r.data) ? str(r.data.error) : ""; let e = "";
  if (r.code === -1) e = "Connect your server again: open DMs and enter its password."; else if (r.error != null && !r.code) e = r.error || "Your server's address isn't set.";
  else if (r.code === 401) e = CHANGED; else if (r.code >= 400 && said && where.startsWith("/api/ledger/publish")) e = said.slice(0, 240); else if (r.code === 404) e = "Your DM server needs its update first.";
  else if (r.code === 400 && said) e = said.slice(0, 200); else if (!ok(r.code)) e = `It answered with an error (${r.code}).`; else if (method !== "PUT" && r.code !== 204 && !isObj(r.data)) e = "Its answer couldn't be read.";
  return [e ? null : isObj(r.data) ? r.data : {}, e || undefined];
}
// The same for the DMs page: answers can be lists, and the server's own words are used when it says no.
async function read(m, method, where, body) {
  const r = await ask(m, method, where, body), no = !ok(r.code) && isObj(r.data) ? r.data : null; let e = "";
  if (r.code === -1) e = "Connect your server again in Settings, under DMs."; else if (r.error != null && !r.code) e = r.error || "Your server's address isn't set."; else if (r.code === 401) e = CHANGED;
  else if (no && Array.isArray(no.errors) && no.errors.length) e = no.errors.join(". ").slice(0, 600); else if (no && no.error) e = str(no.error, 300); else if (!ok(r.code)) e = `Your server answered with an error (${r.code}).`; else if (r.data === undefined) e = "Your server's answer couldn't be read.";
  return [e ? undefined : r.data, e || undefined, no];
}
const account = (m) => /^\d{1,40}$/.test(m.account || "") ? m.account : "";
function readPath(m) {
  if (m.what === "accounts") return "/api/accounts"; const id = account(m); if (!id || !["stats", "config", "media", "ab"].includes(m.what)) return "";
  return `/api/${m.what}?account=${id}` + (m.what === "stats" ? `&days=${Math.min(30, Math.max(1, Math.trunc(Number(m.days)) || 1))}` : "");
}

// emit(event) answers the page; social is the linked accounts (social.js)
module.exports = function dms({ emit, social }) {
  let local = null, log = []; const uploads = new Map();
  const later = (kind, extra = {}) => ([o, error]) => emit({ ...(o || {}), ...extra, kind, error });

  async function status(m) {
    const dir = expand(str(m.dir)), port = Number(envValue(dir, "PORT")) || 3000; let up = false;
    try { await fetch(`http://127.0.0.1:${port}/login`, { redirect: "manual", signal: AbortSignal.timeout(1500) }); up = true; } catch {}
    emit({ kind: "dm", server: isFile(path.join(dir, "server.js")), modules: isDir(path.join(dir, "node_modules")), env: isFile(path.join(dir, ".env")), port, up, ours: !!local, node: !!findTool("node"), log: log.slice(-80) });
  }
  function start(m) {
    const dir = expand(str(m.dir)), node = findTool("node"); if (local) { status(m); return; }
    if (!isFile(path.join(dir, "server.js"))) { emit({ kind: "dm", error: `No server.js in ${dir}. Check the folder in Settings.` }); return; }
    if (!node) { emit({ kind: "dm", error: "Couldn't find Node.js. Install it from nodejs.org, then try again." }); return; }
    log = []; const add = (l) => { log.push(l.slice(0, 400)); if (log.length > 300) log.shift(); };
    local = run(node, ["server.js"], { cwd: dir, line: add, done: (code, _o, err) => { local = null; if (err && code) add(err.slice(-400)); add(`— stopped (exit ${code}) —`); status(m); } });
    setTimeout(() => status(m), 1200);
  }
  // {url, password}: checks both with the server, then remembers its session value (not the password).
  async function pair(m) {
    const no = (error, field) => emit({ kind: "dmPaired", error, field }), raw = str(m.url).trim(), u = url(raw.includes("://") ? raw : "https://" + raw), password = str(m.password);
    if (!allowed(u) || !(u.hostname.includes(".") || u.hostname === "localhost")) return no("That doesn't look like a web address. It usually ends in .up.railway.app", "url");
    if (!password) return no("Type the password you chose for your server.", "password");
    const token = session(password); let r, o; try { r = await fetch(u.origin + "/api/ledger", { redirect: "manual", signal: AbortSignal.timeout(20000), headers: { Cookie: `autodm_session=${token}` } }); o = parse(await r.text()); } catch { return no("Nothing answered at that address. Check it for typos, and that Railway shows your server as Active.", "url"); }
    if (r.status === 401) return no("Your server answered, but that isn't its password.", "password");
    if (r.status === 503) return no("Your server has no password yet. On Railway, open its Variables and add DASHBOARD_PASSWORD.", "password");
    if (r.status === 502) return no("Your server is still starting. Wait a minute, then try again.", "url");
    if (r.status !== 200 || !isObj(o) || !Array.isArray(o.accounts)) return no("There's a website at that address, but it isn't an auto-DM server.", "url");
    if (!Secret.write(KEY, { origin: u.origin, token })) return no("Windows wouldn't save it. Try again.", "password");
    emit({ kind: "dmPaired", url: u.origin });
  }
  // Saves the job on your server, then uploads the video to it. Already uploaded: only its time and caption change.
  async function send(m, file) {
    const id = str(m.id), say = (x) => emit({ ...x, kind: "studio", id, type: "job" }); if (!/^[A-Za-z0-9_-]{6,64}$/.test(id) || uploads.has(id)) return;
    if (!file) { say({ status: "failed", error: "That video isn't in your editing folder any more." }); return; }
    const up = { stop: () => { up.stopped = true; } }; uploads.set(id, up);
    try {
      const [o, err] = await call(m, "POST", "/api/ledger/publish", JSON.stringify({ id, account: str(m.account), caption: str(m.caption), cover: Number(m.cover) || 0, due: Number(m.due) || 0, trial: str(m.trial) }));
      if (up.stopped) return; if (err) { say({ status: "failed", error: err }); return; }
      // A server from before trial reels would post it to everyone: take it back while it still has no video.
      if (m.trial && o.trial !== m.trial) { call(m, "DELETE", `/api/ledger/publish/${id}`); say({ status: "failed", error: "Your DM server needs its update before it can post trial reels. Nothing was posted." }); return; }
      if (o.status === "queued") { say(o); return; }
      say({ status: "uploading" }); const u = url(m.url), size = fs.statSync(file).size;
      const [code, text] = await new Promise((done, bad) => {
        const q = (u.protocol === "https:" ? https : http).request(new URL(`/api/ledger/publish/${id}/video`, u.origin), { method: "PUT", timeout: 1200e3, headers: { Cookie: `autodm_session=${tokenFor(u, expand(str(m.dir)))}`, "Content-Type": "video/mp4", "Content-Length": size } }, (r) => { let t = ""; r.setEncoding("utf8"); r.on("data", (d) => t += d); r.on("end", () => done([r.statusCode, t])); r.on("error", bad); });
        const f = fs.createReadStream(file); f.on("error", bad); q.on("error", bad); q.on("timeout", () => q.destroy(new Error("The upload took too long."))); f.pipe(q); up.stop = () => { up.stopped = true; f.destroy(); q.destroy(); bad(new Error("stopped")); };
      });
      const a = parse(text); if (code === 200) say(isObj(a) ? a : {}); else say({ status: "failed", error: str(isObj(a) && a.error, 240) || `The upload stopped (${code}).` });
    } catch (e) { if (!up.stopped) say({ status: "failed", error: str(e.message, 240) }); } finally { uploads.delete(id); }
  }

  const summary = (key, kind, where) => (m) => { const v = parse(str(m.json)); if (v !== undefined) call(m, "PUT", where, JSON.stringify({ [key]: v })).then(([, error]) => emit({ kind, error })); };
  return {
    ops: {
      dmStatus: status, dmStart: start, dmStop: () => stop(local), dmPair: pair, dmUnpair: () => { Secret.write(KEY, null); emit({ kind: "dmUnpaired" }); },
      dmLedger: (m) => call(m, "GET", "/api/ledger").then(later("dmLedger")),
      pubList: (m) => call(m, "GET", "/api/ledger/publish").then(later("pubList")),
      phonePush: summary("summary", "phone", "/api/ledger/phone"), kitPush: summary("kit", "kit", "/api/ledger/kit"),
      dmRead: (m) => { const p = readPath(m); if (p) read(m, "GET", p).then(([data, error]) => emit({ kind: "dmGot", what: m.what, account: str(m.account), key: str(m.key), from: str(m.url), data, error })); },
      dmSave: (m) => { const id = account(m); if (id && str(m.json).length < 400000 && isObj(parse(str(m.json)))) read(m, "PUT", `/api/config?account=${id}`, m.json).then(([data, error]) => emit({ kind: "dmSaved", account: id, from: str(m.url), data, error })); },
      dmToken: (m) => { if (m.token) read(m, "POST", "/api/accounts", JSON.stringify({ token: m.token, igId: str(m.igId) })).then(([d, error, no]) => emit({ kind: "dmTokened", account: str(d && d.ig_id), name: str(d && d.username), needId: !!(no && no.needId), error })); },
      // Reads an account's views with the sign-in your server already has, so it's only pasted once.
      dmShare: (m) => { const id = account(m); if (id) call(m, "GET", `/api/ledger/share/${id}`).then(([o, err]) => { if (!o || !o.access) emit({ kind: "dmShared", account: id, error: err ? (err.includes("needs its update") ? "That account isn't on your server any more. Add it again there." : err) : "Your server didn't share that account." }); else social.adopt("instagram", { access: o.access, refresh: null, expires: Date.now() + (Number(o.expires_in) || 5184000) * 1000, issued: Date.now(), userId: id, name: o.name || null, via: m.url }); }); },
      // Puts a connected Instagram account on your server. The sign-in goes straight there; the page never sees it.
      dmAdd: (m) => { const id = account(m); if (!id) return; const token = social.token(id); if (!token) { emit({ kind: "dmAdded", account: id, error: "Connect this Instagram account again first." }); return; } call(m, "POST", "/api/accounts", JSON.stringify({ token, igId: id })).then(([o, error]) => emit({ kind: "dmAdded", account: id, name: str(o && o.username), error })); },
      pubCancel: (m) => { if (!/^[A-Za-z0-9_-]{6,64}$/.test(m.id || "")) return; const u = uploads.get(m.id); if (u) u.stop(); call(m, "DELETE", `/api/ledger/publish/${m.id}`).then(([, text]) => emit({ kind: "studio", id: m.id, type: "taken", text })); },
    }, send, allowed, tokenFor, session,
  };
};
module.exports.session = session; module.exports.allowed = allowed; module.exports.readPath = readPath; module.exports.envValue = envValue;
