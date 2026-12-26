# Trial reels, the check before posting, the format alert and the next test. Run: python3 tests/trialtest.py
import asyncio, datetime, json, pathlib, sys, time
exec(pathlib.Path(__file__).with_name("deeptest.py").read_text().split("async def main():")[0])
SHOTS = sys.argv[1] if len(sys.argv) > 1 else ""
IG = "17841400000000001"; now = int(time.time())
def day(n): return (datetime.date.today() + datetime.timedelta(days=n)).isoformat()
def post(i, ago, views, skip, **k): return {"id": f"p{i}", "campaignId": "c1", "title": "My usual caption #study", "platform": "Instagram", "account": "instagram:" + IG, "postedOn": day(-ago), "synced": day(0), "views": views, "skipRate": skip, "watchSecs": 6, "likes": 10, "url": f"https://www.instagram.com/reel/ABC{i}x/", "onScreen": "POV: physics finally makes sense", "history": [{"d": day(-ago), "v": 0}, {"d": day(-ago + 1), "v": views}], **k}
TIRED = [post(i, 2 + i, v, 37) for i, v in enumerate([5000, 8000, 12000, 15000])] + [post(i, 3 + i, v, 36) for i, v in enumerate([90000, 100000, 80000, 120000, 70000, 95000], 4)]
def vid(i, **k): return {"id": i, "campaignId": "c1", "title": i, "raw": f"/ed/raw/{i}.mov", "out": f"/ed/done/{i}.mp4", "made": day(-1), "secs": 11, "caption": "My usual caption #study", "hook": "POV: physics finally makes sense", **k}
DATA = {"version": 2, "campaigns": [{"id": "c1", "name": "Ahab.ai", "status": "active", "base": 20, "postsPerDay": 1, "platforms": ["Instagram"], "accounts": ["instagram:" + IG], "rules": "Say #ad"}], "posts": TIRED,
        "studio": [vid("old1", posted=day(-3)), vid("old2", posted=day(-4)), vid("old3", posted=day(-5)), vid("new", ok=True, title="new one")],
        "settings": {"editorRoot": "~/ed", "dmUrl": "https://dm.example.com", "dmSource": "deployed"}}
