# The DMs page, the app's real Swift code and the real server together, with a fake Instagram behind it.
# Nothing leaves this Mac. Run: DM_SERVER=<the instagram-auto-dm folder> python3 tests/dmlive.py
import asyncio, hashlib, hmac, sqlite3, json, os, pathlib, random, subprocess, tempfile, urllib.request
HERE = pathlib.Path(__file__).resolve().parent; exec((HERE / "deeptest.py").read_text().split("async def main():")[0])
SERVER = pathlib.Path(os.environ["DM_SERVER"]).expanduser().resolve(); ME = "17840000000000001"
MAIN = """import Cocoa
setvbuf(stdout, nil, _IOLBF, 0)
MainActor.assumeIsolated {
    let t = Tools(send: { js in let d = try! JSONSerialization.data(withJSONObject: [js]); print(String(data: d, encoding: .utf8)!) }, host: { nil })
    Thread.detachNewThread { while let l = readLine() { DispatchQueue.main.async { MainActor.assumeIsolated { if let m = (try? JSONSerialization.jsonObject(with: Data(l.utf8))) as? [String: Any] { t.handle(m) } } } }; exit(0) }
}
RunLoop.main.run()
"""
# Some pages live inside another one now: All videos in Videos, the chats in Studio.
INSIDE = {"posts": ("analytics", "[data-tabs] [data-go=posts]"), "editing": ("studio", "#bEditing")}
async def go(pg, v):
    home, inner = INSIDE.get(v, (v, ""))
    if await pg.locator("#edBack").is_visible(): await pg.click("#edBack")
    await pg.click(f".tab[data-view={home}]")
    if inner and await pg.evaluate("view") != v: await pg.click(inner)
