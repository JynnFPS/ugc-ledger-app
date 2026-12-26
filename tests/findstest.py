# Before you edit, hooks and sounds to try, and the background tick. Run: python3 tests/findstest.py [folder for pictures]
import asyncio, datetime, json, pathlib, sys
exec(pathlib.Path(__file__).with_name("deeptest.py").read_text().split("async def main():")[0])
SHOTS = sys.argv[1] if len(sys.argv) > 1 else ""
def day(n): return (datetime.date.today() + datetime.timedelta(days=n)).isoformat()
def vid(i, ago, **k): return {"id": i, "campaignId": k.pop("c", "c1"), "title": k.pop("title", i), "raw": f"/ed/raw/{i}.mov", "out": f"/ed/done/{i}.mp4", "made": day(-ago), "posted": day(-ago), "secs": 11, **k}
BRIDGE, CONE = "bending moment under the truck", "How fast does the water rise?"
DATA = {"version": 2, "campaigns": [{"id": "c1", "name": "Study app", "status": "active", "base": 20, "postsPerDay": 1, "platforms": ["Instagram"], "learn": ["tiktok:@ok.one", "bad; rm", 7], "usual": ["okwords", "a b", 3]}, {"id": "c2", "name": "Game clips", "status": "active", "base": 20, "postsPerDay": 1, "platforms": ["Instagram"]}],
        "posts": [], "studio": [vid("p1", 1), vid("p2", 2), vid("p3", 3), vid("p4", 60), vid("other", 1, c="c2"), {**vid("new", 0, title="Tonight's take"), "posted": "", "out": "", "note": "Sound: \"Noted Song\" by X"}], "settings": {"editorRoot": "~/ed"}}
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx, pg, errs = await new_page(b, DATA, w=1440, h=1100); pg.set_default_timeout(4000)
        async def tell(e): await pg.evaluate("e => ledgerTool(e)", e); await pg.wait_for_timeout(60)
        async def shot(n):
            if SHOTS: await pg.wait_for_timeout(250); await pg.screenshot(path=f"{SHOTS}/{n}.png")
        ops = lambda op: pg.evaluate("op => window.__MSGS__.filter(m => m.tool && m.tool.op === op).map(m => m.tool)", op)
        text = lambda s="#modal": pg.locator(s).inner_text()
        check("only real accounts and plain words are kept", await pg.evaluate("[camp('c1').learn.join(), camp('c1').usual.join(), camp('c2').learn.length].join('|')") == "tiktok:@ok.one|okwords|0")
        await tell({"kind": "editorCheck", "claude": "/x", "skill": True, "root": True}); await pg.click(".tab[data-view=studio]")
        # ---- before you edit
        await pg.click("[data-vopen=new]"); a = await ops("studioScreen")
        check("opening a raw clip reads its screens", len(a) == 1 and a[0]["path"] == "/ed/raw/new.mov")
        check("…against this campaign's own recent ones", [x["k"] for x in a[0]["past"]] == ["p1", "p2", "p3"], a)
        check("it says it's checking", "Checking if you've shown" in await text())
        lines = [{"t": BRIDGE, "secs": 12, "from": 11, "to": 22, "in": ["p1", "p2", "p3"]}, {"t": "Truck crossing <b>a</b> bridge", "secs": 9, "from": 11, "to": 21, "in": ["p1", "p2", "p3"]},
                 {"t": CONE, "secs": 10, "from": 25, "to": 36, "in": ["p1", "p2", "p3"]}, {"t": "seen just once before", "secs": 9, "from": 1, "to": 9, "in": ["p1"]}, {"t": "only a flash of this", "secs": 1.5, "from": 1, "to": 2, "in": ["p1", "p2", "p3"]}]
        await tell({"kind": "studio", "id": "new", "type": "screen", "path": "/ed/raw/old.mov", "data": {"n": 3, "same": [], "lines": lines}}); check("an answer about another file is ignored", "Checking if" in await text())
        await tell({"kind": "studio", "id": "new", "type": "screen", "path": "/ed/raw/new.mov", "data": {"n": 3, "same": [], "lines": lines}}); t = await text()
        check("it names each demo once", f'"{BRIDGE}" and "{CONE}" were also in your last 3 videos.' in t, t[:600]); check("…not what came up once, or flashed by", "just once" not in t and "flash" not in t)
        check("the edit can still start", await pg.locator("#vd [data-vdo=edit]").last.is_enabled()); await shot("demo")
        await pg.evaluate("closeModal()"); await pg.wait_for_timeout(80); await pg.evaluate("render()"); check("the card says so too", "Same demo as your last 3 videos" in await text(".st-card[data-vid=new]")); await shot("card")
        await pg.click("[data-vopen=new]"); await pg.click("[data-vdo=usual]"); t = await text(); check("That's fine stops the warning", "Same demo" not in t and "No demo here that keeps coming up" in t); check("…and is remembered", len(await pg.evaluate("camp('c1').usual")) == 4)
        await pg.evaluate("rawOf.get('new').d.same = ['p2']; drawVideo()"); check("the same recording again is called out", "You've used this clip before" in await text())
        await pg.evaluate("camp('c1').usual = []; rawOf.get('new').d.same = []; byId(S.studio, 'new').out = '/ed/done/new.mp4'; drawVideo()"); check("after the edit it's in Before you post", "Before you edit" not in await text()); await pg.evaluate("byId(S.studio, 'new').out = ''")
        await pg.evaluate("rawOf.set('new', {key: 'k', path: '/ed/raw/new.mov', run: true})"); await tell({"kind": "studio", "id": "new", "type": "screen", "path": "/ed/raw/new.mov"}); check("a clip it can't read shows nothing wrong", await pg.evaluate("rawSays(byId(S.studio, 'new')).length") == 0)
        # ---- hooks and sounds
        await pg.evaluate("drawVideo()"); f = await ops("finds"); check("it asks for both, once", sorted(x["what"] for x in f) == ["hooks", "sounds"] and f[0].get("scan") is None, f); check("the niche is one plain word", [x["niche"] for x in f if x["what"] == "hooks"] == ["studyapp"], f)
        snd = lambda t, **k: {"title": t, "artist": k.pop("artist", "Band"), "genre": "", "is": "rising", "rank": k.pop("rank", 5), "charts": k.pop("charts", 3), "used": k.pop("used", [])}
        await tell({"kind": "finds", "what": "sounds", "at": day(0), "error": "", "list": [snd("Big One", charts=9), snd("Jingle Bells"), snd("Used Here", used=[{"client": "Study App", "date": day(-5)}]), snd("Used Long Ago", used=[{"client": "Study App", "date": day(-40)}]), snd("Noted Song"), snd("Elsewhere", used=[{"client": "Game clips", "date": day(-2)}])]})
        t = await text(".fi"); check("rising sounds, most charts first", t.index("Big One") < t.index("Elsewhere") and "Used Long Ago" in t); check("…without holiday songs or ones used lately", not any(x in t for x in ["Jingle", "Used Here", "Noted Song"]), t); check("fresh charts aren't fetched again", len([x for x in await ops("finds") if x.get("refresh")]) == 0)
        hk = lambda on, said, x, **k: {"onscreen": on, "spoken": said, "outlier": x, "account": "@ok.one", "url": k.get("url", "https://www.tiktok.com/@ok.one/video/1")}
        await tell({"kind": "finds", "what": "hooks", "cid": "c1", "type": "list", "error": "", "skipped": ["@gone"], "list": [hk("MESSY » TEXT | HERE", "If you like Legos, pick this one. Second sentence here.", 44.4), hk("How much do engineers make? Reply to Sam's comment", "ranking them", 21.2), hk("A <img src=x onerror=alert(1)> hook here", "", 6.5, url="javascript:alert(1)"), hk("Below the usual one", "", 1.1)]}); t = await text(".fi")
        check("messy screen text gives way to what was said", "If you like Legos, pick this one." in t and "Second sentence" not in t and "MESSY" not in t, t); check("replies are left out of the hook", "How much do engineers make?" in t and "Reply to" not in t); check("how far above usual", "44x @ok.one's usual views" in t and "Below the usual" not in t); check("a link is only a web link", await pg.locator(".fi a").count() == 2 and await pg.locator(".fi img").count() == 0); check("it says who it couldn't use", "Couldn't use @gone" in t); await shot("finds")
        await pg.click("[data-fi=hook] >> nth=1"); await pg.click("[data-fi=sound] >> nth=0"); n = await pg.evaluate("byId(S.studio, 'new').note"); check("a click adds it to the notes", n.startswith('Sound: "Noted Song"') and 'in new words that fit this product: "How much do engineers make?"' in n and 'Sound: "Big One" by Band' in n, n); check("…and that sound is then taken", "Big One" not in await text(".fi"))
        await pg.click("[data-fi=edit]"); check("creators start from the saved ones", await pg.input_value("#fiWho") == "@ok.one"); await pg.fill("#fiWho", "@one, https://www.tiktok.com/@two?x=1\ninstagram:@three\nnot an/account\n@one"); await pg.wait_for_timeout(50)
        await pg.click("[data-fi=guess]"); q = (await ops("ask"))[-1]; check("Suggest some asks Claude", "TikTok" in q["prompt"]); await tell({"kind": "ask", "id": q["id"], "data": {"handles": ["@four", "five six", "@one"]}}); v = await pg.input_value("#fiWho"); check("…and adds to the list", "@four" in v and "five" not in v, v); await shot("creators")
        await pg.fill("#fiWho", "@one, https://www.tiktok.com/@two?x=1\ninstagram:@three\n@one"); await pg.click("[data-fi=scan]"); s = (await ops("finds"))[-1]
        check("the scan gets clean accounts", s.get("scan") is True and s["accounts"] == ["tiktok:@one", "tiktok:@two", "instagram:@three"], s); check("…which are saved", await pg.evaluate("camp('c1').learn.length") == 3); await tell({"kind": "finds", "what": "hooks", "cid": "c1", "type": "at", "who": "@two"}); check("it says who it's on", "Reading @two" in await text(".fi"))
        await tell({"kind": "finds", "what": "hooks", "cid": "c1", "type": "list", "error": "TikTok didn't answer", "skipped": [], "list": []}); t = await text(".fi"); check("a failed scan says why, and keeps the old hooks", "TikTok didn't answer" in t and "Legos" in t)
        # ---- adding a clip
        await pg.evaluate("closeModal(); addVideos([{token: 't1', name: 'IMG_1.MOV'}], {cid: 'c1', ms: 0})"); await pg.wait_for_timeout(100); check("the add form shows them", await pg.locator("#mForm .fi").count() == 1); await pg.click("#mForm [data-fi=hook] >> nth=0"); check("…and fills its notes", "Legos" in await pg.input_value("#mf-note")); check("the form is still open", await pg.locator("#mForm").is_visible()); await shot("add")
        await pg.select_option("#mf-cid", "c2"); check("another campaign has its own", (await ops("finds"))[-1]["niche"] == "gameclips" and "Pick a few creators" in await text("#mForm .fi")); await pg.select_option("#mf-kind", "done"); check("not for finished videos", not await pg.locator("#mForm .fi").is_visible()); await pg.evaluate("closeModal()")
        await tell({"kind": "studio", "type": "added", "req": "zz", "id": "nope"})
        await pg.evaluate("finds.tried = ''"); await tell({"kind": "finds", "what": "sounds", "at": day(-4), "error": "", "list": []}); await tell({"kind": "finds", "what": "sounds", "at": day(-4), "error": "offline", "list": []}); check("old charts are fetched again, once a day", len([x for x in await ops("finds") if x.get("refresh")]) == 1)
        # ---- while the window can't be seen
        sync = lambda: pg.evaluate("(() => { let n = 0; const was = maybeAutoSync; maybeAutoSync = () => { n++; }; try { ledgerTick(); } finally { maybeAutoSync = was; } return n; })()")
        check("the tick waits while the page's own timers run", await sync() == 0); await pg.evaluate("pageBeat = Date.now() - 120e3"); check("…and takes over when they stop", await sync() == 1)
        k = await pg.evaluate("(() => { S.campaigns[0].notes = 'kept'; save(); const b = window.__MSGS__.filter(m => m.save).length; pageBeat = 0; ledgerTick(); return window.__MSGS__.filter(m => m.save).length - b; })()"); check("a tick saves at once", k == 1, k)
        await pg.set_viewport_size({"width": 700, "height": 900}); await pg.evaluate("openVideo('new')"); await pg.wait_for_timeout(100); check("nothing runs off a narrow window", await pg.evaluate("document.querySelector('#modal').scrollWidth <= document.querySelector('#modal').clientWidth + 1")); await shot("narrow")
        check("saved data reads back the same", await pg.evaluate("(() => { const n = normalize(JSON.parse(JSON.stringify(S))); return JSON.stringify(n.campaigns) === JSON.stringify(S.campaigns); })()")); check("no page errors", not errs, errs); await b.close()
    bad = [r for r in results if not r[0]]; print(f"\n{len(results) - len(bad)}/{len(results)} passed")
asyncio.run(main())
