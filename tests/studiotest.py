# The Studio page (drop, edit, grade, post), and posting times. Run: python3 tests/studiotest.py
import asyncio, datetime, json, pathlib, time
exec(pathlib.Path(__file__).with_name("deeptest.py").read_text().split("async def main():")[0].replace('resolve().parent.parent', 'resolve().parent.parent'))
IG = "17841400000000001"
def day(n): return (datetime.date.today() + datetime.timedelta(days=n)).isoformat()
POSTS = [{"id": f"p{i}", "campaignId": "c1", "title": f"Physics hook {i} #study", "platform": "Instagram", "postedOn": day(-i - 2), "views": v, "url": f"https://www.instagram.com/reel/ABC{i}x/"} for i, v in enumerate([90000, 12000, 3000, 800, 400])]
DATA = {"version": 2, "campaigns": [{"id": "c1", "name": "Ahab.ai", "status": "active", "base": 20, "postsPerDay": 1, "platforms": ["TikTok", "Instagram"], "accounts": ["instagram:" + IG], "rules": "Say #ad", "slotDays": [0, 1, 2, 3, 4, 5, 6], "slotTimes": ["18:00"]},
        {"id": "c2", "name": "Glow", "status": "active", "base": 10, "platforms": ["TikTok"]}], "posts": POSTS,
        "settings": {"editorRoot": "~/ed", "dmUrl": "https://dm.example.com", "dmSource": "deployed"}}

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx, pg, errs = await new_page(b, DATA, w=1440)
        ops = lambda op: pg.evaluate("op => window.__MSGS__.filter(m => m.tool && m.tool.op === op).map(m => m.tool)", op)
        async def tell(e): await pg.evaluate("e => ledgerTool(e)", e); await pg.wait_for_timeout(60)
        async def vid(i=0): return (await S(pg))["studio"][i]
        txt = lambda sel: pg.locator(sel).inner_text()
        check("opening the app saves nothing", await pg.evaluate("window.__MSGS__.filter(m => m.save).length") == 0)
        await tell({"kind": "editorCheck", "claude": "/x", "skill": True, "root": True})
        await tell({"kind": "folders", "folders": ["Ahab", "Other"]})
        await pg.click(".tab[data-view=studio]"); await pg.wait_for_timeout(60)
        check("empty: one place to drop a video", await pg.locator(".st-drop").count() == 1)
        await pg.click(".st-drop"); check("clicking it picks a file", len(await ops("studioPick")) == 1)
        await tell({"kind": "chats", "chats": [{"title": "Ahab", "cli": "abcdefgh-1", "cwd": "/ed", "folder": "Ahab", "last": 1}]})
        # add and edit
        await tell({"kind": "studioFiles", "files": [{"token": "T1", "name": "IMG_1 <b>x.mov"}]})
        check("a drop asks which campaign", "IMG_1 <b>x.mov" in await txt("#modal") and await pg.locator("#modal b").count() == 0)
        await modal_fill(pg, {"cid": "c1", "kind": "raw", "note": "Use the desk clip"}); await pg.click("#mOk"); await pg.wait_for_timeout(60)
        a = (await ops("studioAdd"))[0]; check("it's copied into the folder named like the campaign", a["folder"] == "Ahab" and a["token"] == "T1" and not a["edited"], a)
        check("…shown as copying", "Copying" in await txt(".st-col[aria-label=\"To edit\"]"))
        await tell({"kind": "studio", "id": a["id"], "type": "added", "path": "/ed/Ahab/raw/IMG_1.mov"})
        e = (await ops("edit"))[0]; check("the edit starts from the client's own chat, for this clip only", e["forkFrom"] == "abcdefgh-1" and "/ed/Ahab/raw/IMG_1.mov" in e["prompt"] and "Use the desk clip" in e["prompt"] and "Say #ad" in e["prompt"] and "EXPORT:" in e["prompt"], e)
        cid = e["cid"]; check("the Editing badge doesn't count it", await pg.evaluate("document.getElementById('bEdit')?.textContent || ''") == "")
        await tell({"kind": "edit", "cid": cid, "type": "session", "session": "sess-12345678"}); await tell({"kind": "edit", "cid": cid, "type": "tool", "name": "Bash", "text": "Cutting the pauses"})
        check("progress on the card, in plain words", "Cutting" in await txt(".st-card") and "Step 1 of 3" in await txt(".st-card") and "pauses" not in await txt(".st-card"))
        # a second one waits its turn
        await tell({"kind": "studioFiles", "files": [{"token": "T2", "name": "second.mov"}]}); await modal_fill(pg, {"cid": "c2"}); await pg.click("#mOk"); a2 = (await ops("studioAdd"))[1]
        check("a campaign with no folder gets one by its name", a2["folder"] == "Glow", a2)
        await tell({"kind": "studio", "id": a2["id"], "type": "added", "path": "/ed/Glow/raw/second.mov"})
        check("one edit at a time", len(await ops("edit")) == 1 and "Waiting for the edit before it" in await txt(".st-board"))
        await tell({"kind": "edit", "cid": cid, "type": "text", "text": "Done.\n**EXPORT: /ed/Ahab/finished/2026-12-20/my clip v1.mp4**"}); await tell({"kind": "edit", "cid": cid, "type": "exit", "code": 0})
        c = [x for x in await ops("studioCover") if x["which"] == "found"]; check("the finished file is checked first", len(c) == 1 and c[0]["path"] == "/ed/Ahab/finished/2026-12-20/my clip v1.mp4", c)
        await pg.wait_for_timeout(60); check("then the next edit starts", len(await ops("edit")) == 2)
        check("not finished until the file is found", (await vid())["out"] == "")
        await tell({"kind": "studio", "id": a["id"], "type": "cover", "which": "found", "path": "/ed/Ahab/finished/2026-12-20/my clip v1.mp4", "secs": 31.6, "data": "data:image/jpeg;base64,AAAA"})
        v = await vid(); check("it moves to To check", v["out"].endswith("v1.mp4") and v["secs"] == 32 and "To check" in await txt(".st-col[aria-label=\"To check\"]") and await pg.locator(".st-col[aria-label=\"To check\"] >> .st-card").count() == 1, v)
        # the second edit finds nothing
        e2 = (await ops("edit"))[1]["cid"]; await tell({"kind": "edit", "cid": e2, "type": "text", "text": "I couldn't open it."}); await tell({"kind": "edit", "cid": e2, "type": "exit", "code": 0})
        check("an edit without a video says so", "without giving a video" in (await vid(1))["err"])
        # grading
        g = (await ops("studioGrade"))[0]; check("it's graded by itself, against the campaign's best", "Physics hook 0" in g["prompt"] and "90K views" in g["prompt"] and "Say #ad" in g["prompt"], g["prompt"])
        part = lambda n, w="ok": {"score": n, "why": w}
        G = {"score": 6, "verdict": "Strong opening <img src=x onerror=alert(1)>", "hook": part(8), "soundOff": part(5), "pace": part(7), "rules": part(2, "No #ad"), "fixes": ["Add #ad at 0:02"], "caption": "POV physics #ad"}
        await tell({"kind": "studio", "id": a["id"], "type": "grade", "data": G, "heard": True})
        check("the card has the grade, as plain text", "6/10" in (await txt(".st-col[aria-label=\"To check\"]")).replace("\n", "") and await pg.locator(".st-card img[src=x]").count() == 0)
        await pg.click(".st-col[aria-label=\"To check\"] >> [data-vopen]"); t = await txt("#vd"); check("its page: scores, fixes, next steps", "No #ad" in t and "Add #ad at 0:02" in t and "Looks good" in t and "Fix these" in t, t)
        await pg.click("[data-vdo=fix]"); e3 = (await ops("edit"))[-1]; check("Fix these goes back to the same edit", e3["session"] == "sess-12345678" and "Add #ad at 0:02" in e3["prompt"], e3)
        await tell({"kind": "edit", "cid": cid, "type": "text", "text": "EXPORT: /ed/Ahab/finished/2026-12-20/v2.mp4"}); await tell({"kind": "edit", "cid": cid, "type": "exit", "code": 0})
        await tell({"kind": "studio", "id": a["id"], "type": "cover", "which": "found", "path": "/ed/Ahab/finished/2026-12-20/v2.mp4", "secs": 30}); v = await vid()
        check("the new version needs a new look", v["out"].endswith("v2.mp4") and not v["ok"] and v["grade"] is None, v)
        await tell({"kind": "studio", "id": a["id"], "type": "grade", "data": {**G, "fixes": []}, "heard": False}); await pg.click("#vd [data-vdo=ok]"); await pg.wait_for_timeout(50)
        # posting
        t = await txt("#vd"); check("until the server answers it says it's checking", "Checking if Instagram lets Ledger post" in t and "Post now" not in t, t)
        await tell({"kind": "pubList", "accounts": [{"ig_id": IG, "ok": False, "error": "Meta needs the content publishing permission."}], "jobs": []})
        t = await txt("#vd"); check("no permission: says why, and you can still plan it", "content publishing permission" in t and "Schedule it" in t and "I posted it" in t, t)
        await tell({"kind": "pubList", "accounts": [{"ig_id": IG, "ok": True}], "jobs": []})
        now = datetime.datetime.now(); want = (datetime.date.today() if now < now.replace(hour=17, minute=50) else datetime.date.today() + datetime.timedelta(days=1)).isoformat() + "T18:00"
        check("the next open posting time is filled in", await pg.input_value("#vdWhen") == want, await pg.input_value("#vdWhen"))
        check("the suggested caption is in, and can be changed", await pg.input_value("#vdCap") == "POV physics #ad"); await pg.fill("#vdCap", "My caption #ad")
        await pg.click("[data-vdo=sched]"); s = (await ops("pubSend"))[0]; v = await vid()
        check("Schedule sends file, caption, account and time", s["caption"] == "My caption #ad" and s["account"] == IG and s["path"].endswith("v2.mp4") and s["due"] * 1000 == v["when"] and s["id"] == v["jid"], s)
        await tell({"kind": "studio", "id": v["jid"], "type": "job", "status": "queued"}); check("then it's the server's job", "even if this Mac is off" in await txt("#vd") and await pg.locator("#vdCap").is_disabled())
        await pg.click("[data-vdo=close]"); await pg.evaluate("view = 'plan'; render()"); check("it's on the calendar", await pg.locator(".cal-g [data-vdrag]").count() == 1)
        check("a filled time isn't shown as open", await pg.evaluate("openSlots(camp('c1'), iso(new Date(S.studio[0].when))).length") == 0 and await pg.locator(".open-slot").count() > 0)
        check("the next video gets the next day", await pg.evaluate("nextSlot('c1') > S.studio[0].when"))
        await pg.evaluate("setWhen(S.studio[0], S.studio[0].when + 864e5)"); s = (await ops("pubSend"))[-1]; check("moving it tells the server", s["id"] == v["jid"] and s["due"] * 1000 == v["when"] + 864e5)
        await tell({"kind": "studio", "id": v["jid"], "type": "job", "status": "queued"})
        check("no asking for edits while it's scheduled", await pg.evaluate("queueEdit(S.studio[0], 'x'), vids.queue.length") == 0)
        await pg.evaluate("offSchedule(S.studio[0])"); await tell({"kind": "studio", "id": v["jid"], "type": "taken"}); check("taking it off", (await vid())["when"] == 0 and len(await ops("pubCancel")) == 1)
        await pg.evaluate("view = 'studio'; openVideo(S.studio[0].id)"); n = len(await ops("pubSend")); await pg.click("[data-vdo=now]"); check("Post now needs a second click", len(await ops("pubSend")) == n); await pg.click("[data-vdo=now]"); check("…then sends it", len(await ops("pubSend")) == n + 1)
        jid = (await vid())["jid"]; await tell({"kind": "studio", "id": jid, "type": "job", "status": "failed", "error": "Instagram couldn't use the video"}); check("a failure says why and can be tried again", "couldn't use the video" in await txt("#vd") and await pg.locator("[data-vdo=now]").count() == 1)
        await pg.click("[data-vdo=close]"); await pg.click(".tab[data-view=overview]"); t = await txt(".move"); check("Home leads with it", "needs a look" in t, t)
        await pg.evaluate("sendPost(S.studio[0], Date.now())"); await tell({"kind": "studio", "id": jid, "type": "job", "status": "queued"})
        await tell({"kind": "pubList", "accounts": [{"ig_id": IG, "ok": True}], "jobs": [{"id": jid, "status": "posted", "permalink": "https://www.instagram.com/reel/NEW1/"}]}); v = await vid(); check("posted: off the board, with its link", v["posted"] == day(0) and v["job"]["permalink"].endswith("NEW1/"))
        await pg.click(".tab[data-view=studio]"); check("…listed under Posted lately", await pg.locator(".near-row a[href*=NEW1]").count() == 1)
        # an upload cut off by quitting
        await pg.evaluate("S.studio[1].out = '/ed/a.mp4'; S.studio[1].jid = 'job12345'; S.studio[1].auto = true; S.studio[1].ok = true; S.studio[1].when = Date.now() + 1e7; S.studio[1].job = {status: 'uploading', error: '', permalink: ''}"); await tell({"kind": "pubList", "accounts": [], "jobs": [{"id": "job12345", "status": "waiting"}]}); check("an upload that was cut off is noticed", "didn't finish" in (await vid(1))["job"]["error"])
        # posting by hand, campaign without accounts
        n = len((await S(pg))["posts"]); await pg.evaluate("S.studio[1].job = null; S.studio[1].auto = false; S.studio[1].when = Date.now() - 1000; studioTick(); studioTick(); render()")
        check("a reminder once, when it's time", await pg.evaluate("window.__MSGS__.filter(m => m.notify && m.notify.title === 'Time to post').length") == 1 and "Time to post it" in await txt(".st-board"))
        await pg.click(".st-board [data-vdo=open]"); await pg.click("[data-vdo=posted]"); check("I posted it logs a post when no account is linked", len((await S(pg))["posts"]) == n + 1 and (await vid(1))["posted"] == day(0))
        # saved and read back
        d = await saved(pg); back = await pg.evaluate("d => { const x = normalize(d); return JSON.stringify(x.studio) === JSON.stringify(normalize(JSON.parse(JSON.stringify(x))).studio) && x.studio.length }", d); check("it survives saving and opening", back == 2, back)
        check("the chats with the editor are kept", await pg.evaluate("d => Object.keys(normalize(d).editing).filter(k => k.startsWith('vid:')).length", d) == 2)
        bad = await pg.evaluate("normalize({studio: [{id: '<x>', out: 5, raw: '/a', when: 'x', job: {status: 'constructor'}, grade: {score: 99}, jid: '../x'}, {id: 'q'}, 7], handled: ['<b>'], campaigns: [{id: 'z', name: 'Z', slotDays: [9, 'a'], slotTimes: ['25:00', '<x>', '09:30']}]})"); check("bad data is cleaned", len(bad["studio"]) == 1 and bad["studio"][0]["job"] is None and bad["studio"][0]["grade"]["score"] == 10 and bad["studio"][0]["jid"] == "" and "handled" not in bad and bad["campaigns"][0]["slotTimes"] == ["09:30"] and bad["campaigns"][0]["slotDays"] == [], bad["studio"])
        # posting times in setup
        await pg.evaluate("openDrawer('c2')"); await pg.wait_for_timeout(80); await pg.fill("#dForm [data-slot-time='0']", "09:30"); await pg.click("#dForm [data-slot-day='6']"); await pg.wait_for_timeout(80); c2 = (await S(pg))["campaigns"][1]; check("posting times are set in the campaign", c2["slotTimes"] == ["09:30"], c2["slotTimes"])
        await pg.click("#dForm [data-slot-day='6']"); await pg.wait_for_timeout(60); check("…and days", 6 in (await S(pg))["campaigns"][1]["slotDays"]); await pg.keyboard.press("Escape")
        # seven pages, with the merged ones inside
        await pg.evaluate("toast('Hello')"); await pg.wait_for_timeout(350); check("messages sit at the bottom outside the editor", await pg.evaluate("document.getElementById('toast').getBoundingClientRect().top > innerHeight / 2"))
        check("seven pages and Settings", [x.split("\n")[0].strip() for x in await pg.locator(".side .tab:visible").all_inner_texts()] == ["Home", "Studio", "Videos", "Campaigns", "Calendar", "Earnings", "Auto-DMs", "Settings"], await pg.locator(".side .tab:visible").all_inner_texts())
        await pg.click(".tab[data-view=analytics]"); await pg.click("[data-tabs] [data-go=posts]"); check("Videos holds the list", await pg.locator("#postQ").count() == 1 and await pg.locator(".tab[data-view=analytics].active").count() == 1 and await pg.evaluate("document.activeElement.dataset.go") == "posts"); await pg.click("[data-tabs] [data-go=analytics]"); check("…and the numbers", await pg.locator("#anaRange").count() == 1)
        # auto-DMs: no comments to read or answer
        await pg.click(".tab[data-view=dms]"); check("no comments page, and none are asked for", not await ops("inbox") and await pg.locator(".in-row, [data-go=comments]").count() == 0)
        await pg.evaluate("view = 'settings'; render()"); await pg.click("[data-mcp]"); check("Claude can be connected from Settings", len(await ops("mcpAdd")) == 1)
        # Claude isn't signed in
        await pg.evaluate("S.studio.push(normalize({campaigns: [{id: 'c1', name: 'x'}], studio: [{id: 'nx', campaignId: 'c1', raw: '/ed/Ahab/raw/z.mov'}]}).studio[0]); view = 'studio'; render(); openVideo('nx')"); await pg.click("#vd [data-vdo=edit]"); say = "Failed to authenticate: OAuth session expired and could not be refreshed. Run `claude auth login`"
        for m in [{"type": "text", "text": say}, {"type": "result", "error": True, "text": say}, {"type": "exit", "code": 1}]: await tell({"kind": "edit", "cid": "vid:nx", **m})
        t = await txt("#vd"); check("not signed in: said once, plainly", "Claude isn't signed in on this Mac" in t and "OAuth" not in t and "exited with an error" not in t, t)
        await pg.click("#vd [data-vdo=signin]"); check("…with a button that starts the sign-in", len(await ops("claudeLogin")) == 1)
        n = len(await ops("edit")); await pg.click("#vd [data-vdo=edit]"); check("…and Try again starts the edit", len(await ops("edit")) == n + 1)
        await tell({"kind": "edit", "cid": "vid:nx", "type": "exit", "code": 1}); await pg.click("#vd [data-vdo=edit]"); await tell({"kind": "edit", "cid": "vid:nx", "type": "tool", "name": "Skill", "text": "ugc-editor"}); t = await txt("#vd"); check("a new try doesn't show the last one's errors", "error" not in t and "Adding text" in t and "Skill" not in t, t)
        await tell({"kind": "edit", "cid": "vid:nx", "type": "exit", "code": 143, "stopped": True}); t = await txt("#vd"); check("Stop reads as stopped, not as an error", "You stopped the edit" in t and "exited" not in t, t)
        check("no page errors", not errs, errs); await ctx.close()
        # no folder yet; nothing sideways at small sizes
        ctx, pg, errs = await new_page(b, {**DATA, "settings": {}}, w=820); await pg.click(".tab[data-view=studio]"); await pg.click(".st-drop"); check("no folder yet: it asks for one", "Where should your videos live" in await txt("#modal")); await pg.click("#mOk"); check("…with the folder picker", await pg.evaluate("window.__MSGS__.filter(m => m.tool && m.tool.op === 'studioRoot').length") == 1)
        await pg.evaluate("ledgerTool({kind: 'studioRoot', path: '~/Vids'})"); check("…then goes on to the file", (await S(pg))["settings"]["editorRoot"] == "~/Vids" and await pg.evaluate("window.__MSGS__.filter(m => m.tool && m.tool.op === 'studioPick').length") == 1)
        await pg.evaluate("S.studio = normalize({campaigns: [{id: 'c1', name: 'x'}], studio: ['a', 'b', 'c'].map((x, i) => ({id: x, campaignId: 'c1', title: 'A long title that goes on and on', raw: '/a', out: i ? '/b' : '', ok: i > 1}))}).studio; render()"); check("no sideways scroll at 820", await pg.evaluate("document.querySelector('#main').scrollWidth <= document.querySelector('#main').clientWidth + 1"))
        check("no page errors (small)", not errs, errs); await ctx.close(); await b.close()
    bad = [r for r in results if not r[0]]; print(f"\n{len(results) - len(bad)}/{len(results)} passed")
asyncio.run(main())
