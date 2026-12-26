# Copy stats: the message for a coach. Run: python3 tests/sharetest.py
import pathlib
exec(pathlib.Path(__file__).with_name("hooktest.py").read_text().split("\nasync def main():")[0].replace("__file__", repr(str(pathlib.Path(__file__)))))
D2 = book([vid("n1", 0, 4000, title="POV *finals* week #study #fyp", skip=22, watchSecs=7.4, likes=300, comments=12, shares=9, secs=20)])
D2["campaigns"].append(ca("b", "Glow")); D2["posts"].append(post("g1", "b", 0, 900))

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx, pg, errs = await new_page(b, D2); pg.set_default_timeout(6000); ev = pg.evaluate; txt = lambda s: pg.locator(s).inner_text(); val = lambda: pg.input_value("#shText")
        await ev("goTo('analytics')"); await pg.click("[data-act=share]"); check("Videos has the button", "Copy stats" in await txt("#modal h2")); await pg.select_option("#shWhen", "week"); await pg.select_option("#shCamp", "a"); t = await val()
        check("a week for one campaign", t.startswith("**Ahab, this week**") and "Glow" not in t and "Videos posted: 1" in t, t); check("each video with its numbers", "4K views, 300 likes, 12 comments, 9 shares, 22% skipped in 3 s, watched 7.4 s of 20 s" in t, t)
        check("hashtags gone, stars safe, no link previews", "POV \\*finals\\* week" in t and "#fyp" not in t and "<https://www.instagram.com/reel/n1xx/>" in t, t); check("money stays out unless asked", "earned" not in t.lower() and "$" not in t, t)
        await pg.check("[data-sh=earned]"); t = await val(); check("…and comes in when asked", "Earned: $" in t, t); await pg.uncheck("[data-sh=earned]")
        for k in ("links", "videos", "hooks", "discord"): await pg.uncheck(f"[data-sh={k}]")
        t = await val(); check("everything off: just the totals, plain", "http" not in t and "*" not in t and "skipped" not in t.lower() and "Views gained: " in t and "\nVideos\n" not in t, t)
        for k in ("links", "videos", "hooks", "discord"): await pg.check(f"[data-sh={k}]")
        await pg.select_option("#shWhen", "all"); t = await val(); tot = await ev("compact(campaignTotals(camp('a')).views)"); check("all time matches the campaign's total", f"Views: {tot}" in t and "Videos posted: 10" in t, (tot, t)); check("best and typical", "Best: Video o8, 12K views" in t and "Typical video: " in t, t)
        await pg.select_option("#shWhen", "last5"); t = await val(); check("last 5 videos", t.count(" views, ") >= 4 and t.count("/reel/") == 5, t)
        await pg.select_option("#shWhen", "last"); t = await val(); check("the latest one on its own", t.count("/reel/") == 1 and "posted" in t, t)
        await pg.select_option("#shWhen", "month"); r = await ev("(() => { const w = shareSpan('month'); return [w.from, w.to, compact(rangeStats(w.from, w.to, 'a').views)]; })()"); t = await val(); check("a month matches the Videos page's numbers", f"Views gained: {r[2]}" in t, (r, t))
        await pg.select_option("#shCamp", ""); check("all campaigns names them together", "All campaigns" in await val())
        await pg.select_option("#shWhen", "lastWeek"); await pg.select_option("#shCamp", "b"); check("nothing to send says so, and can't be copied", "Nothing to send" in await txt("#shNote") and await pg.locator("#shCopy").is_disabled())
        spans = await ev("(() => { const real = today; const out = []; for (const d of ['2027-03-31', '2027-01-01', '2028-02-29']) { window.today = () => d; } return SHARE.slice(0, 5).map(([k]) => shareSpan(k)).every((w) => w.from <= w.to && (!w.prev || (w.prev[0] <= w.prev[1] && w.prev[1] < w.from))); })()"); check("every period starts before it ends, and compares with an earlier one", spans)
        await pg.select_option("#shWhen", "week"); await pg.select_option("#shCamp", "a"); await pg.fill("#shText", "hey coach\n" + await val()); await ev("window.__C = ''; document.addEventListener('copy', () => { window.__C = document.activeElement.value; })"); await pg.click("#shCopy"); check("what you typed is copied too", (await ev("window.__C")).startswith("hey coach\n**Ahab"), await ev("window.__C")); check("and it says so", "Stats copied" in await txt("body"))
        await ev("openPage('n1')"); await pg.click("[data-act=share]"); t = await val(); check("a video's page copies that video", t.startswith("**POV") and "4K views" in t and await pg.locator("#shWhen").count() == 0, t); await pg.keyboard.press("Escape")
        await ev("openDrawer('b')"); await pg.click("#drawer [data-act=share]"); check("a campaign copies that campaign", await pg.input_value("#shCamp") == "b"); await pg.keyboard.press("Escape"); await ev("closeDrawer()")
        await ev("shareBox()"); check("it remembers the period", await pg.input_value("#shWhen") == "week"); await ev("S.posts.push(...Array.from({length: 30}, (_, i) => ({...S.posts[0], id: 'z' + i, linked: '', postedOn: today(), title: 'A fairly long title for a video number ' + i}))); shareBox({cid: 'a', when: 'week'})"); t = await val(); check("a long list is cut, and Discord's limit is mentioned", "and 16 more" in t and "Discord takes 2,000" in await txt("#shNote"), (len(t), await txt("#shNote")))
        # link clicks from the auto-DM server
        await ev("closeModal(); S.posts = S.posts.filter((p) => p.id[0] !== 'z'); S.settings.dmSource = 'deployed'; S.settings.dmUrl = 'https://dm.example.com'; Object.assign(share, {videos: true, links: true, clicks: true, hooks: true, earned: false, discord: true}); window.__MSGS__.length = 0; shareBox({cid: 'a', when: 'all'})"); t = await val()
        check("asks the server, and says it's waiting", "link click" not in t.lower() and "Getting link clicks" in await txt("#shNote") and any(m.get("tool", m).get("op") == "dmLedger" for m in await ev("window.__MSGS__") if isinstance(m.get("tool", m), dict)), (t[:200], await ev("window.__MSGS__")))
        LED = {"accounts": [{"ig_id": "1784100000000001", "username": "x", "health": {}, "posts": [{"permalink": "https://www.instagram.com/reel/n1xx1/", "comments": 9, "dms": 8, "follows": 1, "clicks": 0}, *[{"permalink": f"https://www.instagram.com/reel/{i}xxx/", "comments": 50, "dms": d, "follows": 4, "clicks": c} for i, d, c in (("o0", 1200, 340), ("o1", 60, 1))]]}]}
        await ev("S.posts.forEach((p) => { if (p.campaignId === 'a') { p.url = `https://www.instagram.com/reel/${p.id}xx${p.id === 'n1' ? '1' : 'x'}/`; delete p.linked; } })"); await ev("(e) => gotDmLedger(e)", LED); t = await val()
        check("they come in by themselves", "Link clicks: 341 from 1,268 DMs" in t and "Most clicks: Video o0, 340" in t, t); check("…and on each video, one or many", "340 link clicks" in t and "1 link click," in t and "0 link clicks" in t, t)
        await pg.select_option("#shWhen", "week"); t = await val(); check("a period says which videos the clicks are from", "Link clicks: 0 from 8 DMs (on the video posted in this time)" in t, t)
        await pg.uncheck("[data-sh=clicks]"); check("and can be left out", "link click" not in (await val()).lower()); await pg.check("[data-sh=clicks]"); await pg.fill("#shText", "mine"); await ev("(e) => gotDmLedger(e)", LED); check("what you typed isn't replaced", await val() == "mine")
        await ev("dmInfo.by.forEach((x) => x.clicks = 0); shareBox({cid: 'a', when: 'all'})"); check("no taps counted anywhere: nothing claimed", "link click" not in (await val()).lower())
        # a server that counts by day
        await ev("""(L) => { const h = (n, H) => { const d = new Date(); d.setDate(d.getDate() - n); d.setHours(H, 5, 0, 0); return d.toISOString().slice(0, 13); }, ws = weekStartOf(today()), k = daysBetween(ws, today()), P = L.accounts[0].posts;
          P[0].taps = {}; P[1].taps = {[h(0, 0)]: 7, [h(k + 1, 23)]: 30, [h(k + 7, 0)]: 10, [h(k + 8, 23)]: 20, [h(k + 40, 12)]: 200}; P[2].taps = {[h(0, 0)]: 1}; gotDmLedger(L); shareBox({cid: 'a', when: 'week'}); }""", LED); t = await val()
        check("this week: every click in it, whatever the video's date, in your own days", "\nLink clicks: 8" in t and "Most clicks: Video o0, 7" in t and "posted in this time" not in t, t)
        await pg.select_option("#shWhen", "lastWeek"); t = await val(); check("last week too, against the week before", "\nLink clicks: 40 (up 100% on the week before)" in t, t); await pg.select_option("#shWhen", "all"); check("all time is still the total", "Link clicks: 341 from" in await val())
        await ev("Object.assign(dmInfo, {at: 0, by: new Map()}); gotDmLedger({error: 'timed out'})"); check("a server that's down is said, the rest still copies", "isn't answering" in await txt("#shNote") and "Views:" in await val())
        check("no errors", not errs, errs[:3]); await b.close()
    bad = [r for r in results if not r[0]]; print(f"\n{len(results) - len(bad)}/{len(results)} passed")
asyncio.run(main())
