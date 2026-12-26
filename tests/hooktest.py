# Skip rate and watch time, and the warning when an account's views collapse. Run: python3 tests/hooktest.py
import pathlib
exec(pathlib.Path(__file__).with_name("paytest.py").read_text().split("\nasync def main():")[0])
IG = "instagram:1784100000000001"
def vid(i, ago, v, day2=None, skip=None, **k): return {"id": i, "campaignId": "a", "title": f"Video {i}", "platform": "Instagram", "postedOn": day(-ago), "views": v, "account": IG, "synced": day(0), "linked": f"instagram:{i}xx", "url": f"https://www.instagram.com/reel/{i}xx/", "history": [{"d": day(-ago), "v": round(v * .4)}, {"d": day(-ago + 1), "v": v}] if ago else [{"d": day(0), "v": v}], **({"skipRate": skip} if skip else {}), **k}
def book(new): return {"version": 2, "campaigns": [ca("a", "Ahab", accounts=[IG], platforms=["Instagram"])], "payments": [], "settings": {"editorRoot": "/ed", "guide": "off"}, "alerts": {"seeded": True, "sent": {}},
    "posts": [vid(f"o{n}", 12 + n, 10000 + n * 300, skip=30 + n * 2, watchSecs=5 + n / 10) for n in range(9)] + new}
LOW = [vid("n1", 3, 300), vid("n2", 5, 500), vid("n3", 8, 700)]

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx, pg, errs = await new_page(b, book(LOW)); pg.set_default_timeout(6000); ev = pg.evaluate; txt = lambda s: pg.locator(s).inner_text()
        state = lambda posts: ev("(L) => { const was = S.posts; S.posts = normalize({campaigns: S.campaigns, posts: L}).posts; const d = accountDrop('%s'); S.posts = was; return [d.state, d.run ? d.run.length : 0, d.pct || 0]; }" % IG, book(posts)["posts"])
        base = len(book([])["posts"])
        check("three far under in a row: dropped", await state(LOW) == ["low", 3, 4], await state(LOW))
        check("two aren't enough", (await state(LOW[:2]))[0] == "ok"); check("a normal one in between ends it", (await state([vid("n1", 3, 300), vid("n2", 5, 9000), vid("n3", 8, 700), vid("n4", 9, 700)]))[0] == "ok")
        check("a good new video clears it", (await state([vid("n0", 2, 12000)] + LOW))[0] == "ok"); check("yesterday's video is too new to judge", (await state([vid("n0", 1, 12000)] + LOW))[0] == "low")
        check("half the usual isn't a drop", (await state([vid(f"n{i}", 3 + i, 5000) for i in range(3)]))[0] == "ok"); check("no views at all is a missing number, not a drop", (await state([vid(f"n{i}", 3 + i, 0) for i in range(3)]))[0] == "ok")
        check("videos from over 3 weeks ago don't set it off", (await ev("(() => { const was = S.posts; S.posts = was.map((p) => ({...p, postedOn: addDays(p.postedOn, -30), synced: addDays(p.synced, -20)})); const s = accountDrop('%s').state; S.posts = was; return s; })()" % IG)) == "ok")
        check("too few videos: nothing said", await ev("(() => { const was = S.posts; S.posts = was.slice(-5); const s = accountDrop('%s').state; S.posts = was; return s; })()" % IG) == "learning")
        check("a sync that stopped isn't a drop", await ev("(() => { const was = S.posts; S.posts = was.map((p) => p.id[0] === 'n' ? {...p, synced: p.postedOn} : p); const s = accountDrop('%s').state; S.posts = was; return s; })()" % IG) == "ok")
        await ev("goTo('overview')"); t = await txt(".move"); check("Home says so", "views dropped" in t and "4% of the usual" in t, t)
        await pg.click(".move [data-act=drop]"); t = await txt("#modal"); check("the box shows each video next to what's usual", t.count("usually ") == 4 and "Account Status" in t and "can't tell which" in t, t)
        await pg.click("#modal .hk-row"); check("a video in it opens its page", await ev("view") == "video" and await pg.locator("#modalWrap.open").count() == 0)
        await ev("window.__MSGS__.length = 0; checkDrops(); checkDrops()"); n = [m for m in await ev("window.__MSGS__") if "notify" in m]; check("one notification, not one per sync", len(n) == 1 and "views dropped" in n[0]["notify"]["title"], n)
        await ev("goTo('overview')"); await pg.click(".move [data-act=drop]"); await pg.click("#dropHide"); check("it can be hidden for 2 weeks", "views dropped" not in await txt("#page")); await ev("S.alerts.sent['dropok:%s'] = addDays(today(), -14); render()" % IG); check("…and comes back after that", "views dropped" in await txt("#page"))
        check("Is everything working says it too", await ev("(() => { const x = healthRows().find((r) => /views$/.test(r.name)); return [x.ok, x.btn]; })()") == [False, "Look"])
        await ev("healthBox()"); await pg.locator(".chk", has_text="views").first.locator("button").click(); check("…and its button opens the same box", "views dropped" in await txt("#modal h2")); await pg.click("#dropDone")
        # skip rate and watch time
        r = await ev("(() => { const p = S.posts.find((x) => x.id === 'n1'); updateFromVideo(p, cleanVideo({key: 'instagram:n1xx', url: p.url, title: 'x', postedOn: p.postedOn, views: 300, skip: 41.26, watch: 6.234, account: p.account}, 'instagram')); return [p.skipRate, p.watchSecs]; })()"); check("a sync brings both in", r == [41.3, 6.2], r)
        r = await ev("(() => { const p = S.posts.find((x) => x.id === 'n1'); updateFromVideo(p, cleanVideo({key: 'instagram:n1xx', url: p.url, title: 'x', postedOn: p.postedOn, views: 301}, 'instagram')); return [p.skipRate, p.watchSecs]; })()"); check("a sync without them keeps the last ones", r == [41.3, 6.2], r)
        check("nonsense is dropped when it loads", await ev("normalize({campaigns: S.campaigns, posts: [{...S.posts[0], skipRate: 400, watchSecs: '<b>'}]}).posts.map((p) => [p.skipRate, p.watchSecs])[0].every((x) => x == null)"))
        await ev("openPage('o0')"); t = await txt(".hk-n"); check("a video's page shows both, next to your usual", "30%" in t and "Better than your usual" in t and "5 s" in t, t)
        await ev("openPage('n2')"); check("a video without them shows nothing extra", await pg.locator(".hk-n").count() == 0)
        await ev("goTo('analytics')"); t = await txt(".hk-two"); check("Videos ranks the hooks both ways", t.index("30%") < t.index("Lost the most") < t.index("46%"), t); check("…and the openings", "skip" in await txt(".work-row >> nth=0"))
        await pg.click(".hk-row >> nth=0"); check("…each opens its video", await ev("vp.id") == "o0"); csv = await ev("(() => { window.__MSGS__.length = 0; exportCSV(); return window.__MSGS__.find((m) => m.exportFile).exportFile.text; })()"); check("they're in the export", "Skip rate %" in csv)
        for w in (980, 1280): await pg.set_viewport_size({"width": w, "height": 760}); await ev("goTo('analytics')"); check(f"fits at {w}", await ev("document.querySelector('.main').scrollWidth <= document.querySelector('.main').clientWidth + 1"))
        check("no errors", not errs, errs[:3]); await b.close()
    bad = [r for r in results if not r[0]]; print(f"\n{len(results) - len(bad)}/{len(results)} passed")
asyncio.run(main())
