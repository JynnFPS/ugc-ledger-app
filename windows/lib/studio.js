// The Studio page's files: videos you add, their covers and frames, and what a finished one has in common with the
// ones already posted. A port of Studio.swift, Check.swift and parts of Timeline.swift.
//
// Only files inside your editing folder are ever played, graded or uploaded, and only files you picked or dropped are
// ever copied in. Pictures and sound are read by a hidden page (worker/), on this computer.
const fs = require("node:fs"), os = require("node:os"), path = require("node:path"), crypto = require("node:crypto");
const { day, parse, isObj, str, expand, show, isDir, isFile, real, inside, writeAtomic } = require("./core");
const VIDEO = /\.(mp4|mov|m4v)$/i, GONE = "That video isn't in your editing folder any more.", NO_ROOT = "Your editing folder wasn't found. Check it in Settings, under Editing.", NO_EDITOR = "Editing here isn't available on Windows yet.";
const TYPES = { ".mp4": "video/mp4", ".m4v": "video/mp4", ".mov": "video/quicktime", ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".wav": "audio/wav", ".jpg": "image/jpeg", ".png": "image/png" };

// A path the page asks for: a video that exists inside the editing folder, after following links.
function video(p, root) { if (!str(p) || !str(root)) return ""; const base = real(expand(root)), f = real(expand(p)); return path.parse(base).root !== base && inside(base, f) && VIDEO.test(f) && isFile(f) ? f : ""; }
function freeName(dir, name) {
  const ext = path.extname(name); let stem = path.basename(name, ext).replace(/[^A-Za-z0-9._-]+/g, "_").replace(/^[._-]+|[._-]+$/g, "").slice(0, 80) || "video";
  if (/^(con|prn|aux|nul|com\d|lpt\d)$/i.test(stem.split(".")[0])) stem = "file_" + stem;   // names Windows keeps for itself
  let f = path.join(dir, stem + ext); for (let n = 2; fs.existsSync(f); n++) f = path.join(dir, `${stem}_${n}${ext}`); return f;
}
// The other versions of this video in its folder: my_video_v14.mp4, my_video_v15.mp4…
function versions(f) { const m = path.parse(f).name.match(/^(.*)_v\d{1,4}$/); if (!m) return []; const dir = path.dirname(f); try { return fs.readdirSync(dir).filter((x) => VIDEO.test(x) && (path.parse(x).name.match(/^(.*)_v\d{1,4}$/) || [])[1] === m[1]).map((x) => show(path.join(dir, x))); } catch { return []; } }
const pieces = (f) => { try { const o = parse(fs.readFileSync(f.replace(/\.[^.]+$/, ".timeline.json"), "utf8")); return isObj(o) ? o : null; } catch { return null; } };
// What's said in an edit: the editor keeps each video's lines in edits/<name>/edit.txt, cut ones starting with #.
function spoken(f, root) {
  const base = real(expand(root)), stem = path.parse(f).name.replace(/_(trial\d+|hook[A-Z]|preview)$/, "");
  for (let d = path.dirname(f); inside(base, d); d = path.dirname(d)) for (const t of [path.join(d, "edits", stem, "edit.txt"), path.join(d, "edit.txt")]) try { return fs.readFileSync(t, "utf8").split(/\r?\n/).filter((l) => l && !l.startsWith("#")).join("\n").slice(0, 6000); } catch {}
  return "";
}

