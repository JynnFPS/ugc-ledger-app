// Paths, saving, running programs, and the secrets store. Shared by the other files.
const fs = require("node:fs"), os = require("node:os"), path = require("node:path"), { spawn, execFileSync } = require("node:child_process");
const WIN = process.platform === "win32";

// UGC_LEDGER_TRY=name opens the app with its own empty data and accounts, to try it as a new person.
const TRY = /^[A-Za-z0-9]{1,19}$/.test(process.env.UGC_LEDGER_TRY || "") ? process.env.UGC_LEDGER_TRY : "";
const APPDATA = process.env.APPDATA || (WIN ? path.join(os.homedir(), "AppData", "Roaming") : path.join(os.homedir(), ".config"));
const SUPPORT = path.join(APPDATA, "UGC Ledger" + (TRY ? ` (try ${TRY})` : ""));
const DATA = path.join(SUPPORT, "data.json"), BACKUPS = path.join(SUPPORT, "backups");

const two = (n) => String(n).padStart(2, "0");
const day = (d = new Date()) => `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`;
const stamp = (d = new Date()) => `${day(d)}-${two(d.getHours())}${two(d.getMinutes())}${two(d.getSeconds())}`;
const isObj = (x) => !!x && typeof x === "object" && !Array.isArray(x);
const str = (x, n = 1e9) => typeof x === "string" ? x.slice(0, n) : "";
// Some ids are too long for a JavaScript number, so those stay as text.
const parse = (t) => { try { return JSON.parse(t, (k, v, c) => typeof v === "number" && !Number.isSafeInteger(v) && c && /^-?\d+$/.test(c.source) ? c.source : v); } catch { return undefined; } };

// ~ is your user folder. The page only ever sees paths with forward slashes.
const expand = (p) => /^~(?=$|[\\/])/.test(p) ? path.join(os.homedir(), p.slice(1)) : p;
const show = (p) => WIN ? p.replace(/\\/g, "/") : p;
const isDir = (p) => { try { return fs.statSync(p).isDirectory(); } catch { return false; } };
const isFile = (p) => { try { return fs.statSync(p).isFile(); } catch { return false; } };
const real = (p) => { try { return fs.realpathSync.native(p); } catch { return path.resolve(p); } };
const same = (a, b) => WIN ? a.toLowerCase() === b.toLowerCase() : a === b;
// Whether `p` is somewhere inside `dir` (both already real paths).
const inside = (dir, p) => { const r = path.relative(dir, p); return !!r && r !== ".." && !r.startsWith(".." + path.sep) && !path.isAbsolute(r); };

function writeAtomic(file, data) {
  const tmp = `${file}.${process.pid}.tmp`;
  const fd = fs.openSync(tmp, "w"); try { fs.writeFileSync(fd, data); fs.fsyncSync(fd); } finally { fs.closeSync(fd); }
  // Antivirus and backup programs can hold a file for a moment on Windows.
  for (let i = 0; ; i++) {
    try { fs.renameSync(tmp, file); return; }
    catch (e) { if (i >= 8 || !["EPERM", "EACCES", "EBUSY"].includes(e.code)) { fs.rmSync(tmp, { force: true }); throw e; } Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 25 * (i + 1)); }
  }
}

/* ---------- your data ---------- */
const ledger = (t) => { const o = t ? parse(t) : null; return isObj(o) ? o : null; };
function prune(prefix, keep) {
  try { fs.readdirSync(BACKUPS).filter((f) => f.startsWith(prefix)).sort().reverse().slice(keep).forEach((f) => fs.rmSync(path.join(BACKUPS, f), { force: true })); } catch {}
}
// The saved data as text. A damaged data.json is set aside and the newest good daily backup is used, so a bad
// file can never make the app start empty and save over your data.
function load() {
  let files = []; try { files = fs.readdirSync(BACKUPS).filter((f) => /^data-.*\.json$/.test(f)).sort().reverse().map((f) => path.join(BACKUPS, f)); } catch {}
  for (const f of [DATA, ...files]) {
    let t; try { t = fs.readFileSync(f, "utf8"); } catch (e) {
      if (f === DATA && e.code !== "ENOENT") throw e;   // there, but it can't be read right now: never go on with older data
      continue;
    }
    const o = ledger(t); if (o) return { json: t, dark: isObj(o.settings) && o.settings.theme === "dark" };
    if (f === DATA) try { fs.renameSync(DATA, path.join(SUPPORT, `data.damaged-${stamp()}.json`)); } catch {}
  }
  return { json: "null", dark: false };
}
function save(json) {
  if (typeof json !== "string" || !ledger(json)) return false;
  try {
    fs.mkdirSync(BACKUPS, { recursive: true });
    const daily = path.join(BACKUPS, `data-${day()}.json`);   // as it was before the first change that day
    if (!fs.existsSync(daily) && isFile(DATA)) { const old = fs.readFileSync(DATA, "utf8"); if (ledger(old)) { writeAtomic(daily, old); prune("data-", 30); } }
    writeAtomic(DATA, json); return true;
  } catch (e) { console.error("couldn't save:", e.message); return false; }
}
function snapshot(reason) {
  const name = str(reason).replace(/[^A-Za-z-]/g, "").slice(0, 20);
  try { const old = fs.readFileSync(DATA, "utf8"); if (name && ledger(old)) { writeAtomic(path.join(BACKUPS, `before-${name}-${stamp()}.json`), old); prune("before-", 20); } } catch {}
}

