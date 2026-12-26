// Runs Claude Code: editing chats, one-off questions, and what "Is everything working?" can see. A port of the
// Claude half of Tools.swift. Prompts go in through the program's input, never through a shell.
const fs = require("node:fs"), os = require("node:os"), path = require("node:path");
const { WIN, APPDATA, Secret, parse, isObj, str, expand, show, isDir, isFile, real, same, inside, findClaude, toolEnv, run, stop } = require("./core");
const NONE = "Couldn't find the claude command. Install Claude Code, then try again.", QUIET = "Claude didn't answer. Open Claude Code once to check you're signed in.";
const SKILL = path.join(os.homedir(), ".claude", "skills", "ugc-editor"), ID = /^[A-Za-z0-9-]{8,64}$/;
// The video editor's own Python. It isn't made for Windows yet, so this is only there if someone set it up.
function editor() { const repo = path.dirname(real(SKILL)), py = path.join(repo, ".venv", WIN ? "Scripts/python.exe" : "bin/python"); return isFile(path.join(SKILL, "SKILL.md")) && isFile(py) ? py : ""; }

module.exports = function claude({ emit, openTerminal, notes }) {
  const edits = new Map(), asks = new Map(), askDir = path.join(os.tmpdir(), "ugc-ledger-ask");
  const start = (args, o) => { const c = findClaude(); return c ? run(c.cmd, [...c.pre, ...args], { ...o, env: toolEnv(c.env) }) : null; };

  function edit(m) {
    const cid = str(m.cid), bad = (text) => emit({ kind: "edit", cid, type: "error", text }); if (!cid || !m.prompt) return;
    if (edits.has(cid)) return bad("This campaign's editor is still working. Wait for it or press Stop."); if (!findClaude()) return bad(NONE);
    const root = real(expand(str(m.root) || "~")), cwd = m.cwd ? real(expand(m.cwd)) : root;
    if (!same(cwd, root) && !inside(root, cwd)) return bad("That chat's folder isn't inside your editing folder."); if (!isDir(cwd)) return bad(`The folder ${cwd} doesn't exist. Change it in Settings.`);
    const args = ["-p", "--output-format", "stream-json", "--verbose"], tools = str(m.allowedTools).trim(); if (tools) args.push("--allowedTools", tools);
    if (["default", "acceptEdits", "plan"].includes(m.permissionMode)) args.push("--permission-mode", m.permissionMode); if (/^[A-Za-z0-9._-]{1,40}$/.test(m.model || "")) args.push("--model", m.model);
    if (ID.test(m.session || "")) args.push("--resume", m.session); else if (ID.test(m.forkFrom || "")) args.push("--resume", m.forkFrom, "--fork-session");   // a copy of your chat, never the chat itself
    const p = start(args, { cwd, input: m.prompt, line: (l) => heard(cid, l), done: (code, _o, err, stopped) => { edits.delete(cid); emit({ kind: "edit", cid, type: "exit", code, ...(stopped ? { stopped: true } : {}), ...(code && err ? { text: err.slice(-1500) } : {}) }); } });
    if (p) { edits.set(cid, p); emit({ kind: "edit", cid, type: "start" }); }
  }
  // One line of what Claude prints, boiled down to what the chat shows.
  function heard(cid, line) {
    const o = parse(line); if (!isObj(o)) return; const say = (x) => emit({ kind: "edit", cid, ...x });
    if (o.type === "system" && o.subtype === "init" && o.session_id) say({ type: "session", session: o.session_id });
    if (o.type === "assistant") for (const c of (o.message && o.message.content) || []) {
      if (c.type === "text" && str(c.text).trim()) say({ type: "text", text: c.text.slice(0, 6000) });
      if (c.type === "tool_use") { const i = c.input || {}; say({ type: "tool", name: c.name || "tool", text: String(i.description || i.command || i.file_path || i.skill || i.pattern || "").slice(0, 300) }); }
    }
    if (o.type === "result") say({ type: "result", error: !!o.is_error, ...(o.session_id ? { session: o.session_id } : {}), ...(o.total_cost_usd != null ? { cost: o.total_cost_usd } : {}), ...(o.duration_ms != null ? { seconds: Math.trunc(o.duration_ms / 1000) } : {}), ...(o.is_error && o.result ? { text: str(o.result, 2000) } : {}) });
  }
  // One question, answered as fields. It has no tools, no settings and an empty folder, so text inside a brief or a
  // video can't make it do anything. Resolves to {data}, {stopped} or {error}.
  function question(key, { system, prompt, schema, content }) {
    if (asks.has(key) || !system || !schema) return Promise.resolve(null); if (!findClaude()) return Promise.resolve({ error: NONE });
    fs.mkdirSync(askDir, { recursive: true }); const f = path.join(askDir, `system-${process.pid}-${asks.size}-${Date.now()}.txt`); fs.writeFileSync(f, system);
    const args = ["-p", ...(content ? ["--input-format", "stream-json", "--output-format", "stream-json", "--verbose"] : ["--output-format", "json"]), "--tools", "", "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence", "--system-prompt-file", f, "--json-schema", schema];
    return new Promise((end) => {
      let timer; const p = start(args, { cwd: askDir, input: content ? JSON.stringify({ type: "user", message: { role: "user", content } }) + "\n" : prompt, done: (code, out, err, stopped) => {
        clearTimeout(timer); asks.delete(key); fs.rm(f, { force: true }, () => {});
        const o = content ? out.split("\n").map(parse).filter((x) => isObj(x) && x.type === "result").pop() : parse(out);
        end(isObj(o) && isObj(o.structured_output) && !o.is_error ? { data: o.structured_output } : stopped ? { stopped: true } : { error: (str(o && o.result) || QUIET).slice(0, 300) });
      } });
      if (p) { asks.set(key, p); timer = setTimeout(() => stop(p), 300e3); }
    });
  }
  function health(m) {
    const root = expand(str(m.root)), done = (signedIn) => emit({ kind: "health", claude: !!findClaude(), signedIn, skill: !!editor(), root: !!m.root && isDir(root), keychain: (Secret.read("dm.server"), !Secret.locked), notes: notes() });
    let over = false; const once = (x) => { if (!over) { over = true; done(x); } }, p = start(["auth", "status"], { done: (_c, out) => { const o = parse(out); once(isObj(o) && o.loggedIn === true); } });   // only yes or no goes to the page
    if (!p) once(false); else setTimeout(() => stop(p), 20e3);
  }
  // Your client chats from the Claude app's sidebar, so an edit can carry on from one. Only read.
  function chats(m) {
    const root = real(expand(str(m.root))), base = path.join(APPDATA, "Claude", "claude-code-sessions"), best = new Map(); let files = [], folders = [];
    try { folders = fs.readdirSync(root); } catch {} try { files = fs.readdirSync(base, { recursive: true }).filter((f) => /^local_.*\.json$/.test(path.basename(f))).slice(0, 2000); } catch {}
    for (const f of m.root ? files : []) {
      let d; try { const at = path.join(base, f); if (fs.statSync(at).size > 4e6) continue; d = JSON.parse(fs.readFileSync(at, "utf8")); } catch { continue; } if (!isObj(d) || d.isArchived === true) continue;
      const cwd = path.resolve(str(d.cwd) || "."), title = str(d.title).trim(), key = title.toLowerCase(), cli = d.lastAssistantCliSessionId || d.cliSessionId || "", last = Number(d.lastActivityAt) || 0;
      if (!title || !(same(cwd, root) || inside(root, cwd)) || !(isObj(d.spawnedFrom) || folders.some((x) => x.toLowerCase() === key)) || !ID.test(cli)) continue;
      if (!isFile(path.join(os.homedir(), ".claude", "projects", cwd.replace(/[^A-Za-z0-9]/g, "-"), `${cli}.jsonl`)) || (best.get(key) || { last: -1 }).last >= last) continue;
      best.set(key, { title: title.slice(0, 80), cwd: show(cwd), cli, last, folder: same(cwd, root) ? folders.find((x) => x.toLowerCase() === key) || "" : path.basename(cwd), report: str(d.lastTurnReport, 400) });
    }
    emit({ kind: "chats", chats: [...best.values()].sort((a, b) => a.title.localeCompare(b.title)) });
  }
  // Lets Claude Code read (never change) your numbers: see mcp.js.
  function mcpAdd() {
    if (!findClaude()) { emit({ kind: "mcp", error: NONE }); return; } const o = { cwd: os.tmpdir() };
    start(["mcp", "remove", "--scope", "user", "ugc-ledger"], { ...o, done: () => start(["mcp", "add", "--scope", "user", "ugc-ledger", "-e", "ELECTRON_RUN_AS_NODE=1", "--", process.execPath, path.join(__dirname, "..", "mcp.js")], { ...o, done: (code, out, err) => emit(code ? { kind: "mcp", error: (err || out).slice(0, 200) } : { kind: "mcp", ok: true }) }) });
  }
  return {
    edits, question, editor, stopAsk: (k) => stop(asks.get(k)),
    ops: {
      edit, stopEdit: (m) => stop(edits.get(m.cid)), stopAsk: (m) => stop(asks.get(m.id)), health, chats, mcpAdd,
      ask: (m) => question(str(m.id), m).then((r) => { if (r) emit({ kind: "ask", id: m.id, ...r }); }),
      claudeLogin: () => { const c = findClaude(); if (c) openTerminal([c.cmd, ...c.pre, "auth", "login"]); else emit({ kind: "mcp", error: NONE }); },
      editorCheck: (m) => emit({ kind: "editorCheck", claude: findClaude() ? show(findClaude().cmd) : "", skill: !!editor(), root: !!m.root && isDir(expand(m.root)), running: [...edits.keys()] }),
      folders: (m) => { const root = expand(str(m.root)), skip = ["editor", "fonts", "guides", "node_modules", "instagram-auto-dm", "seo-audits"]; let L = []; try { L = fs.readdirSync(root, { withFileTypes: true }).filter((d) => d.isDirectory() && !d.name.startsWith(".") && !skip.includes(d.name)).map((d) => d.name).sort((a, b) => a.localeCompare(b)); } catch {} emit({ kind: "folders", root: show(root), folders: m.root ? L : [] }); },
    },
  };
};