def past(k, **x): return {"k": k, "footage": 0, "sound": 0, "words": 0, "cuts": 0, **x}

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx, pg, errs = await new_page(b, DATA, w=1440, h=1000)
        ops = lambda op: pg.evaluate("op => window.__MSGS__.filter(m => m.tool && m.tool.op === op).map(m => m.tool)", op)
        async def tell(e): await pg.evaluate("e => ledgerTool(e)", e); await pg.wait_for_timeout(60)
        async def v(i="new"): return next(x for x in (await S(pg))["studio"] if x["id"] == i)
        txt = lambda sel: pg.locator(sel).inner_text()
        async def shot(n):
            if SHOTS: await pg.screenshot(path=f"{SHOTS}/{n}.png")
        acc = [{"ig_id": IG, "ok": True}]
        check("opening the app saves nothing", await pg.evaluate("window.__MSGS__.filter(m => m.save).length") == 0)
        # ---- a format wearing out
        t = await txt("#page"); check("Home says the format is wearing out", "format is wearing out" in t, t[:900]); await shot("home")
        await pg.click("[data-act=tired]"); t = await txt("#modal"); check("…with the numbers behind it", "37% skip" in t and "36% before" in t and "can't tell which" in t, t); await shot("tired")
        await pg.click("#tiredDone")
        check("skip rate up too: not this alert", await pg.evaluate("S.posts.slice(0,4).forEach(p => p.skipRate = 52); accountsTired().length") == 0)
        check("views fine: no alert", await pg.evaluate("S.posts.slice(0,4).forEach(p => { p.skipRate = 37; p.views = 90000; p.history[1].v = 90000; }); accountsTired().length") == 0)
        check("low trials don't set it off", await pg.evaluate("S.posts.slice(0,4).forEach(p => { p.views = 300; p.history[1].v = 300; p.trial = true; }); accountsTired().length + accountDrops().length") == 0)
        await pg.evaluate("S.posts.slice(0,4).forEach((p, i) => { delete p.trial; p.views = p.history[1].v = [5000,8000,12000,15000][i]; })")
        # ---- the check
        await tell({"kind": "editorCheck", "claude": "/x", "skill": True, "root": True}); await tell({"kind": "pubList", "accounts": acc, "jobs": []})
        await pg.click(".tab[data-view=studio]"); await pg.click("[data-vopen=new]"); await pg.wait_for_timeout(60)
        c = (await ops("studioCheck"))[-1]; check("opening it compares it with what went out", c["path"] == "/ed/done/new.mp4" and [x["k"] for x in c["past"]] == ["old1", "old2", "old3"], c)
        check("…and says so", "Comparing it" in await txt("#vd")); check("an old server: no trial switch", "Trial reels need your DM server's update" in await txt("#vd"))
        data = {"secs": 11, "moves": 2, "silent": False, "pieces": True, "firstText": 1.4, "faint": [{"text": "upload your <b>study</b> material", "at": 5.4}], "past": [past("old1", sound=.95, words=.9), past("old2", sound=.9, words=.8), past("old3", sound=.9, words=.8)]}
        await tell({"kind": "studio", "id": "new", "type": "check", "path": "/ed/done/other.mp4", "data": data}); check("an answer about another file is ignored", "Comparing it" in await txt("#vd"))
        await tell({"kind": "studio", "id": "new", "type": "check", "path": "/ed/done/new.mp4", "data": data}); t = await txt("#vd")
        for w in ["Same format as your last ones", "the same sound as 3 of your last 3", "the same caption as 10", "This hook is getting old", "Slow start", "first 2 s", "No words on screen at first", "Hard to read", "at 5.4 s"]: check(f"it says: {w}", w in t, t)
        check("words from the video stay plain text", await pg.locator(".ck-l b b, .ck-l span b").count() == 0); await shot("check")
        await tell({"kind": "pubList", "accounts": acc, "jobs": [], "trials": True})
        check("the switch is off to begin with", not await pg.locator("[data-trial=on]").is_checked() and await pg.locator("[data-trial=auto]").count() == 0)
        await pg.locator("[data-trial=on]").check(); check("on: you share it yourself unless you say so", (await v())["trial"] == "MANUAL" and not await pg.locator("[data-trial=auto]").is_checked())
        await pg.locator("[data-trial=auto]").check(); check("…or Instagram does", (await v())["trial"] == "SS_PERFORMANCE"); await pg.locator("[data-trial=auto]").uncheck(); await shot("switch")
        # ---- a near copy
        await pg.evaluate("vids.check.delete('new'); drawVideo()")
        n = len(await ops("pubSend")); await pg.click("[data-vdo=sched]"); check("not sent while it's still comparing", len(await ops("pubSend")) == n)
        await tell({"kind": "studio", "id": "new", "type": "check", "path": "/ed/done/new.mp4", "data": {**data, "moves": .2, "firstText": 0, "faint": [], "past": [past("old1", footage=.97, sound=.97)]}}); t = await txt("#vd")
        check("a near copy is named", 'Nearly the same video as "old1"' in t and "97%" in t and "can't go out as a trial" in t, t); await shot("copy")
        await pg.click("[data-vdo=sched]"); check("…and can't go out as a trial", len(await ops("pubSend")) == n)
        await pg.locator("[data-trial=on]").uncheck(); await pg.click("[data-vdo=sched]"); s = (await ops("pubSend"))[-1]; check("…but can as a normal reel", len(await ops("pubSend")) == n + 1 and s["trial"] == "", s)
        # ---- a trial goes out
        await tell({"kind": "studio", "id": s["id"], "type": "job", "status": "queued"}); await pg.click("[data-vdo=off]"); await tell({"kind": "studio", "id": s["id"], "type": "taken"})
        await pg.evaluate("vids.check.delete('new'); drawVideo()"); await tell({"kind": "studio", "id": "new", "type": "check", "path": "/ed/done/new.mp4", "data": {**data, "moves": .2, "firstText": 0, "faint": [], "past": []}})
        await pg.locator("[data-trial=on]").check(); await pg.click("[data-vdo=sched]"); s = (await ops("pubSend"))[-1]; check("it's sent as a trial", s["trial"] == "MANUAL", s)
        await tell({"kind": "studio", "id": s["id"], "type": "job", "status": "queued", "trial": "MANUAL"}); check("…and says so while it waits", "goes out as a trial reel" in await txt("#vd"))
        N = lambda h, views, skip, watch, likes, shares: {"h": h, "views": views, "skip": skip, "watch": watch, "likes": likes, "shares": shares}
        job = lambda **k: {"id": s["id"], "status": "posted", "permalink": "https://www.instagram.com/reel/TRIAL1xyz/", "trial": "MANUAL", "postedAt": now - 30 * 3600, **k}
        await tell({"kind": "pubList", "accounts": acc, "trials": True, "jobs": [job(stats={"d1": N(24.2, 900, 31, 7.5, 50, 12), "now": N(30, 1000, 31, 7.5, 55, 13)})]}); x = await v()
        check("posted, with its 24-hour numbers", x["posted"] == day(0) and x["wentAt"] == now - 30 * 3600, x)
        await tell({"kind": "pubList", "accounts": acc, "trials": True, "jobs": [job(stats={"d1": N(24.2, 900, 31, 7.5, 50, 12)})]}); check("numbers kept", (await v())["stats"]["d1"]["skip"] == 31)
        check("a trial doesn't fill today's post", await pg.evaluate("todayRow(S.campaigns[0]).done") == 0)
        await pg.evaluate("""([at, d1]) => { closeModal(); vids.open = ''; const o = S.studio.find(x => x.id === 'new'); S.studio.push(...normalize({campaigns: S.campaigns, studio: [
          {...o, id: 'tb', hook: 'The other <i>hook</i>', jid: 'jobbbbb', stats: {d1: d1[0]}}, {...o, id: 'tc', hook: 'A quiet one', jid: 'jobcccc', stats: {d1: d1[1]}}, {...o, id: 'td', hook: 'Just posted', jid: 'jobdddd', wentAt: at, stats: null}]}).studio); render(); }""", [now - 3 * 3600, [N(24.3, 700, 44, 5, 20, 3), N(24.1, 40, 20, 9, 9, 9)]])
        t = await txt("#page"); check("the scoreboard names the winner", "is the best of these at 24 hours" in t and "Winner" in t and "Too few views to judge yet" in t and "Numbers in about 21 hours" in t, t)
        check("…as plain text", await pg.locator(".tr-row i").count() == 0); await pg.locator("#trialBy").scroll_into_view_if_needed(); await shot("board")
        check("40 views can't win", await pg.evaluate("trialWinner(trialsOut(), 'd1').v.id") == "new")
        check("close calls aren't called", await pg.evaluate("n => { const a = {stats: {d1: n}}, b = {stats: {d1: {...n, skip: n.skip + 1}}}; return trialWinner([a, b], 'd1').close }", N(24, 900, 30, 7, 50, 12)))
        check("numbers read days late aren't compared", await pg.evaluate("n => trialWinner([{stats: {d1: n}}, {stats: {d1: {...n, h: 70}}}], 'd1').few", N(24, 900, 30, 7, 50, 12)))
        await pg.click("#trialBy [data-tb=d3]"); check("72 hours: nothing to call yet", "It takes two trials" in await txt("#page")); await pg.click("#trialBy [data-tb=d1]")
        await tell({"kind": "pubList", "accounts": acc, "trials": True, "jobs": []}); check("one notification for a winner", len(await pg.evaluate("Object.keys(S.alerts.sent).filter(k => k.startsWith('trial:'))")) == 1)
        # its post, once it syncs in
        await pg.evaluate("d => { S.posts.push({id: 'pt', campaignId: 'c1', title: 'x', platform: 'Instagram', postedOn: d, views: 11, url: 'https://www.instagram.com/reel/TRIAL1xyz/', history: []}); matchHooks(); render(); }", day(0))
        check("its post is marked as a trial", await pg.evaluate("S.posts.find(p => p.id === 'pt').trial") is True)
        await pg.click("[data-vdo=shared][data-v=new]"); check("shared: it counts with the rest", (await v())["shared"] and await pg.evaluate("S.posts.find(p => p.id === 'pt').trial") is None)
        await pg.evaluate("openPage('p0')"); await pg.click("[data-ptrial]"); check("a trial posted by hand can be marked", await pg.evaluate("S.posts.find(p => p.id === 'p0').trial") is True and "not compared" in await txt("#page")); await pg.click("[data-ptrial]")
        # ---- the next test
        await pg.click(".tab[data-view=studio]"); await pg.click("[data-act=next]"); a = (await ops("ask"))[-1]
        check("Claude gets what worked and what's repeated", all(w in a["prompt"] for w in ["120K views", "POV: physics finally", "Say #ad", "Trial reels", "31% skipped"]), a["prompt"]); check("…and it shows it's working", "Looking at what worked" in await txt("#nxBox"))
        D = {"idea": "Film it on the bus.", "hook": "my bus ride <u>got</u> me an A", "first": "You sit down", "shots": ["One", "Two", "Three"], "sound": "Bus noise", "caption": "Try it #ad", "why": "New place"}
        await tell({"kind": "answer", "id": a["id"], "data": D}); 
        if "my bus ride" not in await txt("#nxBox"): await pg.evaluate("([i, d]) => gotAnswer({id: i, data: d})", [a["id"], D])
        t = await txt("#nxBox"); check("one idea with shots", "my bus ride <u>got</u> me an A" in t and "Three" in t, t); await shot("next")
        await pg.click("[data-nx=ask]"); a = (await ops("ask"))[-1]; check("another: not the same again", "Film it on the bus." in a["prompt"]); await pg.evaluate("([i, d]) => gotAnswer({id: i, data: d})", [a["id"], D])
        await pg.click("[data-nx=save]"); pl = (await S(pg))["plans"][-1]; check("onto the calendar", pl["title"].startswith("my bus ride") and "2. Two" in pl["script"] and pl["date"] > day(0), pl)
        # ---- it all survives a restart
        d = await saved(pg); r = await pg.evaluate("d => normalize(d)", d); o = next(x for x in r["studio"] if x["id"] == "new")
        check("kept over a restart", o["trial"] == "MANUAL" and o["shared"] and o["stats"]["d1"]["views"] == 900 and o["wentAt"], o)
        check("odd saved data is cleaned", await pg.evaluate("(() => { const x = normalize({campaigns: S.campaigns, studio: [{id: 'z', campaignId: 'c1', raw: '/a', trial: 'now', stats: {d1: 'x', d3: {views: 'NaN', skip: -4}}, wentAt: 'x'}], posts: [{id: 'q', trial: 'yes'}]}); return x.studio[0].trial === '' && !x.studio[0].wentAt && !(x.posts[0] || {}).trial })()"))
        await pg.set_viewport_size({"width": 860, "height": 800}); await pg.click(".tab[data-view=studio]"); check("no sideways scroll at 860", await pg.evaluate("document.documentElement.scrollWidth <= innerWidth && document.getElementById('main').scrollWidth <= document.getElementById('main').clientWidth")); await shot("small")
        check("no page errors", not errs, errs); await ctx.close(); await b.close()
    bad = [r for r in results if not r[0]]; print(f"\n{len(results) - len(bad)}/{len(results)} passed")
asyncio.run(main())