async def main():
    with tempfile.TemporaryDirectory() as tmp:
        d = pathlib.Path(tmp); src = d / "src"; src.mkdir(); port = 4200 + random.randrange(90); base = f"http://127.0.0.1:{port}"; (d / "dm").mkdir(); (d / "dm/.env").write_text("DASHBOARD_PASSWORD=test-password\n")
        for f in (HERE.parent / "app").glob("*.swift"): (src / f.name).write_text(f.read_text().replace("\n@main\n", "\n"))
        (src / "main.swift").write_text(MAIN); subprocess.run(["swiftc", "-Onone", "-o", str(d / "bridge"), *map(str, src.glob("*.swift"))], check=True, stderr=subprocess.DEVNULL)
        srv = subprocess.Popen(["node", "--import", (SERVER / "test/fake-instagram.mjs").as_uri(), str(SERVER / "server.js")], cwd=d / "dm", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            env={"PATH": os.environ["PATH"], "PORT": str(port), "DB_PATH": str(d / "t.db"), "FAKE_LOG": str(d / "calls.log"), "DASHBOARD_PASSWORD": "test-password", "META_APP_SECRET": "s", "VERIFY_TOKEN": "v", "PUBLIC_URL": "https://dm.example.com"})
        br = await asyncio.create_subprocess_exec(str(d / "bridge"), stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, limit=2**24)
        try:
            async with async_playwright() as p:
                b = await p.chromium.launch(); ctx, pg, errs = await new_page(b, {"campaigns": [{"id": "k", "name": "K"}], "settings": {"dmDir": str(d / "dm"), "dmSource": "local", "dmAutoStart": False}})
                async def pump(ms=600):   # carries messages both ways for a while
                    end = asyncio.get_event_loop().time() + ms / 1000
                    while asyncio.get_event_loop().time() < end:
                        for m in await pg.evaluate("(() => { const n = window.__N__ || 0, a = window.__MSGS__; window.__N__ = a.length; return a.slice(n); })()"):
                            if m.get("tool", {}).get("op") in ("dmRead", "dmSave", "dmToken", "dmLedger"): br.stdin.write((json.dumps(m["tool"]) + "\n").encode())
                        try: await pg.evaluate(json.loads(await asyncio.wait_for(br.stdout.readline(), .04))[0])
                        except asyncio.TimeoutError: pass
                for _ in range(100):
                    try: urllib.request.urlopen(base + "/login"); break
                    except Exception: await asyncio.sleep(.05)
                txt = lambda s: pg.locator(s).inner_text(); F = '[data-au="rules.0.reply"]'
                cfg = lambda: json.loads(urllib.request.urlopen(urllib.request.Request(f"{base}/api/config?account={ME}", headers={"Cookie": "autodm_session=" + hmac.new(b"test-password", b"dashboard-session", hashlib.sha256).hexdigest()})).read())
                await pg.evaluate("p => ledgerTool({kind: 'dm', server: true, node: true, modules: true, env: true, port: p, up: true, ours: true, log: []})", port)
                await go(pg, "dms"); await pump(); check("live: an empty server asks for an account", "No Instagram account yet" in await txt("#page"), await txt("#page"))
                await pg.click("#auAdd2"); await pg.wait_for_timeout(90); await modal_fill(pg, {"token": "EAAtest NONE"}); await pg.click("#mOk"); await pump(); check("live: a bad token says why, in the pop-up", len(await txt("#tokErr")) > 8, await txt("#modal"))
                await pg.fill("#mForm [name=token]", "EAAtest"); await pg.click("#mOk"); await pump(900)
                if await pg.locator("#modalWrap.open").count(): await pg.fill("#mForm [name=igId]", ME); await pg.click("#mOk"); await pump(900)
                check("live: the account is added and its replies open", await pg.evaluate("[au.acc, au.tab]") == [ME, "rules"] and await pg.locator(".au-edit").count() == 1, await txt("#page"))
                before = cfg(); await pg.fill('[data-au="link"]', "ftp://no"); await pg.click("#auSave"); await pump(); check("live: the server's refusal is shown", len(await txt("#auWhy")) > 8 and cfg()["link"] == before["link"], await txt("#auHead"))
                await pg.fill('[data-au="link"]', "https://example.com/a"); await pg.click("#auRule"); n = await pg.locator(".au-rule").count() - 1
                await pg.fill(f'[data-au="rules.{n}.words"]', "zebra"); await pg.fill(f'[data-au="rules.{n}.reply"]', "Stripes: {link}"); await pg.click("#auSave"); await pump(); c = cfg()
                check("live: saved on the server", c["link"] == "https://example.com/a" and c["rules"][-1]["keywords"] == ["zebra"] and c["rules"][-1]["reply"] == "Stripes: {link}" and "Saved" in await txt("#auState"), c)
                mine = {"link", "linkButton", "trackClicks", "tapReminder", "replyToAll", "followGate", "publicReply", "storyMention", "rules"}
                check("live: settings this page doesn't show are untouched", {k: v for k, v in c.items() if k not in mine} == {k: v for k, v in before.items() if k not in mine}, [before, c])
                await pg.click("[data-tabs] [data-t=results]"); await pg.click("[data-tabs] [data-t=rules]"); check("live: opening it again leaves nothing to save", await pg.locator("#auSave").is_disabled())
                raw = json.dumps({"object": "instagram", "entry": [{"id": ME, "time": 1, "changes": [{"field": "comments", "value": {"id": "c77", "text": "zebra!", "from": {"id": "555", "username": "fan"}, "media": {"id": "new1"}}}]}]}).encode()
                urllib.request.urlopen(urllib.request.Request(base + "/webhook", raw, {"Content-Type": "application/json", "X-Hub-Signature-256": "sha256=" + hmac.new(b"s", raw, hashlib.sha256).hexdigest()})); await pump(500)
                for t, want in [("results", "DMs sent")]:
                    await pg.evaluate("au.asked.clear()"); await pg.click(f"[data-tabs] [data-t={t}]"); await pump(400); check(f"live: a real comment shows in {t}", want in await txt("#auBody"), await txt("#auBody"))
                check("live: it was answered and counted", (await pg.evaluate("auGet('stats', 7)"))["dmsSent"] >= 1 and "zebra" in await txt("#auBody"), await txt("#auBody"))
                db = sqlite3.connect(d / "t.db"); db.executescript(f"INSERT INTO links (code, account_id, ig_user_id, post_id, url) VALUES ('q1', '{ME}', '555', 'new1', 'https://example.com'); INSERT INTO link_clicks (code) VALUES ('q1'); INSERT INTO link_clicks (code) VALUES ('q1');"); db.close()
                await pg.evaluate("u => { S.settings.dmSource = 'deployed'; S.settings.dmUrl = u; dmLedger(); }", base); await pump(); got = await pg.evaluate("[...dmInfo.by.values()].map((x) => [x.clicks, [...(x.days || [])], today()])"); check("live: a link click reaches the app on the right day, once", any(c == 1 and dd == [[t, 1]] for c, dd, t in got), got); await pg.evaluate("S.settings.dmSource = 'local'")
                (d / "dm/.env").write_text("DASHBOARD_PASSWORD=changed\n"); await pg.evaluate("au.asked.clear(); au.data.clear(); au.tab = 'results'; dms()"); await pump(); check("live: a changed password is explained", "password has changed" in await txt("#auBody"), await txt("#auBody"))
                check("live: no page errors", not errs, errs); await b.close()
        finally: br.kill(); srv.terminate(); srv.wait()
    bad = [r for r in results if not r[0]]; print(f"\n{len(results) - len(bad)}/{len(results)} passed")
    for r in bad: print("FAILED:", r[1], str(r[2])[:900])
asyncio.run(main())