// emit answers the page; worker(what, args) runs in the hidden page; pick/pickFolder/reveal/play are the window's
module.exports = function studio({ emit, worker, pick, pickFolder, reveal, play, picture, question, dms, downloads }) {
  const offered = new Map(), media = new Map(), sizes = new Map(), prints = new Map();
  const say = (m, x) => emit({ kind: "studio", id: str(m.id), ...x });
  const token = (map, f) => { for (const [t, x] of map) if (x === f) return t; const t = crypto.randomUUID(); map.set(t, f); return t; };
  const link = (f) => `ledger-app://app/media/${token(media, f)}`;
  const offer = (files, at) => { const L = files.slice(0, 40).filter((f) => VIDEO.test(f) && isFile(f)); if (L.length) emit({ kind: "studioFiles", files: L.map((f) => ({ token: token(offered, f), name: path.basename(f) })), ...(at ? { x: at.x, y: at.y } : {}) }); };
  const frames = (f, times, size, q = .72) => worker("frames", { url: link(f), times, size, q });   // {secs, shots: [[t, "data:image/jpeg…"]]}

  async function add(m) {
    const bad = (text) => say(m, { type: "error", text, add: true }), src = offered.get(m.token), folder = str(m.folder); if (!src) return bad("Drop that video in again.");
    if (!m.root || !isDir(expand(m.root)) || !folder || /^\.|[\\/:*?"<>|]|\.$/.test(folder) || folder.length > 99) return bad(NO_ROOT);
    offered.delete(m.token); const home = path.join(real(expand(m.root)), folder), f = real(src); if (inside(home, f)) { say(m, { type: "added", path: show(f) }); return; }   // already there
    const dir = m.edited ? path.join(home, isDir(path.join(home, "finished videos")) ? "finished videos" : "finished", day()) : path.join(home, "raw");
    try { fs.mkdirSync(dir, { recursive: true }); const to = freeName(dir, path.basename(src)); await fs.promises.copyFile(src, to, fs.constants.COPYFILE_EXCL); say(m, { type: "added", path: show(to) }); } catch (e) { bad(`Couldn't copy ${path.basename(src)}: ${e.message}`); }
  }
  async function cover(m) {
    const f = video(m.path, m.root), which = str(m.which); if (!f) { say(m, { type: "cover", which, missing: true }); return; }
    const e = { type: "cover", which, path: show(f), secs: 0 }; try { const r = await frames(f, [Number(m.at) || -1], 360); e.secs = r.secs; if (r.shots[0]) e.data = r.shots[0][1]; } catch {} say(m, e);
  }
  // New videos in Downloads whose names came from a phone's camera. Only names and dates are read until you add one.
  function phoneLook(m) {
    let L = []; try {
      for (const n of fs.readdirSync(downloads)) { if (!VIDEO.test(n) || !/^(IMG_\d{4}\b|PXL_\d{8}|VID[_-]\d{8}|\d{8}_\d{6}\b)/i.test(n)) continue; const s = fs.statSync(path.join(downloads, n)), at = Math.max(s.birthtimeMs, 0); if (s.isFile() && s.size && at > Date.now() - 2 * 864e5) L.push({ f: path.join(downloads, n), key: `${n}|${Math.trunc(at / 1000)}`, size: s.size }); }
    } catch { emit({ kind: "phoneClips", error: "UGC Ledger couldn't look in your Downloads folder." }); return; }
    const ready = L.filter((x) => sizes.get(x.f) === x.size); sizes.clear(); L.forEach((x) => sizes.set(x.f, x.size));   // one still arriving waits until its size stops changing
    emit({ kind: "phoneClips", files: ready.sort((a, b) => a.key.localeCompare(b.key)).map((x) => ({ token: token(offered, x.f), name: path.basename(x.f), key: x.key })) }); if (ready.length < L.length) setTimeout(() => phoneLook(m), 3000).unref();
  }
  // Files that go along with a message to Claude, copied so they're still there when a later edit needs them.
  async function attAdd(m) {
    const key = str(m.key), answer = (files, error = "") => emit({ kind: "att", key, files, error }); if (!m.root || !isDir(expand(m.root))) return answer([], NO_ROOT);
    const dir = path.join(real(expand(m.root)), ".studio-files", day()), done = [], bad = []; let list = [];
    const keep = async (name, put) => { try { fs.mkdirSync(dir, { recursive: true }); const to = freeName(dir, name); await put(to); done.push(await describe(to, name)); } catch { bad.push(name); } };
    if (typeof m.data === "string") { const d = Buffer.from(m.data, "base64"); if (!d.length || m.data.length > 9e7) return answer([], "That file couldn't be read."); await keep(path.basename(str(m.name) || "pasted.png"), (to) => fs.promises.writeFile(to, d)); }
    else { list = Array.isArray(m.tokens) ? m.tokens.map((t) => { const f = offered.get(t); offered.delete(t); return f; }).filter(Boolean) : await pick("Pick images, clips, songs or documents to give Claude.", []); for (const f of list.slice(0, 20)) await keep(path.basename(f), (to) => fs.promises.copyFile(f, to)); }
    answer(done, bad.length ? `Couldn't add ${bad.join(", ")}.` : "");
  }
  async function describe(f, name) {
    const e = path.extname(f).toLowerCase(); let kind = "file", thumb = "";
    if (/^\.(png|jpe?g|gif|webp|bmp|heic|tiff?)$/.test(e)) { kind = "picture"; thumb = picture(f, 64) || ""; } else if (VIDEO.test(f)) { kind = "video"; try { thumb = (await frames(f, [.5], 64)).shots[0][1]; } catch {} } else if (/^\.(mp3|m4a|wav|aac|flac|aiff?)$/.test(e)) kind = "sound";
    return { path: show(f), name, kind, thumb };
  }
  // Frames from the first seconds and the rest, what's said, and the page's question.
  async function grade(m) {
    const what = m.as === "point" ? "point" : "grade", answer = (x) => say(m, { type: what, ...x }), f = video(m.path, m.root); if (!m.system || !m.prompt || !m.schema) return; if (!f) return answer({ text: GONE });
    let r; try { r = await frames(f, "grade", 420); } catch {} if (!r || !r.shots.length) return answer({ text: "Couldn't read that video." });
    const said = spoken(f, m.root), content = r.shots.flatMap(([t, d]) => [{ type: "text", text: `Frame at ${t.toFixed(1)} s:` }, { type: "image", source: { type: "base64", media_type: "image/jpeg", data: d.split(",")[1] } }]);
    content.push({ type: "text", text: `${m.prompt}\n\nThe video is ${Math.round(r.secs)} seconds long.` + (said ? `\n<said>\n${said}\n</said>` : "\nThere's no transcript: go by the captions you can read in the frames, and don't guess at what isn't shown.") });
    const a = await question(`${what}:${m.id}`, { system: m.system, schema: m.schema, content }); if (a) answer(a.data ? { data: a.data, heard: !!said } : a.stopped ? { stopped: true } : { text: a.error });
  }
  // What this video has in common with the last ones. What the numbers mean is decided in the page (checkSays).
  async function check(m) {
    const f = video(m.path, m.root), asked = str(m.path); if (!f) { say(m, { type: "check", path: asked, text: GONE }); return; }
    const key = (x) => { const s = fs.statSync(x); return `${x}|${s.size}|${s.mtimeMs}`; };
    const print = async (x) => { const k = key(x); if (!prints.has(k)) { prints.set(k, true); try { await worker("print", { key: k, url: link(x), pieces: pieces(x) }); } catch { prints.delete(k); return ""; } } return k; };
    try {
      const me = await print(f), past = []; if (!me) throw 0;
      for (const x of (Array.isArray(m.past) ? m.past : []).slice(0, 12)) { const p = isObj(x) && video(x.path, m.root); if (!p || p === f) continue; const k = await print(p); if (k) past.push([str(x.k), k]); }
      say(m, { type: "check", path: asked, data: await worker("compare", { me, url: link(f), past }) });
    } catch { say(m, { type: "check", path: asked, text: "Couldn't read that video." }); }
  }

  // The editor's timeline needs the ugc-editor, which isn't made for Windows yet: say so instead of leaving it waiting.
  function timeline(m) {
    const t = (x) => emit({ kind: "timeline", id: str(m.id), ...x }), f = video(m.path, m.root); if (!f) { t({ type: "error", text: GONE }); return; }
    if (m.op === "tlHas") { const p = pieces(f); t({ type: "has", files: versions(f), texts: (p && p.texts) || [] }); } else if (m.op === "tlHooks") { t({ type: "hook", n: 0, text: NO_EDITOR }); t({ type: "hook", done: true }); }
    else if (m.op === "tlExport") t({ type: "failed", text: NO_EDITOR }); else if (["tlOpen", "tlPrep"].includes(m.op)) t({ type: "error", text: NO_EDITOR });
  }
  const at = (m, then) => { const f = video(m.path, m.root); if (f) then(f); else say(m, { type: "error", text: GONE }); };
  return {
    offer, media, video, timeline, TYPES,
    ops: {
      studioPick: async () => offer(await pick("Pick videos to add.", [{ name: "Videos", extensions: ["mp4", "mov", "m4v"] }])),
      studioRoot: async () => { const d = await pickFolder("Pick the folder your videos should live in. Each campaign gets its own folder inside it."); if (d) { const home = os.homedir(); emit({ kind: "studioRoot", path: inside(home, d) ? "~/" + show(path.relative(home, d)) : show(d) }); } },
      studioAdd: add, attAdd, studioCover: cover, phoneLook, studioGrade: grade, studioCheck: check,
      studioScreen: (m) => say(m, { type: "screen", path: str(m.path) }),   // reading screens needs the Mac's text reader; nothing is shown
      studioWatch: (m) => { const f = video(m.path, m.root); say(m, { type: "watch", asked: str(m.path), ...(f ? { url: link(f) } : { missing: true }) }); },
      studioPlay: (m) => at(m, (f) => play(link(f), path.basename(f))), studioReveal: (m) => at(m, reveal),
      studioFrame: (m) => at(m, async (f) => { try { const r = await frames(f, [Number(m.at) || 0], 1080, .92), to = f.replace(/\.[^.]+$/, ".cover.jpg"); writeAtomic(to, Buffer.from(r.shots[0][1].split(",")[1], "base64")); reveal(to); } catch { say(m, { type: "error", text: "The cover couldn't be saved." }); } }),
      pubSend: (m) => dms.send(m, video(m.path, m.root)),
      finds: (m) => emit(m.what === "sounds" ? { kind: "finds", what: "sounds", at: day(), list: [], error: NO_EDITOR } : { kind: "finds", what: "hooks", cid: m.cid, type: "list", list: [], skipped: [], error: NO_EDITOR }),
    },
  };
};
Object.assign(module.exports, { video, freeName, versions, spoken });
