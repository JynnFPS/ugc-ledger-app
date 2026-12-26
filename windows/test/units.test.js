// The parts that don't need a window. Run with: node --test test/units.test.js
const test = require("node:test"), assert = require("node:assert/strict"), fs = require("node:fs"), os = require("node:os"), path = require("node:path"), http = require("node:http");
const tmp = fs.mkdtempSync(path.join(os.tmpdir(), "ul-unit-")); process.env.APPDATA = tmp; process.env.UGC_LEDGER_TRY = "";
const core = require("../lib/core"), docs = require("../lib/docs"), mcp = require("../mcp"), { Parse, pkce, encode, Social } = require("../lib/social"), dmsMake = require("../lib/dms"), st = require("../lib/studio"), F = (n) => path.join(__dirname, "files", n);
test.after(() => fs.rmSync(tmp, { recursive: true, force: true }));

test("your data: saved, backed up once a day, and never replaced by something that isn't a ledger", () => {
  assert.equal(core.load().json, "null"); assert.equal(core.save('{"a":1}'), true); assert.equal(core.save('{"a":2}'), true);
  assert.equal(fs.readFileSync(path.join(core.BACKUPS, `data-${core.day()}.json`), "utf8"), '{"a":1}'); core.save('{"a":3}'); assert.equal(fs.readFileSync(path.join(core.BACKUPS, `data-${core.day()}.json`), "utf8"), '{"a":1}');
  for (const bad of ["null", "[]", "", "{oops", '"x"', undefined]) assert.equal(core.save(bad), false); assert.equal(core.load().json, '{"a":3}');
  core.snapshot("import"); core.snapshot("../../x"); const b = fs.readdirSync(core.BACKUPS); assert.equal(b.filter((f) => f.startsWith("before-import-")).length, 1); assert.equal(b.filter((f) => f.startsWith("before-x-")).length, 1);
  fs.writeFileSync(core.DATA, '{"broken'); assert.equal(core.load().json, '{"a":1}'); assert.ok(fs.readdirSync(core.SUPPORT).some((f) => f.startsWith("data.damaged-")));
  core.save('{"settings":{"theme":"dark"}}'); assert.equal(core.load().dark, true);
});
test("only so many backups are kept", () => { for (let i = 0; i < 40; i++) fs.writeFileSync(path.join(core.BACKUPS, `data-2020-01-${String(i).padStart(2, "0")}.json`), "{}"); fs.rmSync(path.join(core.BACKUPS, `data-${core.day()}.json`), { force: true }); core.save('{"a":4}'); assert.equal(fs.readdirSync(core.BACKUPS).filter((f) => f.startsWith("data-")).length, 30); });
test("long ids keep every digit", () => { assert.equal(core.parse('{"id":17841400000000000123,"n":5}').id, "17841400000000000123"); assert.equal(core.parse('{"n":5}').n, 5); assert.equal(core.parse("{"), undefined); });
test("only videos inside your folder can be opened", () => {
  const root = path.join(tmp, "videos"), out = path.join(tmp, "secret.mp4"); fs.mkdirSync(path.join(root, "Brand"), { recursive: true }); fs.writeFileSync(path.join(root, "Brand", "a.mp4"), "x"); fs.writeFileSync(path.join(root, "Brand", "a.txt"), "x"); fs.writeFileSync(out, "x"); const s = (p) => core.show(p);
  assert.ok(st.video(s(path.join(root, "Brand", "a.mp4")), s(root))); for (const p of [out, path.join(root, "..", "secret.mp4"), path.join(root, "Brand", "a.txt"), path.join(root, "Brand", "none.mp4"), ""]) assert.equal(st.video(s(p), s(root)), "");
  if (!core.WIN) { fs.symlinkSync(out, path.join(root, "link.mp4")); assert.equal(st.video(path.join(root, "link.mp4"), root), ""); }
});
test("file names Windows won't take are changed, and nothing is written over", () => { const d = path.join(tmp, "names"); fs.mkdirSync(d); assert.equal(path.basename(st.freeName(d, 'My: clip? "1".mp4')), "My_clip_1.mp4"); assert.equal(path.basename(st.freeName(d, "con.mp4")), "file_con.mp4"); fs.writeFileSync(path.join(d, "a.mp4"), ""); assert.equal(path.basename(st.freeName(d, "a.mp4")), "a_2.mp4"); });
test("briefs: Word, rich text and web pages", async () => {
  assert.equal((await docs.readText(F("brief.docx"))).trim(), "Pay is $50 & a bonus\nThree videos a week"); assert.equal((await docs.readText(F("brief.rtf"))).trim(), "Pay is $50\nThree videos a week");
  assert.equal(docs.html("<style>x{}</style><p>Pay &amp; more</p><script>1</script>two").trim(), "Pay & more\ntwo"); assert.equal(docs.docx(Buffer.from("not a zip, just some text that is long enough")), "");
});
test("video numbers are read the way each app sends them", () => {
  const y = Parse.youtube([{ id: "abc", snippet: { title: "T", publishedAt: "2026-05-02T18:00:00Z" }, statistics: { viewCount: "1200", likeCount: "3" } }, {}]); assert.equal(y.length, 1); assert.equal(y[0].views, 1200); assert.equal("comments" in y[0], false);
  const t = Parse.tiktok([{ id: "7", create_time: 1777000000, view_count: 9, video_description: "d" }]); assert.equal(t[0].url, "https://www.tiktok.com/video/7"); assert.equal(t[0].title, "d");
  const v = Parse.instagram({ id: "1", timestamp: "2026-05-02T18:00:00+0000", caption: "c" }); assert.match(v.postedOn, /^2026-05-0[23]$/); Parse.insights({ data: [{ name: "views", values: [{ value: 50 }] }, { name: "reels_skip_rate", values: [{ value: .382 }] }, { name: "ig_reels_avg_watch_time", values: [{ value: 5400 }] }] }, v); assert.equal(v.views, 50); assert.equal(Math.round(v.skip), 38); assert.equal(v.watch, 5.4);
});
test("sign-in: a fresh secret each time, and text safely put in links", () => { const a = pkce(), b = pkce(); assert.notEqual(a.verifier, b.verifier); assert.equal(a.verifier.length, 64); assert.match(a.challenge, /^[\w-]{43}$/); assert.match(a.hex, /^[0-9a-f]{64}$/); assert.equal(encode({ b: "x y&z", a: "é'" }), "a=%C3%A9%27&b=x%20y%26z"); });
test("a sign-in that comes back wrong is refused", () => { const s = new Social({ send() {} }); assert.throws(() => s.check({ state: "x", code: "1" }, "y"), /wrong request/); assert.throws(() => s.check({ error: "access_denied" }, "y"), /declined/); assert.equal(s.check({ state: "y", code: "1" }, "y"), "1"); });
test("your DM server: only the listed requests, and only safe addresses", async () => {
  const { allowed, readPath, session } = dmsMake; for (const [u, ok] of [["https://a.example", 1], ["http://127.0.0.1:3000", 1], ["http://a.example", 0], ["file:///x", 0]]) assert.equal(allowed(new URL(u)), !!ok);
  assert.equal(readPath({ what: "stats", account: "12", days: 99 }), "/api/stats?account=12&days=30"); assert.equal(readPath({ what: "config", account: "1&x=2" }), ""); assert.equal(readPath({ what: "secrets", account: "1" }), "");
  const seen = [], srv = http.createServer((q, r) => { seen.push([q.method, q.url, q.headers.cookie]); if (q.headers.cookie !== `autodm_session=${session("pw")}`) { r.writeHead(401).end("{}"); return; } r.writeHead(200, { "Content-Type": "application/json" }).end(JSON.stringify({ accounts: [], ok: 1 })); }); await new Promise((r) => srv.listen(0, "127.0.0.1", r));
  const dir = path.join(tmp, "dm"), url = `http://127.0.0.1:${srv.address().port}`; fs.mkdirSync(dir); fs.writeFileSync(path.join(dir, ".env"), 'PORT=1\r\nDASHBOARD_PASSWORD="pw" # mine\r\n'); assert.equal(dmsMake.envValue(dir, "DASHBOARD_PASSWORD"), "pw");
  const got = [], until = async (k) => { for (let i = 0; i < 100 && !got.some((e) => e.kind === k); i++) await new Promise((r) => setTimeout(r, 20)); return got.find((e) => e.kind === k); }, d = dmsMake({ emit: (e) => got.push(e), social: new Social({ send() {} }) });
  d.ops.dmRead({ what: "accounts", key: "k", url, dir }); assert.equal((await until("dmGot")).data.ok, 1); d.ops.dmRead({ what: "stats", account: "1&2", key: "k", url, dir }); assert.equal(seen.length, 1);
  fs.writeFileSync(path.join(dir, ".env"), "DASHBOARD_PASSWORD=old"); d.ops.dmLedger({ url, dir }); assert.match((await until("dmLedger")).error, /password has changed/); srv.close();
});
test("Claude can read your ledger and nothing else", () => {
  core.save(JSON.stringify({ campaigns: [{ id: "c", name: "Glow", status: "active", cpm: 1 }], posts: [{ campaignId: "c", title: "A", postedOn: "2026-01-01", views: 5 }, { campaignId: "c", title: "B", postedOn: "2026-02-01", views: 2 }], payments: [{ campaignId: "c", amount: 40 }] }));
  const ask = (method, params) => mcp.answer(JSON.stringify({ jsonrpc: "2.0", id: 1, method, params })), text = (r) => JSON.parse(r.result.content[0].text); assert.equal(ask("tools/list").result.tools.length, 3); assert.equal(mcp.answer('{"jsonrpc":"2.0","method":"notifications/initialized"}'), null);
  assert.equal(text(ask("tools/call", { name: "ledger_campaigns" })).campaigns[0].paid, 40); assert.deepEqual(text(ask("tools/call", { name: "ledger_videos", arguments: { sort: "views" } })).videos.map((v) => v.title), ["A", "B"]); assert.equal(text(ask("tools/call", { name: "ledger_videos", arguments: { campaign: "nope" } })).total, 0); assert.ok(ask("tools/call", { name: "delete" }).error);
});
test("no Mac wording in the Windows page, and the Mac page keeps its own", () => {
  const { convert, LEFT, shown } = require("../page"), src = [path.join(__dirname, "..", ".."), path.join(__dirname, "..", "..", "app")].map((d) => path.join(d, "index.html")).find(fs.existsSync), mac = fs.readFileSync(src, "utf8"), win = convert(mac);
  assert.equal(LEFT.test(shown(win)), false); assert.match(mac, /Show in Finder/); assert.match(win, /Show in folder/); assert.throws(() => convert(mac.replace("Show in Finder", "Reveal")), /no longer says/); assert.throws(() => convert(mac.replace("<title>UGC Ledger</title>", "<title>UGC Ledger for macOS</title>")), /Still says Mac/);
});
test("the Mac and Windows apps carry the same version", () => { const mac = fs.readFileSync(path.join(__dirname, "..", "..", "build.sh"), "utf8").match(/ShortVersionString<\/key><string>([\d.]+)</)[1]; assert.equal(require("../package.json").version.replace(/\.0$/, ""), mac); });
