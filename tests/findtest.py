# Search and do (⌘K), Back, the menu bar and Studio's empty stages. Run: python3 tests/findtest.py
import asyncio, datetime, json, pathlib
exec(pathlib.Path(__file__).with_name("deeptest.py").read_text().split("async def main():")[0])
def day(n): return (datetime.date.today() + datetime.timedelta(days=n)).isoformat()
POSTS = [{"id": f"p{i}", "campaignId": "c1" if i % 2 else "c2", "title": t, "platform": "TikTok", "postedOn": day(-i - 1), "views": 1000 * (i + 1), "url": f"https://www.tiktok.com/@me/video/70{i}?x=1", "history": [{"d": day(-i - 1), "v": 1000 * (i + 1)}]} for i, t in enumerate(["Café run <b>x</b>", "Physics hook", "My gym bag", "Lab notes"])]
DATA = {"version": 2, "campaigns": [{"id": "c1", "name": "Ahab", "brand": "Whale Co", "status": "active", "base": 20, "postsPerDay": 1, "accounts": [], "platforms": ["TikTok"], "handles": {"TikTok": "@me"}}, {"id": "c2", "name": "Glow <i>", "status": "active", "base": 50, "accounts": [], "platforms": ["TikTok"], "handles": {}}],
        "posts": POSTS, "payments": [], "plans": [{"id": "pl", "campaignId": "c1", "title": "Whiteboard idea", "date": day(3)}], "settings": {"editorRoot": "/ed", "goal": 500},
        "studio": [{"id": "vv1", "campaignId": "c1", "title": "Raw desk", "raw": "/ed/a.mov", "out": "/ed/a_v1.mp4", "made": day(0), "secs": 20}]}

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx, pg, errs = await new_page(b, DATA); pg.set_default_timeout(6000); ev = pg.evaluate
        txt = lambda sel: pg.locator(sel).inner_text(); bars = lambda: ev("window.__MSGS__.filter(m => m.bar).map(m => m.bar)")
        async def find(q): await ev("ledgerCommand('find')") if await pg.locator("#ck").is_hidden() else None; await pg.fill("#ckQ", q)
        rows = lambda: pg.locator(".ck-i").all_inner_texts()
        # opening and closing
        await pg.click(".find"); check("the button opens it, ready to type", await ev("document.activeElement.id") == "ckQ"); t = await txt("#ckList")
        check("before typing: what's next, things to do, pages", "Next for you" in t and "Log a payment" in t and "Earnings" in t, t)
        await pg.keyboard.press("Escape"); check("Esc closes it and gives focus back", await pg.locator("#ck").is_hidden() and await ev("document.activeElement.className") == "find")
        await ev("ledgerCommand('find')"); await ev("ledgerCommand('find')"); check("⌘K again closes it", await pg.locator("#ck").is_hidden())
        # finding things
        await find("cafe"); r = await rows(); check("accents don't matter, titles are plain text", "Café run <b>x</b>" in r[0] and await pg.locator("#ckList b b, #ckList i").count() == 0, r)
        await find("ahab physics"); r = await rows(); check("words can come from the title and the campaign", len(r) == 1 and "Physics hook" in r[0], r)
        await find("gym"); await pg.keyboard.press("Enter"); check("Enter opens the video", await ev("view + vp.id") == "videop2" and await pg.locator("#ck").is_hidden())
        await find("raw desk"); r = await rows(); check("Studio videos are in it", "In Studio" in await txt("#ckList") and "To check" in r[0], r); await pg.click(".ck-i >> nth=0"); check("…and open", await pg.locator("#vd").count() == 1 and await ev("view") == "studio"); await ev("closeModal()")
        await find("whiteboard"); check("plans are in it", "Planned" in await txt("#ckList")); await find("tiktok me"); await find("whale"); await pg.keyboard.press("Enter"); check("a brand's name finds its campaign", await ev("openCampaign") == "c1"); await ev("closeDrawer()")
        await find("goal"); i = [k for k, x in enumerate(await rows()) if "Monthly goal" in x]; await pg.click(f"[data-ck='{i[0]}']"); check("a setting opens and lights up", await ev("view") == "settings" and "Monthly goal" in await txt(".trow.lit"))
        await find("zzqq"); check("nothing found says so", "Nothing matches" in await txt("#ckList") and await pg.get_attribute("#ckQ", "aria-activedescendant") is None); await pg.keyboard.press("Enter"); check("…and Enter does nothing", await pg.locator("#ck").is_visible())
        await pg.fill("#ckQ", "e"); await pg.keyboard.press("ArrowUp"); n = await pg.locator(".ck-i").count(); check("arrows go round", await pg.get_attribute("#ckQ", "aria-activedescendant") == f"ck{n - 1}" and await pg.locator(".ck-i[aria-selected=true]").count() == 1); await pg.keyboard.press("ArrowDown"); check("…both ways", await ev("ck.i") == 0)
        # payments and links
        saves = await ev("S.payments.length"); await find("$45.50 ahab"); r = await rows(); check("an amount and a name is a payment", "$45.50 from Ahab" in r[0] and "owe you" in r[0], r); await pg.keyboard.press("Enter"); check("…filled in, not saved until you press it", await pg.input_value("#mForm [name=amount]") == "45.5" and await pg.input_value("#mForm [name=campaignId]") == "c1" and await ev("S.payments.length") == saves)
        await pg.fill("#mForm [name=note]", "PayPal"); await ev("ledgerCommand('find')"); check("it doesn't open over a form", await pg.locator("#ck").is_hidden()); v = await ev("view"); await ev("ledgerCommand('go:earnings')"); check("⌘ and a number doesn't throw a form away", await ev("view") == v and await pg.locator("#mForm").count() == 1); await ev("closeModal()")
        await find("0"); check("no payment of nothing", "Log a payment\n$" not in await txt("#ckList")); await find("500 nobody"); check("…or from nobody", "from" not in await txt("#ckList"))
        await find("https://tiktok.com/@me/video/701/"); await pg.keyboard.press("Enter"); check("a link you've logged opens that video", await ev("view + vp.id") == "videop1")
        await find("https://www.instagram.com/reel/NEW/"); await pg.keyboard.press("Enter"); check("a new link logs it, platform and all", await pg.input_value("#mForm [name=url]") == "https://www.instagram.com/reel/NEW/" and await pg.input_value("#mForm [name=platform]") == "Instagram"); await ev("closeModal()")
        await find("a"); await ev("(() => { const r = document.querySelectorAll('#ckList [data-ck]')[2], m = (x) => r.dispatchEvent(new MouseEvent('mousemove', {bubbles: true, clientX: x, clientY: 9})); m(50); window.__I = [ck.i]; m(50); window.__I.push(ck.i); m(51); window.__I.push(ck.i); })()"); check("a mouse just resting there doesn't change the pick, a moving one does", await ev("window.__I") == [0, 0, 2], await ev("window.__I"))
        await find("javascript:alert(1)"); check("other kinds of link aren't links", "Log this post" not in await txt("#ckList")); await pg.keyboard.press("Escape"); await pg.keyboard.press("Escape")
        # every action opens something without an error
        for k in range(await ev("ckActs().length")): await ev("k => { const a = ckActs()[k]; if (!/Export|mode/.test(a.t)) a.run(); if (rv.on) closeReview(); closeModal(); closeDrawer(); }", k)
        check("every action works", not errs, errs)
        # Back
        await ev("trail.list = []; goTo('analytics'); goTo('posts')"); await pg.set_viewport_size({"width": 1180, "height": 420}); await pg.wait_for_timeout(120); await ev("$('main').scrollTop = 90"); top = await ev("$('main').scrollTop"); await ev("openPage('p3')"); await ev("render()"); await pg.click("[data-back]"); check("Back returns to the same spot", await ev("view") == "posts" and top > 0 and await ev("$('main').scrollTop") == top, top)
        await ev("ledgerCommand('back')"); check("…and again to the page before", await ev("view") == "analytics"); await ev("openPage('p0'); openPage('p1'); S.posts = S.posts.filter(x => x.id !== 'p0'); goBack()"); check("a deleted video is skipped", await ev("view") == "analytics"); await ev("trail.list = []; goBack()"); check("nowhere to go back to is fine", await ev("view") == "analytics" and not errs)
        await pg.set_viewport_size({"width": 1180, "height": 760}); await ev("ledgerCommand('go:plan')"); check("⌘5 opens Calendar", await ev("view") == "plan"); await ev("ledgerCommand('go:constructor')"); check("an unknown page does nothing", await ev("view") == "plan")
        # menu bar
        await pg.wait_for_timeout(450); m = (await bars())[-1]; check("menu bar: today, the month, to-dos", m["on"] and m["info"][0].startswith("Today") and "of $500" in m["info"][1] and any("Raw desk" in x for x in m["todo"]) and len(m["todo"]) <= 5, m)
        n = len(await bars()); await ev("render(); render()"); await pg.wait_for_timeout(450); check("nothing new, nothing sent", len(await bars()) == n)
        k = [i for i, x in enumerate(m["todo"]) if "Raw desk" in x][0]; await ev("k => ledgerCommand('bar:' + k)", k); check("clicking one does what its button does", await pg.locator("#vd").count() == 1); await ev("closeModal(); ledgerCommand('bar:99')")
        await ev("S.settings.menuBar = false; commit()"); await pg.wait_for_timeout(450); check("switched off, it goes", (await bars())[-1] == {"on": False}); check("the choice is kept", await ev("normalize(JSON.parse(JSON.stringify(S))).settings.menuBar") is False)
        # Studio
        await ev("goTo('studio')"); check("only stages with something in them", await pg.locator(".st-col").count() == 1 and "To check" in await txt(".st-board")); await pg.click("[data-act=phoneHide]"); check("No thanks hides the phone tip", await pg.locator(".ph").count() == 0 and await ev("S.settings.phoneAsk") is False)
        # the count up ends on the real number
        await ev("goTo('overview')"); await ev("rolled.month = 0; roll(document.querySelector('[data-roll=month]'), 0, 100)"); await pg.wait_for_timeout(1100); check("the count up ends on the real number", await txt("[data-roll=month]") == await ev("money(Math.round(forecast().soFar))"))
        for w, h, th in ((1180, 760, "light"), (980, 620, "dark")):
            await pg.set_viewport_size({"width": w, "height": h}); await pg.wait_for_timeout(120); await ev("t => setTheme(t)", th); await find("a"); box = await pg.locator(".ck-box").bounding_box(); check(f"fits at {w}", box["y"] + box["height"] <= h and await ev("document.documentElement.scrollWidth <= innerWidth"), box)
        check("no page errors", not errs, errs); await b.close()
    bad = [r for r in results if not r[0]]; print(f"\n{len(results) - len(bad)}/{len(results)} passed")
asyncio.run(main())