/* ---------- programs ---------- */
// Where command-line tools usually live, then your PATH.
function pathDirs() {
  const home = os.homedir(), env = (process.env.PATH || process.env.Path || "").split(path.delimiter).filter(Boolean);
  return [path.join(home, ".local", "bin"), ...(WIN ? [path.join(APPDATA, "npm"), path.join(process.env.ProgramFiles || "C:\\Program Files", "nodejs")] : ["/opt/homebrew/bin", "/usr/local/bin"]), ...env];
}
const findTool = (name) => { for (const d of pathDirs()) for (const e of WIN ? [".exe"] : [""]) { const p = path.join(d, name + e); if (isFile(p)) return p; } return ""; };
// Claude Code as a program plus the arguments that come first. npm installs a .cmd file, which can't be given
// text safely, so what it points at is run directly.
function findClaude() {
  const exe = findTool("claude"); if (exe) return { cmd: exe, pre: [], env: {} };
  if (!WIN) return null;
  for (const d of pathDirs()) {
    if (!isFile(path.join(d, "claude.cmd"))) continue;
    const pkg = path.join(d, "node_modules", "@anthropic-ai", "claude-code"); let bin;
    try { bin = JSON.parse(fs.readFileSync(path.join(pkg, "package.json"), "utf8")).bin; } catch { continue; }
    const to = path.join(pkg, typeof bin === "string" ? bin : (bin && bin.claude) || "cli.js"); if (!isFile(to)) continue;
    if (/\.exe$/i.test(to)) return { cmd: to, pre: [], env: {} };
    const node = findTool("node"); return node ? { cmd: node, pre: [to], env: {} } : { cmd: process.execPath, pre: [to], env: { ELECTRON_RUN_AS_NODE: "1" } };
  }
  return null;
}
function toolEnv(more = {}) {
  const env = { ...process.env };
  // Opened from a Claude Code session, the app would hand that session's own settings to the editor's Claude.
  if (env.CLAUDECODE) for (const k of Object.keys(env)) if (/^(CLAUDE|ANTHROPIC_)/.test(k)) delete env[k];
  delete env.ELECTRON_RUN_AS_NODE;
  const p = pathDirs().join(path.delimiter); for (const k of Object.keys(env)) if (k.toUpperCase() === "PATH") delete env[k];
  return { ...env, PATH: p, ...more };
}
const running = new Set();
// Runs a program without a shell. `line` gets each line it prints; done(code, everything it printed, its errors, whether it was stopped).
function run(cmd, args, { cwd, env, input, line, done }) {
  let p; try { p = spawn(cmd, args, { cwd, env: env || toolEnv(), windowsHide: true, stdio: ["pipe", "pipe", "pipe"] }); } catch (e) { done(-1, "", e.message, false); return null; }
  let out = "", err = "", rest = "", over = false; running.add(p);
  p.stdout.setEncoding("utf8"); p.stderr.setEncoding("utf8");
  p.stdout.on("data", (d) => { out += d; if (!line) return; rest += d; const l = rest.split("\n"); rest = l.pop(); l.forEach((x) => line(x.replace(/\r$/, ""))); });
  p.stderr.on("data", (d) => { if (err.length < 8000) err += d; });
  const end = (code, e) => { if (over) return; over = true; running.delete(p); if (line && rest) line(rest); done(code ?? -1, out, e || err, !!p.stopped); };
  p.on("error", (e) => end(-1, e.message)); p.on("close", (c) => end(c));
  p.stdin.on("error", () => {}); p.stdin.end(input ?? "");
  return p;
}
// Stops a program and whatever it started.
function stop(p) {
  if (!p || p.exitCode !== null || p.stopped) return; p.stopped = true;
  if (WIN) { try { execFileSync("taskkill", ["/pid", String(p.pid), "/T", "/F"], { windowsHide: true, stdio: "ignore" }); return; } catch {} }
  p.kill();
}
const stopAll = () => running.forEach(stop);

/* ---------- sign-ins ---------- */
// Encrypted by Windows for your user account (safeStorage), in a file of their own: never in data.json or its backups.
const SECRETS = path.join(SUPPORT, "sign-ins.json");
let box = null, locked = false;
function secrets() {
  if (box) return box; locked = false;
  try { box = JSON.parse(fs.readFileSync(SECRETS, "utf8")); } catch (e) { if (e.code !== "ENOENT") { if (e instanceof SyntaxError) try { fs.renameSync(SECRETS, SECRETS + ".damaged-" + stamp()); } catch {} else { locked = true; return {}; } } box = {}; }
  return isObj(box) ? box : (box = {});
}
const Secret = {
  read(k) { const s = secrets()[k]; if (!s) return null; try { return JSON.parse(require("electron").safeStorage.decryptString(Buffer.from(s, "base64"))); } catch { locked = true; return null; } },
  write(k, v) {
    const all = { ...secrets() }; if (locked && !box) return false;
    const { safeStorage } = require("electron"); if (v == null) delete all[k]; else { if (!safeStorage.isEncryptionAvailable()) return false; all[k] = safeStorage.encryptString(JSON.stringify(v)).toString("base64"); }
    try { fs.mkdirSync(SUPPORT, { recursive: true }); writeAtomic(SECRETS, JSON.stringify(all)); box = all; return true; } catch { return false; }
  },
  get locked() { return locked; }, again() { box = null; locked = false; },
};

module.exports = { WIN, TRY, SUPPORT, DATA, BACKUPS, APPDATA, day, stamp, isObj, str, parse, expand, show, isDir, isFile, real, same, inside, writeAtomic, load, save, snapshot, ledger, findTool, findClaude, toolEnv, run, stop, stopAll, Secret };
