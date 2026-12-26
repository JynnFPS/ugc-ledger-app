import asyncio, os, pathlib, json, re, datetime
from playwright.async_api import async_playwright

URL = (pathlib.Path(__file__).resolve().parent.parent / "app/index.html").as_uri()
results = []
# Some pages live inside another one now: All videos in Videos, the chats in Studio.
INSIDE = {"posts": ("analytics", "[data-tabs] [data-go=posts]"), "editing": ("studio", "#bEditing")}
async def go(pg, v):
    home, inner = INSIDE.get(v, (v, ""))
    if await pg.locator("#edBack").is_visible(): await pg.click("#edBack")
    await pg.click(f".tab[data-view={home}]")
    if inner and await pg.evaluate("view") != v: await pg.click(inner)
def check(name, cond, info=""):
    results.append((bool(cond), name, info))
    print(("PASS " if cond else "FAIL ") + name + (f"  [{info}]" if info and not cond else ""))

MOCK = """
window.__MSGS__ = [];
window.webkit = { messageHandlers: { ledger: { postMessage: (m) => {
  window.__MSGS__.push(JSON.parse(JSON.stringify(m)));
  if (m.save) setTimeout(() => window.ledgerSaved && window.ledgerSaved(window.__SAVE_OK__ !== false), 0);  // Swift answers each save
} } } };
"""

async def new_page(b, init_data=None, native=True, w=1320, h=860):
    ctx = await b.new_context(reduced_motion="reduce", viewport={"width": w, "height": h})
    pg = await ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.on("console", lambda m: errs.append("console:" + m.text) if m.type == "error" else None)
    pg.on("dialog", lambda d: (errs.append("DIALOG:" + d.message), asyncio.ensure_future(d.dismiss())))
    if native:
        await pg.add_init_script(MOCK + f"window.__LEDGER__ = {json.dumps(init_data)}; window.__NATIVE__ = true;")
    await pg.goto(URL)
    await pg.wait_for_timeout(300)
    # Editing is full-window (the tabs are hidden), so a tab click goes through its Back item first, as a person would.
    click = pg.click
    async def click_via_back(sel, **kw):
        if sel.startswith(".tab[data-view") and await pg.evaluate("document.body.classList.contains('ed-full')"):
            await click("#edBack"); await pg.wait_for_timeout(80)
        return await click(sel, **kw)
    pg.click = click_via_back
    return ctx, pg, errs

async def saved(pg):
    await pg.wait_for_timeout(350)
    msgs = await pg.evaluate("window.__MSGS__.filter(m => m.save)")
    return json.loads(msgs[-1]["save"]) if msgs else None

async def S(pg):
    return await pg.evaluate("JSON.parse(JSON.stringify(S))")

async def modal_fill(pg, vals):
    for k, v in vals.items():
        el = pg.locator(f"#mForm [name={k}]")
        tag = await el.evaluate("e => e.tagName")
        if tag == "SELECT": await el.select_option(v)
        else: await el.fill(str(v))

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(**({"executable_path": os.environ["CHROME"]} if os.environ.get("CHROME") else {}))

        # ---------- 1. empty native start ----------
        ctx, pg, errs = await new_page(b, None)
        check("empty: welcome shown", await pg.locator(".welcome").count() == 1)
        msgs = await pg.evaluate("window.__MSGS__")
        check("empty: no save on boot (never overwrite data at launch)", not any("save" in m for m in msgs), msgs)
        check("empty: theme sent to native on boot", any(m.get("theme") for m in msgs))
        # actions with no campaigns
        await pg.evaluate("ledgerCommand('newPost')")
        await pg.wait_for_timeout(200)
        check("no campaigns: log post shows toast not modal", await pg.locator("#modalWrap.open").count() == 0 and "campaign first" in await pg.locator("#toastMsg").inner_text())
        await pg.evaluate("ledgerCommand('newPayment')"); await pg.wait_for_timeout(100)
        check("no campaigns: log payment safe", await pg.locator("#modalWrap.open").count() == 0)
        for v in ["campaigns", "posts", "earnings", "settings", "overview"]:
            await go(pg, v); await pg.wait_for_timeout(100)
        check("empty: all views render without errors", not errs, errs)

        # ---------- 2. new campaign: the setup pop-up, then the drawer ----------
        await pg.evaluate("ledgerCommand('newCampaign')"); await pg.wait_for_timeout(250)
        check("menu command opens the campaign setup", await pg.locator("#modalWrap.open .modal.wide #ncForm").count() == 1)
        nc_txt = await pg.locator("#ncForm").inner_text()
        check("setup has every section", all(t in nc_txt for t in ["Basics", "Pay per video", "View bonuses", "Posting", "Payment"]))
        await pg.click("#mOk"); await pg.wait_for_timeout(150)
        check("validation: empty name blocks create", await pg.locator("#modalWrap.open").count() == 1 and len((await S(pg))["campaigns"]) == 0)
        async def setk(sel, v):
            await pg.fill(sel, str(v)); await pg.locator(sel).dispatch_event("change")
        await pg.fill("#ncForm [data-k=name]", "<img src=x onerror=alert(1)> Brand page")
        await setk("#ncForm [data-k=brand]", "Brand & Co")
        await setk("#ncForm [data-k=base]", "15")
        await setk("#ncForm [data-k=minViews]", "1000")
        await setk("#ncForm [data-k=postsPerDay]", "3")
        await pg.click("#ncForm [data-tier-add]"); await pg.wait_for_timeout(50)
        await setk("#ncForm [data-tier='0'][data-tk=v]", "10000"); await setk("#ncForm [data-tier='0'][data-tk=b]", "20")
        await pg.select_option("#ncForm [data-k=payEvery]", "weekly"); await pg.wait_for_timeout(50)
        check("pay day hint follows how often they pay", "Friday" in await pg.locator("#ncForm [data-k=payDay]").get_attribute("placeholder"))
        await setk("#ncForm [data-k=payDay]", "Friday")
        await pg.fill("#ncForm [data-handle=TikTok]", "@brand.me")   # still typing when Add is pressed
        await pg.click("#mOk"); await pg.wait_for_timeout(300)
        st = await S(pg); c0 = st["campaigns"][0] if st["campaigns"] else {}
        check("campaign created with its rules", len(st["campaigns"]) == 1 and c0["base"] == 15 and c0["minViews"] == 1000 and c0["tiers"] == [{"v": 10000, "b": 20}] and c0["payEvery"] == "weekly" and c0["postsPerDay"] == 3, c0)
        check("a field still being typed in is kept", c0.get("handles", {}).get("TikTok") == "@brand.me", c0.get("handles"))
        check("drawer opens on new campaign", await pg.locator("#drawer.open").count() == 1)
        check("XSS: name rendered as text", await pg.locator("#drawer img").count() == 0 and "<img" in await pg.locator("#drawerInner h1").inner_text())
        sv = await saved(pg)
        check("native save message is valid ledger JSON", sv and len(sv["campaigns"]) == 1)
        # one-time fee: still to come until it has an earned-on date
        await setk("#dForm [data-k=flat]", "300"); await pg.wait_for_timeout(150)
        check("one-time fee without a date isn't earned", await pg.evaluate("campaignTotals(S.campaigns[0]).earned") == 0 and await pg.evaluate("campaignTotals(S.campaigns[0]).expected") == 300)
        await setk("#dForm [data-k=earnedOn]", await pg.evaluate("today()")); await pg.wait_for_timeout(150)
        check("one-time fee earned once it has a date", await pg.evaluate("campaignTotals(S.campaigns[0]).earned") == 300)
        check("drawer shows owed $300", "$300" in await pg.locator(".mini-stats .owed .v").inner_text())
        # editing a field keeps the form, so Tab moves on to the next field
        await pg.fill("#dForm [data-k=flat]", "350"); await pg.press("#dForm [data-k=flat]", "Tab"); await pg.wait_for_timeout(200)
        check("edit fee in drawer", (await S(pg))["campaigns"][0]["flat"] == 350)
        check("Tab after an edit lands on the next field", await pg.evaluate("document.activeElement.dataset.k") == "earnedOn")
        await pg.fill("#dForm [data-k=name]", "  "); await pg.locator("#dForm [data-k=name]").dispatch_event("change"); await pg.wait_for_timeout(150)
        check("blank name in drawer reverts", (await S(pg))["campaigns"][0]["name"].endswith("Brand page"))
        await pg.click("#drawerInner button[data-act=newPayment]"); await pg.wait_for_timeout(250)
        amt = await pg.locator("#mForm [name=amount]").input_value()
        check("payment modal prefilled with owed amount", amt == "350", amt)
        await pg.fill("#mForm [name=amount]", "0"); await pg.click("#mOk"); await pg.wait_for_timeout(150)
        check("zero payment rejected", await pg.locator("#modalWrap.open").count() == 1)
        await pg.fill("#mForm [name=amount]", "350"); await pg.fill("#mForm [name=note]", "PayPal"); await pg.click("#mOk"); await pg.wait_for_timeout(250)
        check("owed now 0", await pg.evaluate("campaignTotals(S.campaigns[0]).owed") == 0)
        await pg.keyboard.press("Escape"); await pg.wait_for_timeout(300)
        check("Escape closes drawer", await pg.locator("#drawer.open").count() == 0)

        # ---------- 3. CPM campaign, posts, cap, history ----------
        cid = await pg.evaluate("""(() => { const c = normalize({ campaigns: [{ id: 'cpm1', name: 'Clips', cpm: 2, cap: 300, status: 'active', createdAt: today() }] }).campaigns[0]; S.campaigns.push(c); commit(); return c.id; })()""")
        await pg.evaluate("postForm(null, 'cpm1')"); await pg.wait_for_timeout(250)
        sel = await pg.locator("#mForm [name=campaignId]").input_value()
        check("log post preselects campaign", sel == "cpm1", sel)
        check("post form has no typed-in counts", await pg.locator("#mForm [name=views], #mForm [name=likes], #mForm [name=comments], #mForm [name=shares], #mForm [name=saves]").count() == 0)
        await modal_fill(pg, {"title": "Clip one", "url": "https://tiktok.com/@x/1"})
        await pg.keyboard.press("Enter"); await pg.wait_for_timeout(250)
        st = await S(pg)
        check("Enter submits modal; post created", len(st["posts"]) == 1 and st["posts"][0]["views"] == 0)
        await pg.evaluate("setViews(S.posts[0], 100000); S.posts[0].likes = 5000; commit()")
        st = await S(pg)
        check("post history has one point", len(st["posts"][0]["history"]) == 1 and st["posts"][0]["history"][0]["v"] == 100000)
        e = await pg.evaluate("postEarned(S.posts[0])")
        check("CPM earned 100k views x $2 = $200", abs(e - 200) < 1e-9, e)
        await pg.evaluate("setViews(S.posts[0], 200000); commit()")
        e = await pg.evaluate("postEarned(S.posts[0])")
        check("cap applies: 200k views capped at $300", abs(e - 300) < 1e-9, e)
        check("same-day update replaces history point", len((await S(pg))["posts"][0]["history"]) == 1)
        # history across months: views 50k at end of last month, 200k now
        lm = await pg.evaluate("monthEnd(addMonths(curMonth(), -1))")
        await pg.evaluate(f"S.posts[0].history = [{{d: '{lm}', v: 50000}}, {{d: today(), v: 200000}}]; S.posts[0].views = 200000; commit()")
        this_m = await pg.evaluate("monthStats(curMonth())")
        last_m = await pg.evaluate("monthStats(addMonths(curMonth(), -1))")
        # total earned 300 (capped), allocated 25% last month (50k/200k), 75% this month
        check("views attributed by month (150k this month)", this_m["views"] == 150000, this_m)
        check("CPM pay split by views gained: last month $75", abs(last_m["earned"] - 75) < 1e-6, last_m)
        flat_this = 350 if (await pg.evaluate("monthKey(S.campaigns[0].earnedOn)")) == await pg.evaluate("curMonth()") else 0
        check("this month earned = flat $350 + CPM $225", abs(this_m["earned"] - (225 + flat_this)) < 1e-6, this_m)
        check("this month paid = $350", this_m["paid"] == 350, this_m)

        # Posts page: compact rows, no typed-in counts
        await go(pg, "posts"); await pg.wait_for_timeout(200)
        check("posts are compact rows with no inputs", await pg.locator("#page .prow[data-post]").count() == 1 and await pg.locator("#page .post-table input").count() == 0)
        row = await pg.locator("#page .prow[data-post]").first.inner_text()
        check("row shows views, likes and campaign", "200K" in row and "5K" in row and "Clips" in row, row)
        await pg.click("#page .prow .camp[data-open=cpm1]"); await pg.wait_for_timeout(400)
        check("campaign name opens its drawer", await pg.locator("#drawer.open").count() == 1 and await pg.locator("#drawerInner input[data-field]").count() == 0)
        await pg.evaluate("closeDrawer()"); await pg.wait_for_timeout(300)
        # search keeps focus
        await pg.click("#postQ"); await pg.keyboard.type("zzz"); await pg.wait_for_timeout(150)
        check("search filters and keeps focus", await pg.evaluate("document.activeElement.id") == "postQ" and "No posts match" in await pg.locator("#page .post-table").inner_text())
        await pg.fill("#postQ", ""); await pg.locator("#postQ").dispatch_event("input"); await pg.wait_for_timeout(100)
        await pg.select_option("#postCamp", "cpm1"); await pg.wait_for_timeout(100)
        check("campaign filter", await pg.locator("#page .prow[data-post]").count() == 1)
        await pg.select_option("#postCamp", "all")
        # link targets
        href = await pg.locator("#page .prow[data-post] a").first.get_attribute("href")
        check("post link rendered", href == "https://tiktok.com/@x/1")
        # edit post via modal keeps history when views unchanged
        await pg.click("#page [data-edit-post]"); await pg.wait_for_timeout(250)
        check("edit post modal prefilled", await pg.locator("#mForm [name=title]").input_value() == "Clip one")
        await pg.fill("#mForm [name=title]", "Clip one edited"); await pg.click("#mOk"); await pg.wait_for_timeout(200)
        st = await S(pg)
        check("edit post saves title, history untouched", st["posts"][0]["title"] == "Clip one edited" and len(st["posts"][0]["history"]) == 2 and st["posts"][0]["views"] == 200000)
        # delete post: armed double click + undo
        await pg.hover("#page .prow[data-post]")
        await pg.click("#page [data-del-post]"); await pg.wait_for_timeout(100)
        check("delete post needs 2nd click", len((await S(pg))["posts"]) == 1 and await pg.locator(".x.armed").count() == 1)
        await pg.click("#page [data-del-post]"); await pg.wait_for_timeout(200)
        check("post deleted", len((await S(pg))["posts"]) == 0)
        await pg.click("#toastUndo"); await pg.wait_for_timeout(200)
        check("undo restores post", len((await S(pg))["posts"]) == 1)

        # ---------- 4. other earnings (commissions, referrals) ----------
        await pg.evaluate("S.campaigns.push(normalize({ campaigns: [{ id: 'com1', name: 'Acme', status: 'active', createdAt: today() }] }).campaigns[0]); commit()")
        await pg.evaluate("openDrawer('com1')"); await pg.wait_for_timeout(300)
        await pg.click("#drawerInner button[data-act=newEarning]"); await pg.wait_for_timeout(250)
        check("add earnings from a campaign picks that campaign", await pg.locator("#mForm [name=campaignId]").input_value() == "com1")
        await modal_fill(pg, {"amount": "42.5", "note": "14 referrals"}); await pg.click("#mOk"); await pg.wait_for_timeout(200)
        check("other earnings counted", await pg.evaluate("campaignTotals(camp('com1')).earned") == 42.5)
        await pg.evaluate("closeDrawer()"); await pg.wait_for_timeout(300)
        await pg.click(".tab[data-view=earnings]"); await pg.wait_for_timeout(150)
        check("earnings list shows entry", "14 referrals" in await pg.locator("#page").inner_text())
        await pg.click("button[data-act=newPayment]"); await pg.wait_for_timeout(250)
        await pg.select_option("#mForm [name=campaignId]", "com1"); await pg.wait_for_timeout(100)
        check("switching campaign in payment modal updates owed amount", await pg.locator("#mForm [name=amount]").input_value() == "42.5")
        await pg.click("#mCancel"); await pg.wait_for_timeout(200)
        check("cancel closes modal", await pg.locator("#modalWrap.open").count() == 0)
        await pg.click("button[data-act=newPayment]"); await pg.wait_for_timeout(250)
        await pg.mouse.click(15, 430); await pg.wait_for_timeout(250)
        check("clicking backdrop closes modal", await pg.locator("#modalWrap.open").count() == 0)

        # ---------- 5. campaigns page: wide cards, status filter, drawer, delete ----------
        await pg.click(".tab[data-view=campaigns]"); await pg.wait_for_timeout(150)
        check("one wide card per active campaign", await pg.locator(".crow").count() == 3 and await pg.locator(".board, .col").count() == 0)
        check("card shows the deal", "a video at 1K+ views" in await pg.locator(".crow").first.inner_text() or "a video at 1K+ views" in await pg.locator(".camp-cards").first.inner_text())
        await pg.click(".crow[data-id=com1]"); await pg.wait_for_timeout(400)
        await pg.select_option("#dForm [data-k=status]", "ended"); await pg.wait_for_timeout(200)
        check("status change saves", await pg.evaluate("camp('com1').status") == "ended")
        await pg.keyboard.press("Escape"); await pg.wait_for_timeout(300)
        groups = await pg.evaluate("[...document.querySelectorAll('.camp-group')].map(g => [g.querySelector('.sec-label').textContent, [...g.querySelectorAll('.crow')].map(c => c.dataset.id)])")
        check("campaigns grouped by status with counts; ended one moves to Ended", any(l.startswith("Ended · 1") and ids == ["com1"] for l, ids in groups) and not any(l.startswith("Active") and "com1" in ids for l, ids in groups), groups)
        await pg.click("#campSeg button[data-f=active]"); await pg.wait_for_timeout(150)
        check("Active chip shows only active ones", await pg.locator(".crow[data-id=com1]").count() == 0 and await pg.locator(".camp-group").count() == 1)
        await pg.click("#campSeg button[data-f=ended]"); await pg.wait_for_timeout(150)
        check("Ended filter shows it", await pg.locator(".crow[data-id=com1]").count() == 1)
        check("ended campaign still counts in earnings", await pg.evaluate("totals().earned") >= 42.5)
        await pg.click("#campSeg button[data-f=all]"); await pg.wait_for_timeout(150)
        await pg.click(".crow[data-id=cpm1]"); await pg.wait_for_timeout(400)
        check("drawer shows views as text, no input", await pg.locator("#drawerInner tr[data-post] input").count() == 0 and await pg.locator("#drawerInner tr[data-post]").count() >= 1)
        await pg.click("#delCamp"); await pg.wait_for_timeout(100)
        check("delete campaign needs confirm click", await pg.evaluate("!!camp('cpm1')"))
        await pg.click("#delCamp"); await pg.wait_for_timeout(300)
        check("campaign + its posts deleted", await pg.evaluate("!camp('cpm1') && S.posts.length === 0"))
        await pg.click("#toastUndo"); await pg.wait_for_timeout(200)
        check("undo restores campaign and posts", await pg.evaluate("!!camp('cpm1') && S.posts.length === 1"))
        await pg.click(".crow[data-id=cpm1]"); await pg.wait_for_timeout(400)
        box = await pg.locator("#drawerClose").bounding_box()
        check("drawer Close button below the 40px drag strip", box["y"] >= 40, box)
        await pg.click("#drawerClose"); await pg.wait_for_timeout(300)
        check("Close button closes drawer", await pg.locator("#drawer.open").count() == 0)

        # ---------- 6. export / import via native bridge ----------
        await pg.evaluate("window.__MSGS__ = []")
        await pg.evaluate("ledgerCommand('exportCSV')"); await pg.evaluate("ledgerCommand('exportJSON')"); await pg.evaluate("ledgerCommand('importJSON')")
        msgs = await pg.evaluate("window.__MSGS__")
        csv = next((m["exportFile"] for m in msgs if "exportFile" in m and m["exportFile"]["name"].endswith(".csv")), None)
        js = next((m["exportFile"] for m in msgs if "exportFile" in m and m["exportFile"]["name"].endswith(".json")), None)
        check("CSV export goes to native save panel", csv is not None)
        check("CSV has campaign rows + escaped commas/quotes", csv and "Campaign,Brand" in csv["text"] and '"Brand & Co"' not in csv["text"] and "Brand & Co" in csv["text"])
        check("JSON backup export valid", js and len(json.loads(js["text"])["campaigns"]) == 3)
        check("import asks native for file", any(m.get("importFile") for m in msgs))
        backup = js["text"]
        await pg.evaluate("ledgerImport('not json')"); await pg.wait_for_timeout(100)
        check("bad import rejected with message", "isn't a UGC Ledger backup" in await pg.locator("#toastMsg").inner_text() and await pg.evaluate("S.campaigns.length") == 3)
        await pg.evaluate("ledgerImport(JSON.stringify({foo: 1}))"); await pg.wait_for_timeout(100)
        check("wrong-shape import rejected", await pg.evaluate("S.campaigns.length") == 3)
        await pg.evaluate("ledgerImport(JSON.stringify({campaigns: [], posts: []}))"); await pg.wait_for_timeout(100)
        check("valid import replaces data", await pg.evaluate("S.campaigns.length") == 0)
        await pg.click("#toastUndo"); await pg.wait_for_timeout(150)
        check("undo import", await pg.evaluate("S.campaigns.length") == 3)
        # CSV with commas
        await pg.evaluate("S.campaigns[0].notes='x'; S.campaigns[0].brand='A, \"B\"'; commit(); window.__MSGS__=[]; ledgerCommand('exportCSV')")
        csv2 = (await pg.evaluate("window.__MSGS__"))[-1]["exportFile"]["text"]
        check("CSV escapes comma + quotes", '"A, ""B"""' in csv2)

        # ---------- 7. settings ----------
        await pg.click(".tab[data-view=settings]"); await pg.wait_for_timeout(150)
        check("settings shows native data path", "Application Support/UGC Ledger" in await pg.locator("#page").inner_text())
        await pg.fill("[data-set=currency]", "€"); await pg.locator("[data-set=currency]").dispatch_event("change"); await pg.wait_for_timeout(150)
        await pg.click(".tab[data-view=overview]"); await pg.wait_for_timeout(150)
        check("currency symbol applied", "€" in await pg.locator(".hm").inner_text())
        await pg.click(".tab[data-view=settings]"); await pg.wait_for_timeout(150)
        await pg.click("#themeSeg button[data-t=dark]"); await pg.wait_for_timeout(200)
        check("dark theme applied + saved + sent to native", await pg.evaluate("document.documentElement.dataset.theme") == "dark" and (await saved(pg))["settings"]["theme"] == "dark" and any(m.get("theme") == "dark" for m in await pg.evaluate("window.__MSGS__")))
        await pg.click("#wipeBtn"); await pg.click("#wipeBtn"); await pg.wait_for_timeout(200)
        check("delete everything wipes data, keeps currency", await pg.evaluate("S.campaigns.length === 0 && S.settings.currency === '€'"))
        await pg.click("#toastUndo"); await pg.wait_for_timeout(150)
        check("undo wipe", await pg.evaluate("S.campaigns.length") == 3)
        check("no JS errors in full flow", not errs, errs)
        final = await saved(pg)
        await ctx.close()

        # ---------- 8. reload with saved data (simulates relaunch) ----------
        ctx, pg, errs = await new_page(b, final)
        check("relaunch: data restored", await pg.evaluate("S.campaigns.length") == 3)
        check("relaunch: theme restored from data", await pg.evaluate("document.documentElement.dataset.theme") == "dark")
        check("relaunch: no save at boot", not any("save" in m for m in await pg.evaluate("window.__MSGS__")))
        await ctx.close()

        # ---------- 9. malformed data shapes don't crash ----------
        for bad in [{"campaigns": "nope"}, {"campaigns": [{"id": "a", "name": "x", "status": "weird", "type": "flat"}], "posts": [{"id": "p", "campaignId": "missing", "views": "abc"}]}, [], 5]:
            ctx, pg, errs = await new_page(b, bad)
            for v in ["overview", "analytics", "campaigns", "posts", "earnings", "editing", "dms", "settings"]:
                await go(pg, v); await pg.wait_for_timeout(80)
            check(f"malformed data {str(bad)[:40]} renders without errors", not errs, errs)
            await ctx.close()

        # ---------- 10. browser (non-native) mode persists in localStorage ----------
        ctx = await b.new_context(reduced_motion="reduce", viewport={"width": 1320, "height": 860}); pg = await ctx.new_page()
        await pg.goto(URL); await pg.click("text=Try it with sample data"); await pg.wait_for_timeout(400)
        await pg.reload(); await pg.wait_for_timeout(300)
        check("browser mode: sample data persisted across reload", await pg.evaluate("S.campaigns.length") == 3)
        await ctx.close()

        # ---------- 11. ended-only edge cases + responsive (a v1 archived campaign ends) ----------
        ctx, pg, errs = await new_page(b, {"campaigns":[{"id":"a1","name":"Old","type":"cpm","cpm":1,"status":"live","archived":True,"createdAt":"2026-10-01"}],"posts":[{"id":"p1","campaignId":"a1","title":"t","platform":"TikTok","views":1000,"history":[{"d":"2026-10-05","v":1000}]}],"payments":[],"earnings":[]})
        await go(pg, "posts"); await pg.wait_for_timeout(150)
        await pg.click("#page [data-edit-post]"); await pg.wait_for_timeout(250)
        check("v1 archived campaign becomes ended", await pg.evaluate("camp('a1').status") == "ended" and await pg.evaluate("'archived' in camp('a1')") is False)
        check("editing post of ended campaign keeps its campaign", await pg.locator("#mForm [name=campaignId]").input_value() == "a1")
        await pg.click("#mOk"); await pg.wait_for_timeout(150)
        check("post still on ended campaign after save", await pg.evaluate("S.posts[0].campaignId") == "a1")
        await pg.evaluate("postForm()"); await pg.wait_for_timeout(250)
        check("all ended: new post still has a campaign to pick", await pg.locator("#mForm [name=campaignId] option").count() == 1)
        await pg.keyboard.press("Escape")
        await pg.evaluate("logPayment()"); await pg.wait_for_timeout(250)
        check("payment default works with an ended campaign that owes", await pg.locator("#mForm [name=campaignId]").input_value() == "a1" and await pg.locator("#mForm [name=amount]").input_value() == "1")
        await pg.keyboard.press("Escape")
        for w in (980, 1320, 1700):
            await pg.set_viewport_size({"width": w, "height": 800}); await pg.wait_for_timeout(300)
            await pg.click(".tab[data-view=earnings]"); await pg.wait_for_timeout(200)
            sw = await pg.evaluate("document.querySelector('#chart svg').getAttribute('width')|0")
            cw = await pg.evaluate("document.getElementById('chart').clientWidth")
            check(f"chart fits width at {w}px", 0 < sw <= cw, (sw, cw))
            over = await pg.evaluate("document.getElementById('main').scrollWidth - document.getElementById('main').clientWidth")
            check(f"earnings no horizontal overflow at {w}px", over <= 1, over)
            for v in ["overview", "campaigns", "posts", "editing", "settings"]:
                await go(pg, v); await pg.wait_for_timeout(150)
                over = await pg.evaluate("document.getElementById('main').scrollWidth - document.getElementById('main').clientWidth")
                check(f"{v} no page overflow at {w}px", over <= 1, over)
        check("no errors in edge tests", not errs, errs)
        await ctx.close()

        # ---------- 12. damaged / hostile data is repaired, not trusted ----------
        today = datetime.date.today().isoformat()
        evil_id = 'x" onmouseover="alert(1)'
        ctx, pg, errs = await new_page(b, {
            "campaigns": [
                {"id": evil_id, "name": "Evil", "type": "nope", "status": "weird", "flat": '1" onfocus="alert(2)', "due": 5, "brief": "javascript:alert(3)"},
                {"id": "ok1", "name": "Legacy", "type": "cpm", "cpm": 2, "status": "live", "createdAt": "2026-01-01"}],
            "posts": [
                {"id": "p1", "campaignId": evil_id, "title": "evil post", "platform": "TikTok", "url": "javascript:alert(4)", "views": 10, "postedOn": today},
                {"id": "p2", "campaignId": "ok1", "title": "legacy", "platform": "TikTok", "postedOn": today, "views": 5000}],
            "payments": [{"campaignId": "ok1", "amount": 1, "date": 7}], "earnings": []})
        st = await S(pg)
        ev = st["campaigns"][0]
        check("repair: unknown status fixed, v1 pay type dropped", ev["status"] == "active" and "type" not in ev and ev["tiers"] == [] and ev["accounts"] == [], ev)
        check("repair: unsafe id replaced, its post still linked", re.fullmatch(r"[A-Za-z0-9_-]+", ev["id"]) and st["posts"][0]["campaignId"] == ev["id"], ev["id"])
        check("repair: bad dates and numbers cleaned", ev["due"] == "" and ev["flat"] == 1 and st["payments"][0]["date"] == "" and st["payments"][0]["id"])
        check("repair: post without history gets one, so its views count this month", await pg.evaluate("monthStats(curMonth()).views") == 5010)
        check("repair: nothing saved at boot", not any("save" in m for m in await pg.evaluate("window.__MSGS__")))
        await pg.click(".tab[data-view=campaigns]"); await pg.wait_for_timeout(150)
        check("repaired campaigns show as cards", await pg.locator(".crow").count() == 2)
        await go(pg, "posts"); await pg.wait_for_timeout(150)
        await pg.evaluate("openDrawer(S.campaigns[0].id)"); await pg.wait_for_timeout(300)
        check("no injected event handlers anywhere", await pg.evaluate("document.querySelectorAll('[onmouseover],[onfocus]').length") == 0)
        check("javascript: links are never rendered", await pg.evaluate("document.querySelectorAll('a[href^=\"javascript\"]').length") == 0)
        await pg.evaluate("closeDrawer()"); await pg.wait_for_timeout(300)

        # ---------- 13. saving: confirmation, flush before quit ----------
        check("flush returns nothing when all is saved", await pg.evaluate("ledgerFlush()") is None)
        await pg.evaluate("S.settings.currency = '$'; commit()"); await pg.wait_for_timeout(400)
        check("'All changes saved' only after Swift confirms", await pg.locator("#saveState").inner_text() == "All changes saved")
        await pg.evaluate("window.__SAVE_OK__ = false; commit()"); await pg.wait_for_timeout(400)
        check("a failed write is shown, not hidden", "Couldn't save" in await pg.locator("#saveState").inner_text() and await pg.locator("#saveState.bad").count() == 1)
        await pg.evaluate("window.__SAVE_OK__ = true")
        await pg.evaluate("window.__MSGS__ = []; ledgerImport(JSON.stringify({campaigns: [], posts: []}))"); await pg.wait_for_timeout(100)
        check("a snapshot is taken before an import", any(m.get("snapshot") == "import" for m in await pg.evaluate("window.__MSGS__")))
        await pg.click("#toastUndo"); await pg.wait_for_timeout(150)
        await pg.click(".tab[data-view=settings]"); await pg.wait_for_timeout(150)
        await pg.evaluate("window.__MSGS__ = []")
        await pg.click("#wipeBtn"); await pg.click("#wipeBtn"); await pg.wait_for_timeout(150)
        check("a snapshot is taken before Delete everything", any(m.get("snapshot") == "wipe" for m in await pg.evaluate("window.__MSGS__")))
        check("no errors in repair and save tests", not errs, errs)
        await ctx.close()

        # ---------- 14. keyboard, Settings command, sample data ----------
        ctx, pg, errs = await new_page(b, {"campaigns": [{"id": "mine", "name": "My real deal", "type": "flat", "flat": 500, "status": "active"}]})
        await pg.click(".tab[data-view=campaigns]"); await pg.wait_for_timeout(150)
        await pg.focus(".crow[data-id=mine]"); await pg.keyboard.press("Enter"); await pg.wait_for_timeout(300)
        check("keyboard: Enter on a card opens it", await pg.locator("#drawer.open").count() == 1 and await pg.evaluate("document.activeElement.id") == "drawerClose")
        await pg.keyboard.press("Escape"); await pg.wait_for_timeout(300)
        check("keyboard: Escape returns focus to the card", await pg.evaluate("document.activeElement.dataset.id") == "mine")
        await pg.evaluate("ledgerCommand('settings')"); await pg.wait_for_timeout(150)
        check("Settings menu command opens Settings", await pg.locator(".tab.active").get_attribute("data-view") == "settings")
        await pg.click("button[data-act=sample]"); await pg.wait_for_timeout(200)
        check("sample data loads beside real data", await pg.evaluate("S.campaigns.length") == 4)
        check("Load sample data hidden once loaded (no duplicates)", await pg.locator("button[data-act=sample]").count() == 0)
        await pg.click("button[data-act=removeSample]"); await pg.wait_for_timeout(200)
        check("Remove sample data keeps your own campaigns", await pg.evaluate("S.campaigns.map(c => c.id).join()") == "mine" and await pg.evaluate("S.posts.length + S.payments.length + S.earnings.length") == 0)
        await pg.click("#toastUndo"); await pg.wait_for_timeout(150)
        check("undo brings the sample data back", await pg.evaluate("S.campaigns.length") == 4)
        check("no errors in keyboard and sample tests", not errs, errs)
        await ctx.close()

        # ---------- 15. linked accounts (Swift's answers are simulated) ----------
        old = (datetime.date.today() - datetime.timedelta(days=200)).isoformat()
        recent = (datetime.date.today() - datetime.timedelta(days=5)).isoformat()
        ctx, pg, errs = await new_page(b, {
            "campaigns": [{"id": "cl", "name": "Clipping deal", "type": "cpm", "cpm": 2, "status": "active"},
                          {"id": "fl", "name": "Flat deal", "type": "flat", "flat": 300, "status": "active"}],
            "posts": [
                {"id": "t1", "campaignId": "cl", "title": "tt by link", "platform": "TikTok", "url": "https://www.tiktok.com/@me/video/7300000000000000001?is_from_webapp=1", "views": 1000, "history": [{"d": old, "v": 1000}]},
                {"id": "y1", "campaignId": "cl", "title": "yt short", "platform": "YouTube", "url": "https://youtube.com/shorts/dQw4w9WgXcQ", "views": 0},
                {"id": "i1", "campaignId": "fl", "title": "ig reel", "platform": "Instagram", "url": "https://www.instagram.com/reel/DAbc123xyz/?igsh=abc", "views": 0},
                {"id": "n1", "campaignId": "fl", "title": "no link post", "platform": "TikTok", "views": 50}]})
        msgs = await pg.evaluate("window.__MSGS__")
        check("accounts: asks Swift for account status at launch", any(m.get("social", {}).get("op") == "status" for m in msgs))
        check("accounts: no save at launch", not any("save" in m for m in msgs))
        keys = await pg.evaluate("[keyFromUrl('https://vm.tiktok.com/ZMabc/'), keyFromUrl('https://youtu.be/dQw4w9WgXcQ?t=3'), keyFromUrl('https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=x'), keyFromUrl('https://www.instagram.com/p/DAbc123xyz/'), keyFromUrl('javascript:alert(1)//tiktok.com/video/12345678')]")
        check("link matching: short links don't match, YouTube and Instagram forms do", keys[0] == "" and keys[1] == keys[2] == "youtube:dQw4w9WgXcQ" and keys[3] == "instagram:DAbc123xyz", keys)
        status = {"type": "status", "syncing": False, "accounts": {
            "tiktok": {"configured": True, "linked": True, "name": "me", "list": [{"id": "me1", "name": "me"}]}, "instagram": {"configured": True, "linked": False, "redirect": "https://localhost/ugcledger/instagram/"},
            "youtube": {"configured": False, "linked": False}}}
        await pg.evaluate(f"window.__MSGS__ = []; ledgerSocial({json.dumps(status)})"); await pg.wait_for_timeout(100)
        check("a sync starts at launch when one is due", any(m.get("social", {}).get("op") == "sync" for m in await pg.evaluate("window.__MSGS__")))
        await pg.click(".tab[data-view=settings]"); await pg.wait_for_timeout(150)
        txt = await pg.locator("#acctBox").inner_text()
        check("there's no Accounts tab any more", await pg.locator(".tab[data-view='accounts']").count() == 0)
        check("Settings → Linked accounts shows each platform's state", "Ready · 1 account connected" in txt and "Ready" in txt and "Not set up" in txt and "lumo" not in txt.lower(), txt[:300])
        tiktok = {"type": "videos", "platform": "tiktok", "videos": [
            {"id": "7300000000000000001", "url": "https://www.tiktok.com/@me/video/7300000000000000001", "title": "tt", "postedOn": recent, "views": 250000, "likes": 9000, "comments": 300, "shares": 120},
            {"id": "7300000000000000002", "url": "https://www.tiktok.com/@me/video/7300000000000000002", "title": "<img src=x onerror=alert(5)> new one", "postedOn": recent, "views": 4000},
            {"id": "7300000000000000003", "url": "https://www.tiktok.com/@me/video/7300000000000000003", "title": "too old", "postedOn": old, "views": 9},
            {"id": "bad id!", "title": "junk"}, "not an object"]}
        await pg.evaluate(f"ledgerSocial({json.dumps(tiktok)})"); await pg.wait_for_timeout(100)
        st = await S(pg)
        t1 = next(p for p in st["posts"] if p["id"] == "t1")
        check("synced video updates its post's views, likes, comments, shares", t1["views"] == 250000 and t1["likes"] == 9000 and t1["comments"] == 300 and t1["shares"] == 120 and t1["linked"] == "tiktok:7300000000000000001", t1)
        check("synced views go into history (old point kept)", len(t1["history"]) == 2 and t1["history"][-1]["v"] == 250000)
        check("per-view pay follows synced views", abs(await pg.evaluate("postEarned(S.posts[0])") - 500) < 1e-9)
        check("new recent video listed; old and junk ones skipped", [f["key"] for f in st["social"]["found"]] == ["tiktok:7300000000000000002"], st["social"]["found"])
        await pg.evaluate("ledgerSocial({type: 'syncDone'})"); await pg.wait_for_timeout(400)
        sv = await saved(pg)
        check("sync results are saved", sv and sv["social"]["lastSync"] and any(p.get("linked") for p in sv["posts"]))
        check("Posts badge counts new videos to sort", await pg.locator("#bPosts").inner_text() == "1")
        await go(pg, "posts"); await pg.wait_for_timeout(150)
        check("new videos are listed on the Posts page", await pg.locator("#foundBox tr[data-found]").count() == 1)
        check("found video title rendered as text", await pg.locator("#foundBox img").count() == 0 and "<img" in await pg.locator("#foundBox").inner_text())
        # same sync again: nothing changes, no duplicate
        await pg.evaluate(f"ledgerSocial({json.dumps(tiktok)})"); await pg.wait_for_timeout(100)
        st2 = await S(pg)
        check("syncing twice adds no duplicates or extra history", len(st2["social"]["found"]) == 1 and len(next(p for p in st2["posts"] if p["id"] == "t1")["history"]) == 2)
        # place the found video as a new post on the CPM campaign
        row = pg.locator("#foundBox tr[data-found]")
        await row.locator("button[data-found-add]").click(); await pg.wait_for_timeout(150)
        check("Add without a campaign asks for one", await pg.evaluate("S.social.found.length") == 1 and "Choose a campaign" in await pg.locator("#toastMsg").inner_text())
        await row.locator("select").select_option("c:cl")
        await row.locator("button[data-found-add]").click(); await pg.wait_for_timeout(200)
        st = await S(pg)
        np = next((p for p in st["posts"] if p.get("linked") == "tiktok:7300000000000000002"), None)
        check("found video becomes a post on the chosen campaign", np and np["campaignId"] == "cl" and np["views"] == 4000 and np["platform"] == "TikTok" and not st["social"]["found"], np)
        # instagram: one matched by link, one tied to a post logged without a link, one dismissed
        ig = {"type": "videos", "platform": "instagram", "videos": [
            {"id": "1790001", "url": "https://www.instagram.com/reel/DAbc123xyz/", "title": "ig", "postedOn": recent, "views": 64000, "likes": 4100},
            {"id": "1790002", "url": "https://www.instagram.com/reel/DXyz987abc/", "title": "ig two", "postedOn": recent, "views": 800},
            {"id": "1790003", "url": "https://www.instagram.com/p/DQqq111aaa/", "title": "a photo", "postedOn": recent, "likes": 5}]}
        await pg.evaluate(f"ledgerSocial({json.dumps(ig)})"); await pg.wait_for_timeout(150)
        st = await S(pg)
        check("Instagram post matched by its reel link", next(p for p in st["posts"] if p["id"] == "i1")["views"] == 64000)
        await pg.evaluate("applyVideos('instagram', [{id: '1790001', url: 'https://www.instagram.com/reel/DAbc123xyz/', likes: 4200}])")
        i1 = await pg.evaluate("S.posts.find(p => p.id === 'i1')")
        check("views missing from the API leave the old number alone", i1["views"] == 64000 and i1["likes"] == 4200, i1)
        await pg.evaluate(f"ledgerSocial({json.dumps(ig)})"); await pg.wait_for_timeout(150)
        rows = pg.locator("#foundBox tr[data-found]")
        check("two new Instagram videos listed", await rows.count() == 2)
        await rows.nth(1).locator("button[data-found-ignore]").click(); await pg.wait_for_timeout(150)
        check("dismiss removes it and remembers it", await pg.evaluate("S.social.found.length") == 1 and "instagram:DQqq111aaa" in await pg.evaluate("S.social.ignored"))
        await pg.evaluate(f"ledgerSocial({json.dumps(ig)})"); await pg.wait_for_timeout(150)
        check("dismissed video isn't suggested again", await pg.evaluate("S.social.found.map(f => f.key).join()") == "instagram:DXyz987abc")
        await pg.evaluate("S.posts.find(p => p.id === 'n1').platform = 'Instagram'; render()"); await pg.wait_for_timeout(100)
        opt = await pg.locator("#foundBox tr[data-found] select option[value='p:n1']").count()
        check("a post logged without a link can be picked as the same video", opt == 1)
        await pg.locator("#foundBox tr[data-found] select").select_option("p:n1")
        await pg.locator("#foundBox tr[data-found] button[data-found-add]").click(); await pg.wait_for_timeout(150)
        n1 = await pg.evaluate("S.posts.find(p => p.id === 'n1')")
        check("tying it to that post links it and fills in its link and views", n1["linked"] == "instagram:DXyz987abc" and n1["views"] == 800 and n1["url"].endswith("/DXyz987abc/"), n1)
        # errors, set-up form, disconnect
        await pg.click(".tab[data-view=settings]"); await pg.wait_for_timeout(150)
        await pg.evaluate("ledgerSocial({type: 'error', platform: 'tiktok', message: 'Sign-in expired. Connect again.', relink: true})"); await pg.wait_for_timeout(100)
        check("an expired sign-in shows on the account with Connect again", "Sign-in expired" in await pg.locator("#acctBox").inner_text() and await pg.locator("#acctBox .acct-err button[data-link=tiktok]").count() == 1)
        await pg.evaluate("window.__MSGS__ = []")
        await pg.click("#acctBox button[data-setup=youtube]"); await pg.wait_for_timeout(250)
        check("set-up form explains the steps", "Desktop app" in await pg.locator("#modal").inner_text() and await pg.locator("#mForm [name=clientSecret][type=password]").count() == 1)
        await pg.fill("#mForm [name=clientId]", "abc.apps.googleusercontent.com"); await pg.fill("#mForm [name=clientSecret]", "s3cret+/=")
        await pg.click("#mOk"); await pg.wait_for_timeout(150)
        sm = [m["social"] for m in await pg.evaluate("window.__MSGS__") if "social" in m]
        check("set-up sends the keys to Swift, then connects", [m["op"] for m in sm] == ["configure", "link"] and sm[0]["clientSecret"] == "s3cret+/=" and sm[0]["platform"] == "youtube", sm)
        sv = await saved(pg)
        check("app secrets never end up in the data file", "s3cret" not in json.dumps(sv) and "s3cret" not in await pg.evaluate("JSON.stringify(S)"))
        check("Settings has no account list or Connect buttons", await pg.locator("#acctBox [data-assign], #acctBox [data-link]:not(.acct-err [data-link])").count() == 0)
        cid = await pg.evaluate("S.campaigns[0].id")
        await pg.evaluate(f"assignAccount('tiktok:me1', '{cid}'); S.campaigns[0].platforms = ['TikTok']; openDrawer('{cid}')"); await pg.wait_for_timeout(350)
        check("the campaign shows its connected account", "Connected" in await pg.locator("#dForm .plat-rows").inner_text() and await pg.locator("#dForm [data-acc-off='tiktok:me1']").count() == 1)
        await pg.evaluate("window.__MSGS__ = []")
        await pg.click("#dForm [data-acc-off='tiktok:me1']"); await pg.wait_for_timeout(100)
        check("disconnect needs a second click", not any("social" in m for m in await pg.evaluate("window.__MSGS__")))
        await pg.click("#dForm [data-acc-off='tiktok:me1']"); await pg.wait_for_timeout(150)
        check("second click disconnects that one account", any(m.get("social", {}).get("op") == "unlink" and m["social"].get("account") == "me1" for m in await pg.evaluate("window.__MSGS__")) and await pg.evaluate(f"camp('{cid}').accounts") == [])
        await pg.keyboard.press("Escape"); await pg.wait_for_timeout(300)
        check("no errors in account tests", not errs, errs)
        await ctx.close()

        # ---------- 16. auto-sync guard: an empty ledger never syncs on its own ----------
        ctx, pg, errs = await new_page(b, None)
        await pg.evaluate(f"window.__MSGS__ = []; ledgerSocial({json.dumps(status)})"); await pg.wait_for_timeout(100)
        check("empty ledger: no automatic sync (can't save over data that failed to load)", not any(m.get("social", {}).get("op") == "sync" for m in await pg.evaluate("window.__MSGS__")))
        await pg.click(".tab[data-view=settings]"); await pg.wait_for_timeout(150)
        await pg.click(".tab[data-view=analytics]"); await pg.wait_for_timeout(150)
        check("settings and analytics render on an empty ledger", not errs, errs)
        await ctx.close()

        # ---------- 17. hostile social data in the file ----------
        ctx, pg, errs = await new_page(b, {"campaigns": [], "posts": [{"id": "p", "linked": "javascript:alert(1)", "synced": 9}],
            "social": {"lastSync": "nope", "ignored": ["x\" onmouseover=\"alert(1)", "tiktok:123456789"], "found": [{"platform": "tiktok", "key": "tiktok:1\"><img src=x>", "id": "123456789", "url": "javascript:alert(2)", "title": "<b>t</b>"}, {"platform": "myspace", "id": "1"}]}})
        st = await S(pg)
        check("bad linked/synced fields dropped from posts", "linked" not in st["posts"][0] and "synced" not in st["posts"][0])
        check("bad social data cleaned", st["social"]["lastSync"] == "" and st["social"]["ignored"] == ["tiktok:123456789"] and [f["key"] for f in st["social"]["found"]] == ["tiktok:123456789"] and st["social"]["found"][0]["url"] == "")
        await go(pg, "posts"); await pg.wait_for_timeout(150)
        check("no injected markup in the new videos list", await pg.locator("#foundBox").count() == 1 and await pg.evaluate("document.querySelectorAll('#foundBox img, #foundBox b, [onmouseover], a[href^=javascript]').length") == 0)
        check("no errors with hostile social data", not errs, errs)
        await ctx.close()
        ctx, pg, errs = await new_page(b, {"campaigns": [], "posts": [], "social": {"found": [
            {"platform": "tiktok", "id": "7300000000000000002", "title": "a"}, {"platform": "instagram", "url": "https://www.instagram.com/reel/DXyz987abc/", "title": "b"},
            {"platform": "youtube", "id": "dQw4w9WgXcQ", "title": "c"}]}})
        check("every saved new video survives a relaunch", await pg.evaluate("S.social.found.map(f => f.key).join()") == "tiktok:7300000000000000002,instagram:DXyz987abc,youtube:dQw4w9WgXcQ")
        await ctx.close()

        # ---------- 18. pay rules: base + minimum views, bonuses, per-1K, cap, paid videos a month ----------
        td = datetime.date.today()
        def ago(n): return (td - datetime.timedelta(days=n)).isoformat()
        ctx, pg, errs = await new_page(b, {"campaigns": [{"id": "r", "name": "Rules", "status": "active", "base": 10, "minViews": 1000,
            "tiers": [{"v": 100000, "b": 100}, {"v": 10000, "b": 20}, {"v": 0, "b": 50}, {"v": "x", "b": 5}]}], "posts": []})
        check("bonus tiers cleaned and sorted on load", await pg.evaluate("S.campaigns[0].tiers") == [{"v": 10000, "b": 20}, {"v": 100000, "b": 100}])
        pay = await pg.evaluate("[500, 1000, 50000, 150000].map(v => rawPay(camp('r'), v))")
        check("base needs the minimum views; highest bonus reached counts", pay == [0, 10, 30, 110], pay)
        await pg.evaluate("camp('r').tierMode = 'stack'")
        check("stacked bonuses add up", await pg.evaluate("rawPay(camp('r'), 150000)") == 130)
        await pg.evaluate("camp('r').cpm = 1; camp('r').cap = 100")
        check("per-1K pay adds on, cap limits the total", await pg.evaluate("rawPay(camp('r'), 150000)") == 280 and await pg.evaluate("capped(camp('r'), rawPay(camp('r'), 150000))") == 100)
        await pg.evaluate("Object.assign(camp('r'), { cpm: '', cap: '', tierMode: 'top' }); camp('r').tiers.push({ v: 0, b: 999 })")
        check("a half-filled bonus row pays nothing", await pg.evaluate("rawPay(camp('r'), 500)") == 0)
        await pg.evaluate("camp('r').tiers = camp('r').tiers.filter(t => t.v > 0); camp('r').maxVideos = 2")
        m = td.strftime("%Y-%m")
        await pg.evaluate(f"""[1,2,3].forEach(i => {{ const p = {{ id: 'p' + i, campaignId: 'r', title: 'v' + i, platform: 'TikTok', postedOn: '{m}-0' + i, history: [] }}; setViews(p, 2000, '{m}-0' + i); S.posts.push(p); }}); commit()""")
        earned = await pg.evaluate("S.posts.map(postEarned)")
        check("only the first N videos of a month are paid", earned == [10, 10, 0], earned)
        check("the unpaid one says why", "Over the 2 paid videos" in " ".join(await pg.evaluate("payParts(S.posts[2])")))
        await pg.evaluate("camp('r').maxVideos = ''; S.posts = []; commit()")
        # pay lands in the month it was reached: 5K views at the end of last month (base), 20K now (bonus)
        lm_end = await pg.evaluate("monthEnd(addMonths(curMonth(), -1))")
        lm_start = await pg.evaluate("addMonths(curMonth(), -1) + '-01'")
        await pg.evaluate(f"""S.posts.push({{ id: 'h', campaignId: 'r', title: 'h', platform: 'TikTok', postedOn: '{lm_start}', views: 20000, history: [{{ d: '{lm_end}', v: 5000 }}, {{ d: today(), v: 20000 }}] }}); commit()""")
        check("base lands last month, bonus this month", await pg.evaluate("monthStats(addMonths(curMonth(), -1)).earned") == 10 and await pg.evaluate("monthStats(curMonth()).earned") == 20)
        check("months add up to the post's total", await pg.evaluate("monthStats(addMonths(curMonth(), -1)).earned + monthStats(curMonth()).earned") == await pg.evaluate("postEarned(S.posts[0])"))
        parts = " ".join(await pg.evaluate("payParts(S.posts[0])"))
        check("pay breakdown names the next bonus", "80K views to the 100K bonus" in parts, parts)
        # bonus sheets
        sheets = await pg.evaluate(r"""[
          parseTiers("Views\tBonus\n10,000\t$20\n50K\t$60\n1M\t$500"),
          parseTiers('views,bonus\n"100,000",25\n1000000,"$1,000"'),
          parseTiers("$25, 100000 views"),
          parseTiers("Views,Bonus\nnothing,here"),
          parseTiers("10k;15\n10k;20")]""")
        check("sheet from Google Sheets (tabs, K/M, $)", sheets[0] == [{"v": 10000, "b": 20}, {"v": 50000, "b": 60}, {"v": 1000000, "b": 500}], sheets[0])
        check("CSV with quoted thousands", sheets[1] == [{"v": 100000, "b": 25}, {"v": 1000000, "b": 1000}], sheets[1])
        check("bonus can come first when it has a currency sign", sheets[2] == [{"v": 100000, "b": 25}], sheets[2])
        check("a sheet with no numbers gives nothing", sheets[3] == [])
        check("duplicate view counts keep the last", sheets[4] == [{"v": 10000, "b": 20}], sheets[4])
        # paydays (2026-12-12 is a Saturday)
        pd = await pg.evaluate("""[nextPayday({payEvery:'weekly', payDay:'Friday'}, '2026-12-12'), nextPayday({payEvery:'weekly', payDay:'fri'}, '2026-12-18'),
          nextPayday({payEvery:'monthly', payDay:'1, 15'}, '2026-12-12'), nextPayday({payEvery:'monthly', payDay:'last'}, '2027-02-03'),
          nextPayday({payEvery:'twice', payDay:''}, '2026-12-16'), nextPayday({payEvery:'video', payDay:'Friday'}, '2026-12-12'), nextPayday({payEvery:'monthly', payDay:'31'}, '2026-11-05')]""")
        check("next payday from the schedule", pd == ["2026-12-18", "2026-12-18", "2026-12-15", "2027-02-28", "2027-01-01", "", "2026-11-30"], pd)
        # loading a sheet in the setup form: upload and paste
        await pg.evaluate("openDrawer('r')"); await pg.wait_for_timeout(300)
        csv_path = "/tmp/ugcledger-bonus-test.csv"
        open(csv_path, "w").write("Views,Bonus\n5000,$5\n25000,$15\n")
        await pg.set_input_files("#dForm [data-tier-file]", csv_path); await pg.wait_for_timeout(300)
        check("uploading a sheet replaces the bonuses", await pg.evaluate("camp('r').tiers") == [{"v": 5000, "b": 5}, {"v": 25000, "b": 15}] and await pg.locator("#dForm [data-tier]").count() == 4)
        await pg.click("#dForm [data-tier-paste]"); await pg.fill("#pasteBox textarea", "1000\t2\n2000\t4"); await pg.click("#dForm [data-tier-use]"); await pg.wait_for_timeout(200)
        check("pasting cells replaces the bonuses", await pg.evaluate("camp('r').tiers") == [{"v": 1000, "b": 2}, {"v": 2000, "b": 4}])
        await pg.click("#dForm [data-tier-del='0']"); await pg.wait_for_timeout(150)
        check("a bonus row can be removed", await pg.evaluate("camp('r').tiers") == [{"v": 2000, "b": 4}])
        check("bonuses are saved", (await saved(pg))["campaigns"][0]["tiers"] == [{"v": 2000, "b": 4}])
        check("no errors in pay rule tests", not errs, errs)
        await ctx.close()

        # ---------- 19. v1 data moves over without changing what was earned ----------
        v1 = {"campaigns": [
            {"id": "a", "name": "Pitched flat", "type": "flat", "flat": 300, "status": "pitched", "createdAt": ago(3)},
            {"id": "b", "name": "Delivered flat", "type": "flat", "flat": 200, "status": "submitted", "earnedOn": ago(2), "createdAt": ago(9)},
            {"id": "c", "name": "Clipping", "type": "cpm", "cpm": 2, "cap": 50, "status": "live", "earnedOn": ago(5), "createdAt": ago(9)},
            {"id": "d", "name": "Paid hybrid", "type": "hybrid", "flat": 100, "cpm": 1, "status": "paid", "earnedOn": ago(8), "createdAt": ago(20), "archived": True},
            {"id": "e", "name": "Commission", "type": "commission", "pct": 30, "status": "live", "createdAt": ago(9)}],
            "posts": [{"id": "x", "campaignId": "c", "title": "clip", "platform": "TikTok", "postedOn": ago(4), "views": 10000, "history": [{"d": ago(4), "v": 10000}]},
                      {"id": "y", "campaignId": "d", "title": "h", "platform": "TikTok", "postedOn": ago(8), "views": 30000, "history": [{"d": ago(8), "v": 30000}]}],
            "payments": [{"id": "q", "campaignId": "d", "amount": 130, "date": ago(1)}], "earnings": [{"id": "z", "campaignId": "e", "amount": 12, "date": ago(1)}]}
        ctx, pg, errs = await new_page(b, v1)
        st = await S(pg)
        check("v1 stages become active / ended", [c["status"] for c in st["campaigns"]] == ["active", "active", "active", "ended", "active"])
        check("v1 pay types dropped", not any("type" in c or "archived" in c for c in st["campaigns"]))
        t = await pg.evaluate("Object.fromEntries(S.campaigns.map(c => [c.id, campaignTotals(c)]))")
        check("pitched flat fee is still to come, not earned", t["a"]["earned"] == 0 and t["a"]["expected"] == 300)
        check("delivered flat fee stays earned", t["b"]["earned"] == 200)
        check("per-view pay and cap carry over", t["c"]["earned"] == 20 and t["d"]["earned"] == 130 and t["d"]["owed"] == 0)
        check("commission earnings carry over", t["e"]["earned"] == 12)
        check("v1 data: nothing saved at boot", not any("save" in m for m in await pg.evaluate("window.__MSGS__")))
        for v in ["overview", "campaigns", "posts", "earnings", "editing"]:
            await go(pg, v); await pg.wait_for_timeout(80)
        check("v1 data renders everywhere without errors", not errs, errs)
        await ctx.close()

        # ---------- 19a. one-click Connect through your server (no keys on the Mac) ----------
        ctx, pg, errs = await new_page(b, {"campaigns": [{"id": "h1", "name": "Hosted", "status": "active", "accounts": []}], "posts": [],
            "settings": {"dmSource": "deployed", "dmUrl": "https://auto-dm.example.app/dashboard/"}})
        check("the app tells Swift your server on start", any(m.get("social", {}).get("op") == "hosted" and m["social"]["url"] == "https://auto-dm.example.app" for m in await pg.evaluate("window.__MSGS__")))
        await pg.evaluate("ledgerSocial({type:'status', syncing:false, accounts:{tiktok:{configured:false, hosted:true, list:[]}, instagram:{configured:false, hosted:true, list:[]}, youtube:{configured:false}}})"); await pg.wait_for_timeout(100)
        await pg.evaluate("openDrawer('h1')"); await pg.wait_for_timeout(350)
        check("server platforms show Connect with no Set up", await pg.locator("#dForm [data-acc-link=tiktok]").count() == 1 and await pg.locator("#dForm [data-acc-link=instagram]").count() == 1 and await pg.locator("#dForm [data-setup=tiktok]").count() == 0)
        await pg.evaluate("window.__MSGS__ = []"); await pg.click("#dForm [data-acc-link=instagram]"); await pg.wait_for_timeout(100)
        check("Connect asks Swift to sign in", any(m.get("social", {}).get("op") == "link" and m["social"]["platform"] == "instagram" for m in await pg.evaluate("window.__MSGS__")))
        await pg.keyboard.press("Escape"); await pg.wait_for_timeout(300)
        await pg.click(".tab[data-view=settings]"); await pg.wait_for_timeout(200)
        txt = await pg.locator("#acctBox").inner_text()
        check("Settings shows them as one-click through your server", txt.count("One-click, through your server") == 2 and "Not set up" in txt, txt[:300])
        await pg.fill("[data-set=connectUrl]", "https://other.example.app/x"); await pg.locator("[data-set=connectUrl]").dispatch_event("change"); await pg.wait_for_timeout(100)
        check("changing the Connect server tells Swift", any(m.get("social", {}).get("op") == "hosted" and m["social"]["url"] == "https://other.example.app" for m in await pg.evaluate("window.__MSGS__")))
        check("no errors with one-click Connect", not errs, errs)
        await ctx.close()

        # ---------- 19b. connecting an account puts it on a campaign, so its videos log by themselves ----------
        ctx, pg, errs = await new_page(b, {"campaigns": [{"id": "one", "name": "Only one", "status": "active", "base": 10, "accounts": []}], "posts": []})
        await pg.evaluate("ledgerSocial({type:'linked', platform:'tiktok', account:'tiktok:new1', name:'solo.acct'})"); await pg.wait_for_timeout(100)
        check("one active campaign: a new account goes on it by itself", await pg.evaluate("camp('one').accounts") == ["tiktok:new1"] and not await pg.locator("#modalWrap.open").count())
        await ctx.close()
        ctx, pg, errs = await new_page(b, {"campaigns": [{"id": "a1", "name": "Alpha", "status": "active", "accounts": []}, {"id": "b1", "name": "Beta", "status": "active", "accounts": []},
            {"id": "z1", "name": "Old", "status": "ended", "accounts": []}], "posts": []})
        await pg.evaluate("ledgerSocial({type:'status', syncing:false, accounts:{tiktok:{configured:true, linked:true, list:[{id:'new2', name:'two.acct'}]}, instagram:{configured:false}, youtube:{configured:false}}})"); await pg.wait_for_timeout(100)
        await pg.evaluate("window.__MSGS__ = []; ledgerSocial({type:'linked', platform:'tiktok', account:'tiktok:new2', name:'two.acct'})"); await pg.wait_for_timeout(150)
        opts = await pg.locator("#modal select[name=cid] option").all_inner_texts()
        check("several campaigns: asked once which one, active only", await pg.locator("#modalWrap.open").count() == 1 and opts == ["Alpha", "Beta"], opts)
        await pg.select_option("#modal select[name=cid]", "b1"); await pg.click("#mOk"); await pg.wait_for_timeout(150)
        check("picking one puts the account on it", await pg.evaluate("camp('b1').accounts") == ["tiktok:new2"])
        await pg.evaluate("window.__MSGS__ = []; ledgerSocial({type:'syncDone'})"); await pg.wait_for_timeout(100)
        check("…and syncs again once the running sync ends", any(m.get("social", {}).get("op") == "sync" for m in await pg.evaluate("window.__MSGS__")))
        check("no errors connecting accounts", not errs, errs)
        await ctx.close()

        # ---------- 20. several accounts; each brand account feeds its campaign ----------
        ctx, pg, errs = await new_page(b, {"campaigns": [
            {"id": "kb", "name": "Lumo page", "status": "active", "base": 10, "start": ago(10), "accounts": ["tiktok:acc1", "bad key!"]},
            {"id": "md", "name": "Acme page", "status": "active", "cpm": 1, "start": ago(30), "accounts": ["tiktok:acc1"], "platforms": ["TikTok", "Instagram", "YouTube"]}], "posts": []})
        check("an account feeds one campaign (first one keeps it), bad keys dropped", await pg.evaluate("[camp('kb').accounts, camp('md').accounts]") == [["tiktok:acc1"], []])
        status2 = {"type": "status", "syncing": False, "accounts": {"tiktok": {"configured": True, "linked": True, "list": [{"id": "acc1", "name": "lumo.sample"}, {"id": "acc2", "name": "acme.sample"}]},
            "instagram": {"configured": False}, "youtube": {"configured": False}}}
        await pg.evaluate(f"ledgerSocial({json.dumps(status2)})"); await pg.wait_for_timeout(100)
        vids = {"type": "videos", "platform": "tiktok", "videos": [
            {"id": "7400000000000000001", "url": "https://www.tiktok.com/@k/video/7400000000000000001", "title": "lumo new", "postedOn": ago(2), "views": 12000, "account": "tiktok:acc1", "accountName": "lumo.sample"},
            {"id": "7400000000000000002", "url": "https://www.tiktok.com/@k/video/7400000000000000002", "title": "lumo before start", "postedOn": ago(20), "views": 5000, "account": "tiktok:acc1", "accountName": "lumo.sample"},
            {"id": "7400000000000000003", "url": "https://www.tiktok.com/@m/video/7400000000000000003", "title": "acme clip", "postedOn": ago(2), "views": 90000, "account": "tiktok:acc2", "accountName": "acme.sample"},
            {"id": "7400000000000000004", "title": "spoofed account", "postedOn": ago(1), "views": 1, "account": "instagram:acc1"}]}
        await pg.evaluate(f"ledgerSocial({json.dumps(vids)})"); await pg.wait_for_timeout(100)
        st = await S(pg)
        kp = [p for p in st["posts"] if p["campaignId"] == "kb"]
        check("a new video from a campaign's account is added to it", len(kp) == 1 and kp[0]["title"] == "lumo new" and kp[0]["views"] == 12000 and kp[0]["account"] == "tiktok:acc1", kp)
        check("videos from before the campaign started wait to be sorted", "tiktok:7400000000000000002" in [f["key"] for f in st["social"]["found"]])
        check("videos from an account without a campaign wait to be sorted", "tiktok:7400000000000000003" in [f["key"] for f in st["social"]["found"]])
        check("an account key from another platform is ignored", not any(f.get("account") == "instagram:acc1" for f in st["social"]["found"]))
        await pg.evaluate(f"ledgerSocial({json.dumps(vids)})"); await pg.wait_for_timeout(100)
        check("syncing again adds no duplicate", await pg.evaluate("S.posts.length") == 1)
        await pg.click(".tab[data-view=settings]"); await pg.wait_for_timeout(150)
        await pg.evaluate("window.__MSGS__ = []; ledgerSocial({type: 'syncDone'}); openDrawer('md')"); await pg.wait_for_timeout(350)
        check("a campaign offers connected accounts no campaign uses", await pg.locator("#dForm [data-acc-use='tiktok:acc2']").count() == 1 and await pg.locator("#dForm [data-acc-use='tiktok:acc1']").count() == 0)
        await pg.click("#dForm [data-acc-use='tiktok:acc2']"); await pg.wait_for_timeout(150)
        check("picking a campaign for an account assigns it", await pg.evaluate("camp('md').accounts") == ["tiktok:acc2"])
        check("…and syncs right away", any(m.get("social", {}).get("op") == "sync" for m in await pg.evaluate("window.__MSGS__")))
        await pg.evaluate(f"social.syncing = false; ledgerSocial({json.dumps(vids)})"); await pg.wait_for_timeout(100)
        check("its waiting video moves into the campaign", await pg.evaluate("S.posts.some(p => p.campaignId === 'md' && p.title === 'acme clip')") and "tiktok:7400000000000000003" not in await pg.evaluate("S.social.found.map(f => f.key)"))
        await pg.keyboard.press("Escape"); await pg.wait_for_timeout(300)
        await pg.evaluate("S.settings.autoAdd = false; S.posts = []; S.social.found = []; social.syncing = false")
        await pg.evaluate(f"ledgerSocial({json.dumps(vids)})"); await pg.wait_for_timeout(100)
        check("with auto-add off, nothing is added by itself", await pg.evaluate("S.posts.length") == 0 and await pg.evaluate("S.social.found.length") == 4)
        await pg.evaluate("openDrawer('md')"); await pg.wait_for_timeout(350)
        check("campaigns have TikTok, Instagram and YouTube rows with switches", await pg.locator("#dForm .plat-row input[data-plat]").count() == 3)
        await pg.uncheck("#dForm input[data-plat=TikTok]"); await pg.wait_for_timeout(200)
        check("switching a platform off drops its account from the campaign", await pg.evaluate("camp('md').accounts") == [] and "TikTok" not in await pg.evaluate("camp('md').platforms") and "Not needed" in await pg.locator("#dForm .plat-row.off").inner_text())
        await pg.check("#dForm input[data-plat=TikTok]"); await pg.wait_for_timeout(200)
        check("switching it back on offers its accounts again", await pg.locator("#dForm [data-acc-use]").count() == 1)
        await pg.keyboard.press("Escape"); await pg.wait_for_timeout(300)
        check("no errors in multi-account tests", not errs, errs)
        await ctx.close()

        # ---------- 21. Editing tab: one Claude thread per campaign ----------
        ctx, pg, errs = await new_page(b, {"campaigns": [{"id": "k", "name": "Lumo", "brand": "LuMo", "status": "active", "folder": "LuMo", "rules": "Hook in 1s"},
                                                         {"id": "m", "name": "Acme", "status": "active"}], "settings": {"editorRoot": "~/Movies/editing"}})
        await go(pg, "editing"); await pg.wait_for_timeout(150)
        check("Editing takes over the sidebar: tabs hidden, Back shown", not await pg.locator("#tabs").is_visible() and await pg.locator("#edBack").is_visible())
        check("chats live in Studio, which stays lit", await pg.locator(".tab[data-view=studio].active").count() == 1 and await pg.locator(".tab[data-view=editing]").count() == 0)
        msgs = await pg.evaluate("window.__MSGS__")
        check("editing asks Swift to check the editor and list folders", any(m.get("tool", {}).get("op") == "editorCheck" for m in msgs) and any(m.get("tool", {}).get("op") == "folders" for m in msgs))
        await pg.evaluate("ledgerTool({kind: 'folders', folders: ['LuMo', 'Acme.TV', 7]})"); await pg.wait_for_timeout(100)
        check("client folders offered for the campaign", await pg.locator("#edFolder option").all_inner_texts() == ["No folder", "LuMo", "Acme.TV"])
        await pg.evaluate("window.__MSGS__ = []")
        await pg.fill("#edIn", "edit https://drive.google.com/file/d/abc"); await pg.press("#edIn", "Enter"); await pg.wait_for_timeout(200)
        ed = [m["tool"] for m in await pg.evaluate("window.__MSGS__") if m.get("tool", {}).get("op") == "edit"]
        check("first message starts a thread with the campaign's folder and rules", len(ed) == 1 and ed[0]["cid"] == "k" and "LuMo" in ed[0]["prompt"] and "Hook in 1s" in ed[0]["prompt"] and "ugc-editor" in ed[0]["prompt"] and ed[0]["prompt"].endswith("edit https://drive.google.com/file/d/abc") and not ed[0]["session"], ed)
        check("…in the folder root with the allowed tools", ed and ed[0]["root"] == "~/Movies/editing" and "Bash" in ed[0]["allowedTools"] and ed[0]["permissionMode"] == "acceptEdits")
        check("while it works: Stop shown, Send off", await pg.locator("#edStop").count() == 1 and await pg.locator("#edSend[disabled]").count() == 1)
        await pg.click("#edBack"); check("Back goes to Studio, whose button counts it", await pg.evaluate("view") == "studio" and await pg.locator("#bEdit").inner_text() == "1"); await pg.click("#bEditing"); await pg.wait_for_timeout(80)
        for e in [{"type": "session", "session": "11111111-2222-3333-4444-555555555555"}, {"type": "tool", "name": "Bash", "text": "ugc all LuMo"},
                  {"type": "text", "text": "Done: <img src=x onerror=alert(1)> https://example.com/out.mp4"}, {"type": "result", "session": "11111111-2222-3333-4444-555555555555", "seconds": 95}, {"type": "exit", "code": 0}]:
            await pg.evaluate(f"ledgerTool({json.dumps(dict(kind='edit', cid='k', **e))})")
        await pg.wait_for_timeout(150)
        th = await pg.evaluate("S.editing.k")
        check("the thread keeps its session and the chat", th["session"] == "11111111-2222-3333-4444-555555555555" and [m["who"] for m in th["log"]] == ["me", "tool", "claude", "note"], th)
        check("Claude's reply is shown as text, links clickable", await pg.locator(".msgs img").count() == 0 and await pg.locator(".msgs a[href='https://example.com/out.mp4']").count() == 1)
        check("done: Send back on", await pg.locator("#edSend[disabled]").count() == 0 and await pg.locator("#edStop").count() == 0)
        await pg.evaluate("window.__MSGS__ = []")
        await pg.fill("#edIn", "make the captions bigger"); await pg.click("#edSend"); await pg.wait_for_timeout(150)
        ed = [m["tool"] for m in await pg.evaluate("window.__MSGS__") if m.get("tool", {}).get("op") == "edit"]
        check("later messages resume the same session as-is", ed and ed[0]["session"] == "11111111-2222-3333-4444-555555555555" and ed[0]["prompt"] == "make the captions bigger")
        await pg.click("#edStop"); await pg.wait_for_timeout(100)
        check("Stop asks Swift to stop that campaign's editor", any(m.get("tool", {}).get("op") == "stopEdit" and m["tool"]["cid"] == "k" for m in await pg.evaluate("window.__MSGS__")))
        await pg.evaluate("ledgerTool({kind: 'edit', cid: 'k', type: 'exit', code: 15, stopped: true})"); await pg.wait_for_timeout(100)
        await pg.evaluate("ledgerTool({kind: 'edit', cid: 'm', type: 'exit', code: 1, text: 'boom'})"); await pg.wait_for_timeout(100)
        check("another campaign finishing shows a toast", "Acme" in await pg.locator("#toastMsg").inner_text())
        await pg.evaluate("ledgerTool({kind: 'edit', cid: 'nope', type: 'text', text: 'x'}); ledgerTool({kind: 'edit', cid: 'k', type: 'session', session: 'bad session!'})")
        check("events for unknown campaigns or bad sessions are ignored", await pg.evaluate("!S.editing.nope && S.editing.k.session === '11111111-2222-3333-4444-555555555555'"))
        await pg.click("#edNew"); await pg.click("#edNew"); await pg.wait_for_timeout(150)
        check("New thread starts fresh", await pg.evaluate("S.editing.k.log.length === 0 && S.editing.k.session === ''"))
        sv = await saved(pg)
        check("threads are saved", "m" in sv["editing"])
        await pg.click(".ed-list button[data-ed=m]"); await pg.wait_for_timeout(100)
        check("switching campaigns shows that thread", "Acme" in await pg.locator(".thread-head").inner_text() and "boom" in await pg.locator(".msgs").inner_text())
        await pg.evaluate("ledgerTool({kind: 'editorCheck', claude: '', skill: false, root: true, running: []})"); await pg.wait_for_timeout(100)
        check("missing Claude Code or skill is explained", "isn't installed" in await pg.locator("#page").inner_text())
        check("no errors in editing tests", not errs, errs)
        await ctx.close()
        ctx, pg, errs = await new_page(b, {"campaigns": [{"id": "k", "name": "K"}], "editing": {"k": {"session": "x\"><img>", "log": [{"who": "me", "t": "hi"}, {"who": "evil", "t": "<b>"}, 5]}, "ghost": {"log": []}}})
        check("hostile editing data cleaned", await pg.evaluate("JSON.stringify(S.editing)") == '{"k":{"session":"","log":[{"who":"me","t":"hi","at":""}]}}')
        await ctx.close()

        # ---------- 22. DMs: the dashboard takes over the window, Back returns; server starts with the app ----------
        ok_status = {"kind": "dm", "server": True, "node": True, "modules": True, "env": True, "port": 3000, "up": False, "ours": False, "log": []}
        ctx, pg, errs = await new_page(b, {"campaigns": [{"id": "k", "name": "K"}], "settings": {"dmDir": "~/instagram-auto-dm", "dmAutoStart": True, "dmSource": "local"}})
        dm_ops = lambda ms: [m["tool"] for m in ms if m.get("tool", {}).get("op", "").startswith("dm")]
        msgs = lambda: pg.evaluate("window.__MSGS__")
        check("launch asks for the DM server's state", any(o["op"] == "dmStatus" and o["dir"].endswith("instagram-auto-dm") for o in dm_ops(await msgs())))
        check("auto-DMs have one place in the sidebar", await pg.locator(".tab[data-view=dms]").count() == 1 and "Auto-DMs" in await pg.locator(".tab[data-view=dms]").inner_text() and "Inbox" not in await pg.locator(".side").inner_text())
        await pg.evaluate(f"window.__MSGS__ = []; ledgerTool({json.dumps(ok_status)})"); await pg.wait_for_timeout(100)
        check("set up but not running: the app starts it", [o["op"] for o in dm_ops(await msgs())] == ["dmStart"])
        await pg.evaluate(f"window.__MSGS__ = []; ledgerTool({json.dumps(ok_status)})"); await pg.wait_for_timeout(100)
        check("…not again within a minute", not dm_ops(await msgs()))
        await pg.evaluate(f"dmLastAuto = Date.now() - 61000; window.__MSGS__ = []; ledgerTool({json.dumps(ok_status)})"); await pg.wait_for_timeout(100)
        check("found down later: started again", [o["op"] for o in dm_ops(await msgs())] == ["dmStart"])
        up = dict(ok_status, up=True, ours=True, log=["Server running on port 3000", "<script>x</script>"])
        await pg.evaluate(f"ledgerTool({json.dumps(up)})"); await pg.wait_for_timeout(100)
        check("sidebar shows the server is running", await pg.locator("#bDm.on").count() == 1)
        await go(pg, "posts"); await pg.wait_for_timeout(100)
        await pg.evaluate("window.__MSGS__ = []")
        await go(pg, "dms"); await pg.wait_for_timeout(150)
        check("clicking DMs shows the app's own page, nothing over the window", await pg.evaluate("view") == "dms" and await pg.locator("#auBody").count() == 1 and not [o for o in dm_ops(await msgs()) if o["op"] == "dmView"])
        r = [o for o in dm_ops(await msgs()) if o["op"] == "dmRead"]
        check("…asking the server on this Mac", r and all(o["url"] == "http://127.0.0.1:3000" for o in r) and r[0]["what"] == "accounts", r)
        await pg.evaluate("ledgerCommand('newPost')"); await pg.wait_for_timeout(150)
        check("a menu shortcut works from there", await pg.locator("#modalWrap.open").count() == 1)
        await pg.keyboard.press("Escape"); await pg.wait_for_timeout(150)
        await pg.evaluate(f"window.__MSGS__ = []; ledgerTool({json.dumps(dict(up, up=False, ours=False))})"); await pg.wait_for_timeout(150)
        check("server stops: the page says so and can start it", await pg.evaluate("view") == "dms" and await pg.locator("#auBody").count() == 0 and await pg.locator("#page [data-dm=start]").count() == 1)
        check("sidebar dot off when it stops", await pg.locator("#bDm.on").count() == 0)
        await pg.click(".tab[data-view=settings]"); await pg.wait_for_timeout(100)
        await pg.evaluate(f"ledgerTool({json.dumps(up)})"); await pg.wait_for_timeout(100)
        await pg.click("#page [data-dm=stop]"); await pg.wait_for_timeout(50)
        await pg.evaluate(f"dmLastAuto = 0; window.__MSGS__ = []; ledgerTool({json.dumps(dict(up, up=False, ours=False))})"); await pg.wait_for_timeout(100)
        check("after you press Stop it stays stopped", not [o for o in dm_ops(await msgs()) if o["op"] == "dmStart"])
        await go(pg, "dms"); await pg.wait_for_timeout(100)
        await pg.evaluate("window.__MSGS__ = []"); await pg.click("#page [data-dm=start]"); await pg.wait_for_timeout(100)
        check("Start on the DMs page starts it", any(o["op"] == "dmStart" for o in dm_ops(await msgs())))
        await pg.evaluate(f"ledgerTool({json.dumps(up)})"); await pg.wait_for_timeout(150)
        check("…and the results come back once it answers", await pg.locator("#auBody").count() == 1)
        await pg.click(".tab[data-view=settings]"); await pg.wait_for_timeout(150)
        check("Settings shows the server and can stop it", "Running" in await pg.locator(".settings-group:has-text('Auto-DM folder')").inner_text() and await pg.locator("#page [data-dm=stop]").count() == 1)
        await pg.click("#page [data-dm=log]"); await pg.wait_for_timeout(150)
        check("Server log opens the log, as text", await pg.evaluate("view") == "dms" and "Server running" in await pg.locator("pre.log").inner_text() and await pg.locator("pre.log script").count() == 0)
        await go(pg, "dms"); await pg.wait_for_timeout(100)
        check("clicking DMs again leaves the log", await pg.locator("#auBody").count() == 1)
        await pg.evaluate("S.settings.dmUrl = 'https://dm.example.com/dashboard'; commit()")
        await pg.click(".tab[data-view=settings]"); await pg.click("#page [data-dm=log]"); await pg.wait_for_timeout(100)
        await pg.click("#dmSrc [data-src=deployed]"); await pg.wait_for_timeout(100)
        await pg.evaluate("window.__MSGS__ = []"); await go(pg, "dms"); await pg.wait_for_timeout(100)
        check("can switch to the deployed server", await pg.evaluate("au.from") == "https://dm.example.com" and (await saved(pg))["settings"]["dmSource"] == "deployed")
        await pg.evaluate("S.settings.dmUrl = ''; S.settings.dmSource = 'local'; commit()")
        await pg.evaluate(f"ledgerTool({json.dumps(dict(ok_status, modules=False, env=False))})"); await pg.wait_for_timeout(100)
        await go(pg, "dms"); await pg.wait_for_timeout(150)
        check("not set up: DMs page explains, Start off", await pg.evaluate("view") == "dms" and "npm install" in await pg.locator("#page").inner_text() and await pg.locator("#page [data-dm=start][disabled]").count() == 1)
        await pg.click(".tab[data-view=settings]"); await pg.wait_for_timeout(100)
        await pg.uncheck("[data-set=dmAutoStart]"); await pg.wait_for_timeout(100)
        check("auto-start can be turned off", (await saved(pg))["settings"]["dmAutoStart"] is False)
        check("no errors in DMs tests", not errs, errs)
        await ctx.close()
        ctx, pg, errs = await new_page(b, {"campaigns": [{"id": "k", "name": "K"}], "settings": {"dmAutoStart": False, "theme": "dark"}})
        await pg.evaluate(f"window.__MSGS__ = []; ledgerTool({json.dumps(ok_status)})"); await pg.wait_for_timeout(100)
        check("with auto-start off, launch doesn't start it", not [m for m in await pg.evaluate("window.__MSGS__") if m.get("tool", {}).get("op") == "dmStart"])
        await ctx.close()

        # ---------- 23. settings that change things ----------
        ctx, pg, errs = await new_page(b, {"campaigns": [{"id": "k", "name": "K", "status": "active", "base": 100, "postsPerDay": 2}],
            "posts": [{"id": "p", "campaignId": "k", "title": "t", "platform": "TikTok", "postedOn": ago(0), "views": 10}], "payments": [{"id": "q", "campaignId": "k", "amount": 100, "date": ago(0)}],
            "settings": {"syncHours": 7, "taxPct": 500, "side": "nope", "weekStart": 3}})
        check("bad settings fixed on load", await pg.evaluate("[S.settings.syncHours, S.settings.taxPct, S.settings.side, S.settings.weekStart]") == [3, 60, "month", 1])
        await pg.click(".tab[data-view=settings]"); await pg.wait_for_timeout(150)
        await pg.select_option("[data-set=syncHours]", "0.5"); await pg.wait_for_timeout(100)
        check("sync every 30 minutes is kept", await pg.evaluate("[S.settings.syncHours, normalize(JSON.parse(JSON.stringify(S))).settings.syncHours]") == [0.5, 0.5] and await pg.locator("[data-set=syncHours]").input_value() == "0.5" and "every 30 minutes while" in await pg.inner_text("#acctBox"))
        await pg.evaluate(f"ledgerSocial({json.dumps(status)}); ledgerSocial({{type: 'syncDone'}}); S.alerts.sent['reels:asked'] = today()")
        due = "(m) => { S.social.lastSync = new Date(Date.now() - m * 60e3).toISOString(); social.syncing = false; window.__MSGS__ = []; maybeAutoSync(); return window.__MSGS__.some((x) => x.social && x.social.op === 'sync'); }"
        check("it syncs after 31 minutes, not after 29", [await pg.evaluate(due, 29), await pg.evaluate(due, 31)] == [False, True])
        await pg.evaluate("ledgerSocial({type: 'syncDone'})")
        await pg.select_option("[data-set=syncHours]", "0"); await pg.wait_for_timeout(100)
        await pg.evaluate(f"window.__MSGS__ = []; ledgerSocial({json.dumps(status)})"); await pg.wait_for_timeout(100)
        check("sync set to manual: no automatic sync", not any(m.get("social", {}).get("op") == "sync" for m in await pg.evaluate("window.__MSGS__")))
        await pg.fill("[data-set=goal]", "400"); await pg.locator("[data-set=goal]").dispatch_event("change")
        await pg.fill("[data-set=taxPct]", "25"); await pg.locator("[data-set=taxPct]").dispatch_event("change")
        check("no earnings card or its setting in the sidebar", await pg.locator("#sideCard").count() == 0 and await pg.locator("[data-set=side]").count() == 0)
        check("Settings sits at the bottom of the sidebar", await pg.locator(".side-bottom .tab[data-view=settings]").count() == 1)
        check("made by @jynnscales credit shown", (await pg.locator(".credit").inner_text()).strip() == "made by @jynnscales")
        await pg.uncheck("[data-set=autoAdd]"); await pg.wait_for_timeout(100)
        check("auto-add switch saves", (await saved(pg))["settings"]["autoAdd"] is False)
        await pg.click(".tab[data-view=overview]"); await pg.wait_for_timeout(150)
        check("goal shown on Home", await pg.locator(".hm .track").count() == 1 and "of $400" in await pg.locator(".hm").inner_text(), await pg.locator(".hm").inner_text())
        await pg.click(".tab[data-view=earnings]"); await pg.wait_for_timeout(150)
        check("tax set-aside shown on earnings", "Set aside $25 for taxes" in await pg.locator(".stats").first.inner_text())
        await pg.click(".tab[data-view=settings]"); await pg.wait_for_timeout(150)
        await pg.select_option("[data-set=defaultPlatform]", "Instagram")
        await pg.evaluate("postForm()"); await pg.wait_for_timeout(200)
        check("new posts default to the chosen platform", await pg.locator("#mForm [name=platform]").input_value() == "Instagram")
        await pg.keyboard.press("Escape")
        check("no errors in settings tests", not errs, errs)
        await ctx.close()

        # ---------- 24. Home: cards, to-dos, posting streak, campaigns ----------
        ctx, pg, errs = await new_page(b, {"campaigns": [{"id": "k", "name": "Lumo", "status": "active", "base": 10, "postsPerDay": 3, "handles": {"TikTok": "@lumo"}, "platforms": ["TikTok"]},
                                                         {"id": "m", "name": "Acme", "status": "active", "cpm": 1},
                                                         {"id": "z", "name": "No deal yet", "status": "active"},
                                                         {"id": "q", "name": "Paused one", "status": "paused"}],
            "posts": [{"id": f"p{i}", "campaignId": "k", "title": f"v{i}", "platform": "TikTok", "postedOn": ago(i // 2), "views": 1000 * (i + 1), "likes": 100, "comments": 10, "shares": 5} for i in range(6)]
                   + [{"id": "big", "campaignId": "m", "title": "<b>big one</b>", "platform": "Instagram", "postedOn": ago(0), "views": 90000, "url": "https://www.instagram.com/reel/DAbc123xyz/", "likes": 9000, "saves": 1000},
                      {"id": "old", "campaignId": "m", "title": "old one", "platform": "TikTok", "postedOn": ago(70), "views": 5000, "history": [{"d": ago(70), "v": 5000}]}],
            "social": {"found": [{"platform": "tiktok", "key": "tiktok:123456789", "id": "123456789", "title": "unsorted"}]}})
        txt = await pg.locator("#page").inner_text()
        check("Home greets you, money first", re.search(r"Good (morning|afternoon|evening)|Up late", txt) and await pg.locator(".hm .big").count() == 1 and "Set a monthly goal" in txt, txt[:200])
        f = await pg.evaluate("forecast()"); check("Home's month matches the forecast", f"${round(f['soFar']):,}" in (await pg.locator(".hm .big").inner_text()).replace(",", ",") or f["soFar"] >= 1000, f)
        check("today's and yesterday's money and views shown", "Today" in txt and "Yesterday" in txt)
        hot = await pg.evaluate("hotVideos().map(x => x.p.id)"); check("taking off: most gained first, each video once, 5 at most", hot[0] == "big" and len(hot) == len(set(hot)) <= 5 and "old" not in hot, hot)
        check("taking off: titles escaped, video linked", await pg.locator(".hot .t b, .newest .t b").count() == 0 and await pg.locator("#page a[href*=DAbc123xyz]").count() == 1)
        mv = await pg.evaluate("nextMove()"); al = [mv["first"]] + mv["rest"]
        check("next move: today's post comes before set-up chores", mv["first"]["k"] == "post" and "Post 1 more video today" in txt and "2 of 3 done" in txt, mv["first"])
        check("next move: nothing dropped", sum(x["t"] == "Link the accounts you post on" for x in al) == 3 and any(x["t"] == "Set up the pay rules" for x in al) and any("Sort 1 new video" in x["t"] for x in al), al)
        check("paused campaigns have nothing to do", not any(x["who"] == "Paused one" for x in al))
        await pg.locator(".alsos summary").click(); check("the rest opens up", await pg.locator(".also:visible").count() == len(al) - 1)
        check("posting streak counts days in a row", "3 days" in await pg.locator(".week").inner_text() and await pg.locator("#squares .sq.now").count() == 1)
        check("growth chart: 30 days, dots on posting days, nothing marked estimated", await pg.locator("#growChart .hit").count() == 30 and await pg.locator("#growChart .gp").count() == 3 and await pg.locator("#growChart .est").count() == 0)
        await pg.hover("#growChart .hit[data-i='29']"); tip = await pg.locator("#growChart .gtip").inner_text(); check("hovering a day tells its views, earnings and videos", all(x in tip for x in ["Views", "Earned", "Posted", "$"]), tip)
        sq = await pg.evaluate("[document.querySelectorAll('#squares .sq').length, document.querySelectorAll('#squares .sq.s3').length, document.querySelectorAll('#squares .sq.s2').length, daysBetween(weekStartOf(today()), today()) + 1, Math.abs($('squares').clientWidth - $('squares').querySelector('svg').getBoundingClientRect().width), document.querySelector('.yr').getBoundingClientRect().width / document.querySelector('.yr').getBoundingClientRect().height]"); check("posting squares: whole weeks, darker with more videos, filling a wide card", sq[0] % 7 == sq[3] % 7 and sq[0] > 84 and sq[1] == 1 and sq[2] == 2 and sq[4] <= 1 and sq[5] > 1.6, sq)
        last = sq[0] - 1; await pg.hover(f"#squares .hit[data-i='{last}']"); tip = await pg.locator("#squares .gtip").inner_text(); check("a square tells that day's story", "3 videos" in tip and "Earned" in tip, tip)
        check("the ring around the last square isn't cut off", await pg.evaluate("(() => { const v = document.querySelector('#squares svg'), r = document.querySelector('#squares .hit.on').getBoundingClientRect(), c = v.closest('.card').getBoundingClientRect(); return getComputedStyle(v).overflow === 'visible' && r.right + 2 < c.right && r.bottom + 2 < c.bottom; })()"))
        await pg.hover(".hm .big"); await pg.focus("#squares svg"); await pg.keyboard.press("ArrowUp"); await pg.keyboard.press("ArrowLeft"); check("arrow keys move by day and by week", await pg.locator("#squares .hit.on").get_attribute("data-i") == str(last - 7)); await pg.keyboard.press("Escape")
        await pg.click(f"#squares .hit[data-i='{last}']"); check("clicking a square opens that day", await pg.evaluate("[view, calDay === today()]") == ["plan", True]); await pg.click(".tab[data-view=overview]"); await pg.wait_for_timeout(80)
        nw = await pg.locator(".newest").inner_text(); check("the newest video has its own card and isn't repeated in Taking off", "big one" in nw and "big one" not in await pg.locator(".off").inner_text(), nw)
        # since you last looked: only what came in after the last visit
        check("first visit: no since line, Today already says it", await pg.locator(".since").count() == 0 and await pg.evaluate("S.seen.base") is None)
        r = await pg.evaluate("""(() => { const keep = JSON.stringify(S), hrs = (h) => new Date(Date.now() - h * 36e5).toISOString(); S.campaigns[0].tiers = [{v: 5000, b: 40}];
          S.seen = {at: hrs(5), v: {...seenNow(), p0: 400, p5: 4900}, base: null}; delete S.seen.v.p1; delete S.seen.v.old; render(); const t1 = document.querySelector('.since').innerText, x = sinceSeen();
          render(); const same = document.querySelector('.since').innerText === t1; const n = normalize(JSON.parse(JSON.stringify(S))).seen, kept = JSON.stringify(n) === JSON.stringify(S.seen); S = normalize(JSON.parse(keep)); render(); return [x, t1, same, kept]; })()""")
        check("since you last looked: views, pay, bonuses and new videos", r[0]["views"] == 600 + 1100 + 2000 and r[0]["hits"] == 1 and r[0]["posted"] == 1 and abs(r[0]["earned"] - 50) < .01 and "1 bonus reached" in r[1] and r[1].startswith("Since"), r)
        check("…it stays while you look around, and survives a restart", r[2] and r[3], r)
        # how the newest one is doing, at the same age
        r = await pg.evaluate("""(() => { const keep = JSON.stringify(S), t = Date.now() / 1000, mk = (id, v6, v12) => ({id, campaignId: 'k', title: id, platform: 'TikTok', linked: 'tiktok:' + id, postedOn: addDays(today(), -9), views: 9000, history: [{d: addDays(today(), -9), v: 500}, {d: today(), v: 9000}], early: [[6, v6], [12, v12]]});
          S.posts = [mk('a1', 100, 300), mk('a2', 200, 400), mk('a3', 300, 500)]; updateFromVideo(S.posts[0], {key: 'tiktok:a1', views: 9001});
          const q = {id: 'nn', campaignId: 'k', title: 'newest', platform: 'TikTok', postedOn: today(), history: []}; S.posts.push(q); updateFromVideo(q, {key: 'tiktok:nn', at: Math.round(t - 9 * 3600), views: 900}); updateFromVideo(q, {key: 'tiktok:nn', at: Math.round(t - 9 * 3600), views: 900}); render();
          const out = [normalFor(q), document.querySelector('.newest').innerText, q.early, S.posts[0].early.length, normalize(JSON.parse(JSON.stringify(S))).posts[3].early]; delete q.early; out.push(normalFor(q)); S.posts = [q]; out.push(normalFor(q)); S = normalize(JSON.parse(keep)); render(); return out; })()""")
        check("newest video against the usual at the same hour", r[0]["usual"] == 300 and "3x normal" in r[1] and "after 9 hours" in r[1] and "9 hours in" in r[1], r)
        check("views kept at each sync of the first 3 days, once per half hour", r[2] == [[9, 900]] == r[4] and r[3] == 2, r)
        check("without hourly numbers it compares by day, and says nothing with too few videos", r[5]["where"] == "on the first day" and r[5]["usual"] == 500 and r[6] is None, r)
        await pg.evaluate("window.__MSGS__ = []; thumbs.asked.clear(); ledgerSocial({type: 'videos', platform: 'instagram', videos: [{id: '9', url: 'https://www.instagram.com/reel/DAbc123xyz/', views: 90000, postedOn: today(), thumb: 'https://x.cdninstagram.com/a.jpg'}]})"); await pg.wait_for_timeout(80)
        th = [m for m in await pg.evaluate("window.__MSGS__.filter(m => m.tool && m.tool.op === 'thumbs').map(m => m.tool)")]; check("covers asked for with the address the sync gave", any(i == {"k": "instagram:DAbc123xyz", "url": "https://x.cdninstagram.com/a.jpg"} for m in th for i in m["items"]), th)
        await pg.evaluate("ledgerTool({kind: 'thumb', k: 'instagram:DAbc123xyz', data: 'data:text/html;base64,AAAA'}); ledgerTool({kind: 'thumb', k: 'instagram:DAbc123xyz', data: 'data:image/jpeg;base64,\" onerror=alert(1)'})"); check("only a plain picture is accepted as a cover", await pg.locator(".cover img").count() == 0)
        await pg.evaluate("ledgerTool({kind: 'thumb', k: 'instagram:DAbc123xyz', data: 'data:image/jpeg;base64,/9j/AAAA'})"); check("a cover shows, and isn't saved to the data file", await pg.locator(".cover img").count() == 1 and "cdninstagram" not in json.dumps(await saved(pg)) and "base64" not in json.dumps(await saved(pg)))
        check("weekly followers and DMs hidden until the server answers", "Followers" not in txt)
        await pg.evaluate("ledgerTool({kind: 'dmLedger', accounts: [{ig_id: '1', username: 'me', health: {}, posts: [], week: {followers: {change: -4, since: '2020-01-01 00:00:00'}, dmed: 20, tapped: 7}}]})"); gs = await pg.locator(".gside").inner_text(); check("weekly followers and DMs", "−4" in gs and "this week" in gs and "7 tapped the link" in gs, gs)
        est = await pg.evaluate("(() => { const keep = S.posts; S.posts = [{id: 'x1', campaignId: 'k', linked: 'instagram:x1', postedOn: addDays(today(), -20), views: 900, history: [{d: addDays(today(), -2), v: 900}]}]; const r = [estimatedUntil(), addDays(today(), -2)]; S.posts = [{...S.posts[0], postedOn: addDays(today(), -3)}]; r.push(estimatedUntil()); S.posts = keep; return r; })()"); check("days before tracking began are marked estimated, fresh ones aren't", est[0] == est[1] and est[2] == "", est)
        g = await pg.evaluate("(() => { S.settings.goal = 100000; render(); const a = document.querySelector('.hm-main').innerText; S.settings.goal = 1; render(); const b = document.querySelector('.hm-main').innerText; S.settings.goal = 0; render(); return [a, b]; })()"); check("goal: how short you are, or reached", "short" in g[0] and "Goal reached" in g[1], g)
        await pg.click(".move .btnrow [data-act=newPost]"); await pg.wait_for_timeout(200)
        check("Log from the next move picks that campaign", await pg.locator("#mForm [name=campaignId]").input_value() == "k")
        check("the post form has no saves field", await pg.locator("#mForm [name=saves]").count() == 0)
        await pg.keyboard.press("Escape"); await pg.wait_for_timeout(150)
        await pg.click("[data-plan-cid=k]"); await pg.wait_for_timeout(120); check("Plan it opens a plan for that campaign, today", await pg.locator("#mForm [name=campaignId]").input_value() == "k" and await pg.locator("#mForm [name=date]").input_value() == await pg.evaluate("today()")); await pg.keyboard.press("Escape"); await pg.wait_for_timeout(150)
        await pg.evaluate("document.querySelector('.alsos details').open = true"); await pg.locator(".also", has_text="No deal yet").get_by_role("button", name="Set up").click(); await pg.wait_for_timeout(350)
        check("a to-do's Set up button opens that campaign", await pg.evaluate("openCampaign") == "z")
        await pg.keyboard.press("Escape"); await pg.wait_for_timeout(300)
        await pg.evaluate("document.querySelector('.alsos details').open = true"); await pg.click("button[data-go=posts]"); await pg.wait_for_timeout(150)
        check("Sort goes to the new videos on Posts", await pg.evaluate("view") == "posts" and await pg.locator("#foundBox tr[data-found]").count() == 1)
        await pg.click(".tab[data-view=overview]"); await pg.wait_for_timeout(150)
        await pg.evaluate("ana.range = '30'"); await pg.click(".hm-cell[data-go=analytics]"); await pg.wait_for_timeout(200)
        check("Today opens Analytics", await pg.evaluate("view") == "analytics"); await pg.evaluate("ana.range = '30'; render()")

        # ---------- 25. Analytics ----------
        kp = await pg.locator("#anaMetric").inner_text()
        check("analytics cards: views, videos, earnings, per 1,000 views", all(x in kp for x in ["Views", "Videos posted", "Earnings", "Earnings per 1,000 views"]), kp)
        exp = await pg.evaluate("(() => { const r = rangeStats(addDays(today(), -29), today()); return [compact(r.views), r.videos, money(r.postPay / r.views * 1000, 2)]; })()")
        check("30-day numbers match the ledger's math", exp[0] in kp and f"\n{exp[1]}\n" in "\n" + kp + "\n" and exp[2] in kp, (exp, kp))
        check("old views aren't in the last 30 days", await pg.evaluate("rangeStats(addDays(today(), -29), today()).views") == 21000 + 90000)
        check("a bar per day for 30 days", await pg.locator("#anaChart svg").count() == 1 and await pg.locator("#anaChart .bar").count() >= 3 and await pg.locator("#anaChart .hit").count() == 30)
        dd = await pg.evaluate("(() => { const r = rangeStats(today(), today()); return [compact(r.views), money(Math.round(r.earned)), String(r.videos)]; })()"); base = await pg.locator("#anaMetric .v").all_inner_texts()
        await pg.wait_for_timeout(350); box = await pg.locator("#anaChart").bounding_box(); await pg.hover("#anaChart .hit[data-i='29']"); await pg.wait_for_timeout(60); hv = await pg.locator("#anaMetric .v").all_inner_texts(); tip = await pg.locator("#anaChart .gtip").inner_text()
        check("hovering a day puts that day in the big numbers", hv[:3] == dd, (hv, dd)); check("…and its views, money and top videos in the tip", "Earned" in tip and "big one" in tip and dd[1].strip("$") in tip and await pg.locator("#anaChart .gtip img[src='x'], #anaChart .gtip .tt b").count() == 0, tip)
        now = await pg.locator("#anaChart").bounding_box(); check("hovering doesn't move the page", now == box, (box, now, await pg.evaluate("[document.querySelector('.main').scrollTop, scrollY]"))); await pg.hover(".filters"); await pg.wait_for_timeout(60); check("leaving the chart brings the period back", await pg.locator("#anaMetric .v").all_inner_texts() == base)
        await pg.focus("#anaChart svg"); await pg.keyboard.press("ArrowLeft"); await pg.keyboard.press("ArrowLeft"); check("arrow keys read the days too", await pg.locator("#anaChart .hit.on").get_attribute("data-i") == "28"); await pg.keyboard.press("Escape")
        w = await pg.evaluate("[...document.querySelectorAll('.mt')].map(x => Math.round(x.getBoundingClientRect().width)).concat([...document.querySelectorAll('.eng .stat')].map(x => Math.round(x.getBoundingClientRect().width)))"); check("the number boxes are even", max(w[:4]) - min(w[:4]) <= 1 and max(w[4:]) - min(w[4:]) <= 1, w)
        r30 = await pg.evaluate("(() => { const f = addDays(today(), -29), t = today(), r = rangeStats(f, t), m = payMix(f, t), g = gains(f, t); return [r.postPay, m.base + m.bonus + m.cpm, r.views, g.reduce((a, x) => a + x.g, 0)]; })()"); check("the money split and the videos add up to the totals", abs(r30[0] - r30[1]) < .01 and r30[2] == r30[3], r30)
        tops = await pg.locator(".tv-row").all_inner_texts()
        check("top video first, title as text, with platform and campaign", "big one" in tops[0] and "Instagram · Acme" in tops[0] and await pg.locator(".tv-row b").count() == 0, tops[:2])
        check("top video has an open link button", await pg.locator(".tv-row").first.locator("a.open-btn[target=_blank]").count() == 1 and await pg.locator(".tv-row").first.locator("a.open-btn").get_attribute("href") == "https://www.instagram.com/reel/DAbc123xyz/")
        eng = await pg.locator(".eng").inner_text()
        check("engagement rate counts likes, comments, shares and saves", "9.6%" in eng and "Saves" in eng, eng)
        await pg.click("#anaMetric button[data-m=earned]"); await pg.wait_for_timeout(150)
        check("Earnings toggle redraws the chart in money", await pg.locator("#anaChart .bar.money").count() >= 1 and "Earnings per day" in await pg.locator(".chart-card").inner_text())
        await pg.click("#anaRange button[data-r='90']"); await pg.wait_for_timeout(150)
        check("90 days: a bar per week", "per week" in await pg.locator(".chart-card").inner_text() and await pg.evaluate("$('anaChart')._data.length") == 13)
        check("90 days includes the older video's views", await pg.evaluate("rangeStats(addDays(today(), -89), today()).views") == 21000 + 90000 + 5000)
        await pg.click("#anaRange button[data-r='365']"); await pg.wait_for_timeout(150)
        check("1 year: a bar per month", "per month" in await pg.locator(".chart-card").inner_text() and await pg.evaluate("$('anaChart')._data.length") == 12)
        await pg.select_option("#anaPlat", "Instagram"); await pg.wait_for_timeout(150)
        check("platform filter: only that platform's videos", "1 post tracked" in await pg.locator(".filters").inner_text() and await pg.locator(".tv-row").count() == 1)
        await pg.select_option("#anaPlat", "all"); await pg.select_option("#anaCamp", "k"); await pg.wait_for_timeout(150)
        check("campaign filter: only that campaign", "6 posts tracked" in await pg.locator(".filters").inner_text() and "Acme" not in await pg.locator(".card", has=pg.locator(".tv-row")).inner_text())
        await pg.select_option("#anaCamp", "all"); await pg.wait_for_timeout(150)
        check("by-campaign and by-platform tables", await pg.locator("tr[data-open]").count() >= 2 and await pg.locator("tr[data-plat]").count() == 2)
        await pg.locator("tr[data-plat]").first.click(); await pg.wait_for_timeout(150)
        check("clicking a platform filters to it", await pg.evaluate("ana.platform") != "all")
        await pg.set_viewport_size({"width": 760, "height": 900}); await pg.wait_for_timeout(300)
        check("chart fits a narrow window", await pg.evaluate("$('anaChart').querySelector('svg').getBoundingClientRect().right <= $('main').getBoundingClientRect().right"))
        check("no errors on Home and Analytics", not errs, errs)
        await ctx.close()

        # ---------- 26. linking accounts from a campaign's setup ----------
        ctx, pg, errs = await new_page(b, {"campaigns": [{"id": "k", "name": "Lumo", "status": "active", "base": 10}, {"id": "m", "name": "Acme", "status": "active", "cpm": 1}], "posts": []})
        st3 = {"type": "status", "syncing": False, "accounts": {"tiktok": {"configured": True, "linked": False, "list": []}, "instagram": {"configured": True, "linked": False, "list": []}, "youtube": {"configured": False}}}
        await pg.evaluate(f"ledgerSocial({json.dumps(st3)})"); await pg.wait_for_timeout(100)
        await pg.evaluate("openDrawer('k')"); await pg.wait_for_timeout(350)
        check("setup has Link buttons for set-up platforms and Set up for the rest", await pg.locator("#dForm [data-acc-link=tiktok]").count() == 1 and await pg.locator("#dForm [data-acc-link=instagram]").count() == 1 and await pg.locator("#dForm [data-setup=youtube][data-link-for=k]").count() == 1)
        await pg.evaluate("window.__MSGS__ = []")
        await pg.click("#dForm [data-acc-link=tiktok]"); await pg.wait_for_timeout(100)
        check("Link asks Swift to sign in to that platform", any(m.get("social", {}).get("op") == "link" and m["social"]["platform"] == "tiktok" for m in await pg.evaluate("window.__MSGS__")))
        await pg.evaluate("ledgerSocial({type: 'linked', platform: 'tiktok', account: 'tiktok:kk1', name: 'lumo.sample'})"); await pg.wait_for_timeout(150)
        check("the account that signs in feeds that campaign", await pg.evaluate("camp('k').accounts") == ["tiktok:kk1"] and "Its videos go to Lumo" in await pg.locator("#toastMsg").inner_text())
        sv = await saved(pg)
        check("…and it's saved", next(c for c in sv["campaigns"] if c["id"] == "k")["accounts"] == ["tiktok:kk1"])
        st4 = json.loads(json.dumps(st3)); st4["accounts"]["tiktok"].update({"linked": True, "list": [{"id": "kk1", "name": "lumo.sample"}]})
        await pg.evaluate(f"ledgerSocial({json.dumps(st4)})"); await pg.wait_for_timeout(150)
        check("the setup form shows the new account as connected", await pg.locator("#dForm [data-acc-off='tiktok:kk1']").count() == 1)
        await pg.evaluate("ledgerSocial({type: 'linked', platform: 'tiktok', account: 'tiktok:other', name: 'someone'})"); await pg.wait_for_timeout(150)
        check("a later sign-in from Settings isn't put on the campaign", await pg.evaluate("camp('k').accounts") == ["tiktok:kk1"])
        check("…it asks which campaign instead", await pg.locator("#modalWrap.open").count() == 1)
        await pg.click("#mCancel"); await pg.wait_for_timeout(150)
        await pg.keyboard.press("Escape"); await pg.wait_for_timeout(300)
        await pg.click(".tab[data-view=campaigns]"); await pg.wait_for_timeout(150)
        check("campaign card names its linked accounts", "lumo.sample" in await pg.locator(".crow[data-id=k] .acc-line").inner_text() and "No accounts" in await pg.locator(".crow[data-id=m]").inner_text())
        await pg.click("#campSeg button[data-f=all]") if await pg.locator("#campSeg").count() else None
        await pg.evaluate("ledgerSocial({type: 'error', platform: 'tiktok', message: 'Sign-in expired.', relink: true})"); await pg.wait_for_timeout(100)
        await pg.click("#toastUndo"); await pg.wait_for_timeout(200)
        check("an account error's toast opens Settings at Linked accounts", await pg.evaluate("view") == "settings" and await pg.locator("#acctBox").count() == 1)
        await pg.click(".tab[data-view=overview]"); await pg.wait_for_timeout(150)
        check("the error is a to-do on Home", "TikTok needs attention" in await pg.locator("#page").inner_text())
        check("no errors linking from a campaign", not errs, errs)
        await ctx.close()

        # ---------- 27. Editing picks up your Claude chats ----------
        ctx, pg, errs = await new_page(b, {"campaigns": [{"id": "k", "name": "Lumo", "status": "active", "base": 10}], "posts": [], "payments": [], "settings": {"editorRoot": "~/Movies/editing"},
            "editing": {"chat:nova": {"session": "11111111-aaaa", "log": [{"who": "me", "t": "old", "at": "x"}]}, "chat:<bad\nkey>": {"session": "", "log": []}}})
        check("chat threads survive loading", await pg.evaluate("Object.keys(S.editing)") == ["chat:nova"])
        await pg.evaluate("S.editing = {}; window.__MSGS__ = []"); await go(pg, "editing"); await pg.wait_for_timeout(150)
        check("Editing asks Swift for your chats", any(m.get("tool", {}).get("op") == "chats" for m in await pg.evaluate("window.__MSGS__")))
        check("no chats: campaigns are listed", await pg.locator("[data-ed=k]").count() == 1)
        chats = [{"title": "Nova", "cwd": "/Users/x/editing", "cli": "9297b23a-dd41-4ab5-af41-cc2a2b7e01e9", "folder": "Nova", "last": 0, "report": "Koprez #5 rendered"},
                 {"title": "LuMo", "cwd": "/Users/x/editing/LuMo", "cli": "05f51dfb-38f1-4bc1-a64d-f3658054185a", "folder": "LuMo", "last": 0, "report": ""},
                 {"title": "<img src=x onerror=alert(1)>", "cwd": "/x", "cli": "bad id!", "folder": ""}]
        await pg.evaluate(f"ledgerTool({{kind: 'chats', chats: {json.dumps(chats)}}})"); await pg.wait_for_timeout(150)
        names = await pg.locator(".ed-list button").all_inner_texts()
        check("your chats are listed instead of campaigns", len(names) == 2 and names[0].startswith("Nova") and names[1].startswith("LuMo") and await pg.locator("[data-ed=k]").count() == 0, names)
        check("it says it picks up from that chat", "Picks up from your Nova chat" in await pg.locator("#edMsgs").inner_text() and "Koprez #5" in await pg.locator("#edMsgs").inner_text())
        check("chat times fit inside the sidebar", await pg.evaluate("(() => { const L = ledgerTool; L({kind: 'chats', chats: " + json.dumps([{**c, "last": 1, "title": c["title"] + " with a very long chat name that keeps going"} for c in chats[:2]]) + "}); const side = document.querySelector('.ed-side').getBoundingClientRect(), ok = [...document.querySelectorAll('.ed-list small')].every(x => x.textContent && x.getBoundingClientRect().right <= side.right && x.scrollWidth <= x.clientWidth + 1); L({kind: 'chats', chats: " + json.dumps(chats[:2]) + "}); return ok; })()"))
        await pg.click("[data-ed='chat:lumo']"); await pg.wait_for_timeout(100)
        await pg.evaluate("window.__MSGS__ = []"); await pg.fill("#edIn", "edit the new clips"); await pg.keyboard.press("Enter"); await pg.wait_for_timeout(150)
        em = [m["tool"] for m in await pg.evaluate("window.__MSGS__") if m.get("tool", {}).get("op") == "edit"]
        check("first message branches off the chat, in its folder, without the campaign preamble", len(em) == 1 and em[0]["forkFrom"] == chats[1]["cli"] and em[0]["cwd"] == "/Users/x/editing/LuMo" and em[0]["prompt"] == "edit the new clips" and not em[0]["session"] and em[0]["cid"] == "chat:lumo", em)
        await pg.evaluate("ledgerTool({kind: 'edit', cid: 'chat:lumo', type: 'session', session: '22222222-bbbb'}); ledgerTool({kind: 'edit', cid: 'chat:lumo', type: 'text', text: 'On it'}); ledgerTool({kind: 'edit', cid: 'chat:lumo', type: 'exit', code: 0})"); await pg.wait_for_timeout(150)
        check("the branch's session is kept and the reply shows", (await saved(pg))["editing"]["chat:lumo"]["session"] == "22222222-bbbb" and "On it" in await pg.locator("#edMsgs").inner_text())
        await pg.evaluate("window.__MSGS__ = []"); await pg.fill("#edIn", "now the hook"); await pg.keyboard.press("Enter"); await pg.wait_for_timeout(150)
        em = [m["tool"] for m in await pg.evaluate("window.__MSGS__") if m.get("tool", {}).get("op") == "edit"]
        check("later messages continue the branch, not the chat", len(em) == 1 and em[0]["session"] == "22222222-bbbb" and not em[0]["forkFrom"], em)
        await pg.evaluate("ledgerTool({kind: 'edit', cid: 'chat:lumo', type: 'exit', code: 0})"); await pg.wait_for_timeout(150)
        await pg.click("#edNew"); await pg.click("#edNew"); await pg.wait_for_timeout(150)
        check("Start over from chat forgets the branch", await pg.evaluate("S.editing['chat:lumo'].session") == "" and "Picks up from your LuMo chat" in await pg.locator("#edMsgs").inner_text())
        check("no errors in chat editing", not errs, errs)
        await ctx.close()
        # ---------- 28. bonus alerts, statements, deleted campaigns, what's working, DMs, phone ----------
        td = datetime.date.today(); day = lambda n: (td - datetime.timedelta(days=n)).isoformat()
        def post(i, cid, v, ago, **k): return {"id": i, "campaignId": cid, "title": k.pop("title", "physics students NEED this website #a"), "platform": "Instagram", "postedOn": day(ago),
            "url": f"https://www.instagram.com/reel/{i}AAAAA/", "linked": f"instagram:{i}AAAAA", "account": k.pop("account", "instagram:study"), "history": k.pop("history", [{"d": day(ago), "v": 0}, {"d": day(0), "v": v}]), "views": v, **k}
        D28 = {"campaigns": [{"id": "a", "name": "Aha", "status": "active", "base": 32, "minViews": 1000, "tiers": [{"v": 10000, "b": 8}, {"v": 50000, "b": 60}, {"v": 100000, "b": 150}], "accounts": ["instagram:study"], "platforms": ["Instagram"], "payVia": "Mercury"},
                             {"id": "m", "name": "Acme", "status": "active", "base": 30, "accounts": ["instagram:clips"], "platforms": ["Instagram"]}],
               "posts": [post("p1", "a", 95000, 1), post("p2", "a", 9800, 5, history=[{"d": day(5), "v": 9000}, {"d": day(0), "v": 9800}]), post("p3", "a", 8500, 60, history=[{"d": day(40), "v": 8500}]),
                         post("p4", "a", 1500, 20, title="I love this"), post("p5", "a", 1200, 21, title="I should have"), post("p6", "a", 900, 70, title="my brain <img src=x onerror=alert(1)>", history=[{"d": day(40), "v": 900}]), post("p7", "a", 60000, 6, history=[{"d": day(5), "v": 59900}, {"d": day(0), "v": 60000}]),
                         post("c1", "m", 500, 2, account="instagram:clips", title="clip one")],
               "payments": [{"id": "y1", "campaignId": "a", "amount": 100, "date": day(3)}], "settings": {"dmSource": "deployed", "dmUrl": "https://dm.example.com/dashboard/"}}
        ctx, pg, errs = await new_page(b, D28)
        msgs = lambda k: pg.evaluate(f"window.__MSGS__.filter(m => m.{k}).map(m => m.{k})")
        near = await pg.evaluate("closeToBonus().map(x => [x.p.id, x.at, x.gain])")
        check("close to a bonus: the right videos, biggest first, stalled old ones left out", near == [["p1", 100000, 90], ["p2", 10000, 8]], near)
        hm = [await pg.locator(".newest .nf").inner_text()] + await pg.locator(".hot .s.money").all_inner_texts(); check("Home shows both: one on the newest video's card, one in Taking off", "5K views to +$90" in hm[0] and hm[1:] == ["200 views to +$8"], hm)
        check("a cap with no room means no bonus to chase", await pg.evaluate("(() => { const c = camp('a'); c.cap = 92; const r = nextStep(byId(S.posts, 'p1')); c.cap = ''; return r; })()") is None)
        check("stacked bonuses add up", await pg.evaluate("(() => { const c = camp('a'); c.tierMode = 'stack'; const r = nextStep(byId(S.posts, 'p1')).gain; c.tierMode = 'top'; return r; })()") == 150)
        await pg.evaluate("window.__MSGS__ = []; checkBonusAlerts()")
        n = await msgs("notify")
        check("first run: close ones only, no old bonuses announced", len(n) == 2 and all("views away" in x["title"] for x in n), n)
        await pg.evaluate("window.__MSGS__ = []; checkBonusAlerts()"); check("no repeats", await msgs("notify") == [])
        await pg.evaluate("setViews(byId(S.posts, 'p1'), 101000); checkBonusAlerts()"); n = await msgs("notify")
        check("reaching a bonus is announced once, with what it pays", len(n) == 1 and "100K views" in n[0]["title"] and "$182" in n[0]["title"], n)
        await pg.evaluate("window.__MSGS__ = []; S.settings.bonusAlerts = false; setViews(byId(S.posts, 'p2'), 10100); checkBonusAlerts(); S.settings.bonusAlerts = true; checkBonusAlerts()")
        check("switched off: silent, and not saved up for later", await msgs("notify") == [])
        # statement
        await pg.click(".tab[data-view=earnings]"); await pg.click("[data-act=statement]"); await pg.wait_for_timeout(120)
        want = await pg.evaluate("campaignTotals(camp('a')).owed")
        check("statement total is what's owed", abs(await pg.evaluate("statementData('a', 'all').due") - want) < 0.005 and "due" in await pg.locator("#stSum").inner_text())
        check("statement parts add up", await pg.evaluate("statementData('a', 'all').rows.every(r => Math.abs(r.base + r.bonus - r.total) < .005)"))
        await modal_fill(pg, {"from": "Jo & Co"}); await pg.evaluate("window.__MSGS__ = []"); await pg.click("#mOk"); await pg.wait_for_timeout(350)
        pdf = (await msgs("pdf"))[0]
        check("statement goes to Swift as a PDF, escaped", pdf["name"].endswith(".pdf") and "Jo &amp; Co" in pdf["html"] and "<img" not in pdf["html"] and "Already paid" in pdf["html"])
        check("nothing recorded until it's saved", (await S(pg))["statements"] == [])
        await pg.evaluate("ledgerPdf(false, '')"); check("cancelled: still nothing", (await S(pg))["statements"] == [])
        await pg.evaluate("pendingStatement = {id: 's1', campaignId: 'a', amount: 200, paidBefore: 100, date: addDays(today(), -5), label: 'x'}; ledgerPdf(true)"); await pg.click(".tab[data-view=overview]")
        check("unpaid statement is a to-do after 3 days", "$200.00 still not paid" in await pg.locator("#page").inner_text())
        await pg.evaluate("S.payments.push({id: 'y2', campaignId: 'a', amount: 200, date: today(), note: ''}); commit()"); check("paid: it goes away", "still not paid" not in await pg.locator("#page").inner_text())
        many = await pg.evaluate("(() => { const d = statementData('a', 'all'); d.rows = Array.from({length: 75}, (_, i) => ({...d.rows[0], title: 'Video ' + i})); return statementHtml(d, 'x'); })()")
        check("long statements break into pages with every video once", many.count('class="sheet"') >= 3 and all(many.count(f">Video {i}<") == 1 for i in range(75)))
        # what's working + DMs
        await pg.evaluate("window.__MSGS__ = []")
        health = {"lastComment": 0, "lastDm": 0, "perDay": 1, "failed24": 0}
        await pg.evaluate("e => ledgerTool(e)", {"kind": "dmLedger", "accounts": [{"ig_id": "1", "username": "study", "health": health, "posts": [{"permalink": "https://www.instagram.com/reel/p1AAAAA/", "comments": 400, "dms": 380, "follows": 90, "clicks": 202}]}]})
        await pg.click(".tab[data-view=analytics]"); await pg.wait_for_timeout(120); txt = await pg.locator("#page").inner_text()
        check("what's working names the strongest opening", "Calls out a group" in await pg.locator(".work-say").inner_text() or "Physics students" in await pg.locator(".work-say").inner_text(), txt[-900:])
        check("DM results sit beside the video", "Comments to DMs" in txt and "2.0" in txt and "380" in txt)
        await pg.click("#workBy [data-w=secs]"); check("no lengths: says why", "doesn't share video lengths" in await pg.locator("#page").inner_text())
        hooks = await pg.evaluate("['physics students this website is GOATED', 'Stuck on a hard problem?', 'Wait for it…', 'This website saved my midterm', 'I had no choice'].map(title => autoHook({title}))")
        check("captions sort into openings", hooks == ["callout", "question", "tease", "find", "story"], hooks)
        await pg.evaluate("postForm(byId(S.posts, 'p4'))"); await modal_fill(pg, {"hook": "question", "secs": "12", "topic": "Nurses"}); await pg.click("#mOk")
        p4 = next(p for p in (await saved(pg))["posts"] if p["id"] == "p4"); check("your own tags are saved", (p4["hook"], p4["secs"], p4["topic"]) == ("question", 12, "Nurses"))
        # phone
        ph = [m for m in await msgs("tool") if m["op"] == "phonePush"]; js = json.loads(ph[-1]["json"])
        check("phone summary goes only to your DM server and has no private fields", ph[-1]["url"] == "https://dm.example.com" and js["owed"] == await pg.evaluate("round2(totals().owed)") and not any(k in ph[-1]["json"] for k in ["payVia", "Mercury", "contact", "notes"]))
        await pg.evaluate("window.__MSGS__ = []; S.settings.phoneView = false; pushPhone(true)"); check("switching it off removes the copy", [m["json"] for m in await msgs("tool") if m["op"] == "phonePush"] == ["null"])
        # DM warnings
        now = await pg.evaluate("Date.now()"); bad = {**health, "perDay": 30, "lastComment": now - 14 * 3600e3}
        await pg.evaluate("window.__MSGS__ = []"); e2 = {"kind": "dmLedger", "accounts": [{"ig_id": "1", "username": "study", "health": bad, "posts": []}]}
        await pg.evaluate("e => { ledgerTool(e); ledgerTool(e); }", e2); n = await msgs("notify")
        check("comments stopping is one warning, not two", len(n) == 1 and "No comments from @study in 14 hours" in n[0]["title"], n)
        await pg.click(".tab[data-view=overview]"); check("…and a to-do", "No comments from @study" in await pg.locator("#page").inner_text())
        await pg.evaluate("e => { window.__MSGS__ = []; ledgerTool({kind: 'dmLedger', error: 'x'}); }", None); check("one missed check is no alarm", await msgs("notify") == [])
        await pg.evaluate("ledgerTool({kind: 'dmLedger', error: 'x'})"); check("two in a row is", any("isn't answering" in x["title"] for x in await msgs("notify")))
        check("no errors in the new parts", not errs, errs); await ctx.close()

        # deleting a campaign never moves its videos
        ctx, pg, errs = await new_page(b, D28)
        await pg.evaluate("openDrawer('m')"); await pg.wait_for_timeout(100); await pg.click("#delCamp"); await pg.click("#delCamp"); await pg.wait_for_timeout(100)
        s1 = await saved(pg); check("deleted campaign is kept whole", [c["id"] for c in s1["campaigns"]] == ["a"] and s1["trash"][0]["campaign"]["id"] == "m" and len(s1["trash"][0]["posts"]) == 1)
        await pg.evaluate("ledgerSocial({type: 'linked', platform: 'instagram', account: 'instagram:clips', name: 'clips'})"); await pg.wait_for_timeout(120)
        check("reconnecting its account asks, and offers to bring it back", await pg.locator("#mForm [name=cid]").input_value() == "restore" and await pg.evaluate("camp('a').accounts") == ["instagram:study"])
        await pg.click("#mOk"); await pg.wait_for_timeout(120); s2 = await S(pg)
        check("brought back with its videos and account", next(c for c in s2["campaigns"] if c["id"] == "m")["accounts"] == ["instagram:clips"] and [p["id"] for p in s2["posts"] if p["campaignId"] == "m"] == ["c1"] and s2["trash"] == [], s2["campaigns"])
        await pg.evaluate("ledgerSocial({type: 'syncDone'}); S.campaigns.find(c => c.id === 'm').status = 'ended'; ledgerSocial({type: 'linked', platform: 'instagram', account: 'instagram:third', name: 'third'})"); await pg.wait_for_timeout(120)
        check("a second account on the same platform is asked about, not guessed", await pg.locator("#modalWrap.open").count() == 1 and await pg.evaluate("camp('a').accounts") == ["instagram:study"]); await pg.click("#mCancel")
        # a video that moved while the campaign was gone comes back with its newer numbers
        r = await pg.evaluate("(() => { S.trash = [{at: today(), campaign: {...camp('m'), status: 'active'}, posts: postsOf('m'), payments: [], earnings: []}]; S.campaigns = S.campaigns.filter(c => c.id !== 'm'); const c1 = S.posts.find(p => p.id === 'c1'); S.posts = S.posts.filter(p => p.id !== 'c1'); const q = JSON.parse(JSON.stringify(c1)); q.id = 'dup'; q.campaignId = 'a'; setViews(q, 777, addDays(today(), 0)); q.history.push({d: addDays(today(), 1), v: 900}); S.posts.push(q); restoreCampaign(S.trash[0]); return S.posts.filter(p => postKey(p) === 'instagram:c1AAAAA').map(p => [p.campaignId, p.views]); })()")
        check("a video that landed elsewhere comes back once, with the newer views", r == [["m", 900]], r)
        await pg.evaluate("commit()"); await pg.evaluate("openDrawer('m')"); await pg.wait_for_timeout(80); await pg.click("#delCamp"); await pg.click("#delCamp"); await pg.click(".tab[data-view=settings]"); await pg.click("[data-restore]"); await pg.wait_for_timeout(80)
        check("Settings brings a deleted campaign back", await pg.evaluate("!!camp('m')") and (await saved(pg))["trash"] == [])
        check("no errors deleting and restoring", not errs, errs); await ctx.close()
        # ---------- 29. calendar, winners, forecast, recap, media kit, brief ----------
        D29 = json.loads(json.dumps(D28)); D29["posts"] = [post(f"o{i}", "a", 1000 + i * 100, 20 + i, history=[{"d": day(18 + i), "v": 1000 + i * 100}]) for i in range(10)] + [post("new", "a", 9000, 1, title="nursing students NEED this <b>x</b>"), post("slow", "a", 1200, 1), post("c1", "m", 500, 9, account="instagram:clips")]
        ctx, pg, errs = await new_page(b, D29)
        ans = lambda data, i=-1: pg.evaluate("([d, i]) => { const a = window.__MSGS__.filter(m => m.tool && m.tool.op === 'ask').at(i).tool; ledgerTool({kind: 'ask', id: a.id, data: d}); }", [data, i])
        check("early winner: the new one ahead of older videos only", await pg.evaluate("earlyWinners().map(x => [x.p.id, x.beat, x.of])") == [["new", 10, 10]])
        await pg.evaluate("window.__MSGS__ = []; checkWinners(); checkWinners()"); check("early winner announced once", len([n for n in await msgs("notify") if "Early winner" in n["title"]]) == 1)
        await pg.click("[data-follow=new]"); await pg.wait_for_timeout(100)
        check("a follow-up is planned from that video", "nursing students NEED this" in await pg.locator("#mForm [name=title]").input_value() and await pg.locator("#mForm [name=campaignId]").input_value() == "a"); await pg.keyboard.press("Escape"); await pg.wait_for_timeout(150)
        check("Ideas is gone", await pg.locator("[data-view=ideas], [data-go=ideas]").count() == 0 and await pg.evaluate("!VIEWS.ideas"))
        await pg.evaluate("ledgerTool({kind: 'ask', id: 'nope', data: {name: 'x'}})"); check("an answer nobody asked for is ignored", len((await S(pg))["campaigns"]) == len(D29["campaigns"]))
        # calendar, with a script saved by an older version
        await pg.evaluate("S.drafts.push({id: 'dr1', campaignId: 'a', title: 'T1', who: 'Chem', hook: 'H', script: 'H\\n<img src=x onerror=alert(1)>', caption: 'C', at: today()}); S.drafts = normalize(JSON.parse(JSON.stringify(S))).drafts"); await pg.click(".tab[data-view=plan]"); await pg.wait_for_timeout(80)
        await pg.click("[data-draft-plan=dr1]"); await pg.wait_for_timeout(80); await modal_fill(pg, {"date": day(0)}); await pg.click("#mOk"); await pg.wait_for_timeout(80)
        s3 = await S(pg); check("an older version's script moves to the calendar", s3["drafts"] == [] and s3["plans"][0]["title"] == "T1" and "onerror" in s3["plans"][0]["script"])
        await pg.click(".tab[data-view=overview]"); check("today's plan is a to-do", "Planned for today" in await pg.locator("#page").inner_text())
        await pg.evaluate("matchPlans()"); check("videos from before the plan don't tick it off", (await S(pg))["plans"][0]["postId"] == "")
        await pg.evaluate("S.posts.push({...S.posts[0], id: 'tick', linked: 'instagram:tick1', url: '', postedOn: today(), history: []}, {...S.posts[0], id: 'tick2', linked: 'instagram:tick2', url: '', postedOn: today(), history: []}); S.plans.push({...S.plans[0], id: 'later', date: addDays(today(), 5)}); matchPlans()")
        check("a new video ticks one plan, the nearest", [x["postId"] for x in (await S(pg))["plans"]] == ["tick", ""])
        await pg.evaluate("calMonth = monthKey(addDays(today(), 5)); calDay = ''"); await pg.click(".tab[data-view=plan]"); await pg.wait_for_timeout(80)
        check("calendar shows whole weeks of one month", await pg.locator(".day").count() in (28, 35, 42) and await pg.locator(".day [data-plan=later]").count() == 1)
        to = await pg.evaluate("monthKey(addDays(today(), 5)) + '-15'"); await pg.locator(".day [data-plan=later]").drag_to(pg.locator(f".day[data-cal='{to}']")); await pg.wait_for_timeout(100)
        check("dragging a plan moves it to that day", next(x for x in (await S(pg))["plans"] if x["id"] == "later")["date"] == to); await pg.click("#toastUndo"); await pg.wait_for_timeout(80); check("…and Undo puts it back", next(x for x in (await S(pg))["plans"] if x["id"] == "later")["date"] == await pg.evaluate("addDays(today(), 5)"))
        await pg.locator(".day [data-plan=later]").click(); await pg.click("[data-p=del]"); check("a plan can be removed", len((await S(pg))["plans"]) == 1)
        await pg.click("#plNow"); await pg.wait_for_timeout(60); pn = await pg.locator("#dayPanel").inner_text(); check("today's panel: views, money, the plan that got posted", "Today" in pn and "Earned" in pn and "Posted" in pn and "Where the views came from" in pn and await pg.locator("#dayPanel .pl.done").count() == 1, pn)
        d1 = day(1); await pg.evaluate("d => openDay(d)", d1); await pg.wait_for_timeout(60); pn = await pg.locator("#dayPanel").inner_text(); check("another day shows what was posted, titles escaped", "nursing students" in pn and "Posted this day" in pn and await pg.locator("#dayPanel .dr .t b").count() == 0 and "Yesterday" in pn and await pg.locator(".day.sel").get_attribute("data-cal") == d1, pn)
        m0 = await pg.locator(".cal-bar h2").inner_text(); await pg.click("#plPrev"); await pg.wait_for_timeout(50); check("‹ goes back a month", await pg.locator(".cal-bar h2").inner_text() != m0); await pg.click("#calHeat [data-h=earned]"); await pg.click("#plNow"); check("days can be colored by earnings", "--good" in await pg.locator(".cal-g").get_attribute("style"))
        await pg.evaluate("S.campaigns[0].payEvery = 'monthly'; S.campaigns[0].payDay = '1'; calMonth = addMonths(curMonth(), 1); render()"); check("paydays are on the calendar", await pg.locator(".day .mark").count() >= 1)
        # forecast + backlog
        f = await pg.evaluate("forecast()"); check("forecast: so far <= likely <= up to", f["soFar"] <= f["likely"] <= f["high"], f)
        back = await pg.evaluate("[viewsAt({linked: 'instagram:x', postedOn: '2026-10-20', history: [{d: '2026-12-14', v: 0}, {d: '2026-12-15', v: 2096}, {d: '2026-12-17', v: 2100}]}, '2026-10-25'), viewsAt({postedOn: '2026-10-20', history: [{d: '2026-12-15', v: 2096}]}, '2026-10-25'), viewsAt({linked: 'instagram:x', postedOn: '2026-12-14', history: [{d: '2026-12-15', v: 50}]}, '2026-12-14')]")
        check("views from before linking land near the posting date; hand-logged and fresh ones don't move", back == [2096, 0, 0], back)
        # recap
        await pg.evaluate("view = 'recap'; render()"); txt = await pg.locator("#page").inner_text(); check("recap opens either way", "Weekly recap" in txt)
        await pg.evaluate("S.posts.push({...S.posts[0], id: 'lw', title: 'Last week one', linked: 'instagram:lw123', postedOn: addDays(weekStartOf(today()), -3), history: [{d: addDays(weekStartOf(today()), -2), v: 12000}], views: 12000}); S.recapSeen = ''; view = 'overview'; render()"); w = await pg.evaluate("recapWeek()")
        check("recap is a to-do until it's read", "weekly recap is ready" in await pg.locator("#page").inner_text()); await pg.evaluate("view = 'recap'; render()"); txt = await pg.locator("#page").inner_text()
        check("recap has the week's video and bonus", "Last week one" in txt and "Bonuses reached" in txt); await pg.evaluate("view = 'overview'; render()"); check("read: to-do gone", "weekly recap is ready" not in await pg.locator("#page").inner_text())
        # media kit
        await pg.evaluate("S.payments.push({id: 'zz', campaignId: 'a', amount: 4321, date: today(), note: ''}); window.__MSGS__ = []; pushKit()"); check("media kit: nothing sent until shared", await msgs("tool") == [])
        await pg.click(".tab[data-view=analytics]"); await pg.click("[data-go=kit]"); await pg.locator("#kOn").check(); await pg.wait_for_timeout(80); kp = [m for m in await msgs("tool") if m["op"] == "kitPush"][-1]; kj = json.loads(kp["json"])
        check("shared kit has a long random link and no money or brands", re.fullmatch(r"[a-z2-7]{20}", kj["slug"]) and kj["brands"] == [] and not any(x in kp["json"] for x in ["4321", "earned", "owed", "Mercury", "Aha\""]), kp["json"][:300])
        slug1 = kj["slug"]; await pg.locator("#kOn").uncheck(); check("turning it off takes it down", [m for m in await msgs("tool") if m["op"] == "kitPush"][-1]["json"] == "null"); await pg.locator("#kOn").check(); check("sharing again makes a new link", (await S(pg))["kit"]["slug"] != slug1)
        # brief
        await pg.evaluate("ledgerCommand('newCampaign')"); await pg.wait_for_timeout(120); await pg.click("#ncForm [data-brief=open]"); await pg.fill("[data-brief-text]", "Pay is $25 per video, 20 a month. Bonus $50 at 50k."); await pg.evaluate("window.__MSGS__ = []"); await pg.click("[data-brief=read]"); await pg.wait_for_timeout(60)
        nul = {k: None for k in ["name", "brand", "base", "minViews", "cpm", "cap", "maxVideos", "flat", "tiersAddUp", "postsPerDay", "payEvery", "payDay", "payVia", "start", "end", "contact", "rules"]}
        await ans({**nul, "name": "Glow", "base": 25, "maxVideos": 20, "tiers": [{"views": 50000, "bonus": 50}], "platforms": ["TikTok", "Nope"], "payEvery": "bogus", "unsure": ["Usage rights last 12 months"]}); await pg.wait_for_timeout(80)
        check("brief: shown before anything is filled in", "Usage rights" in await pg.locator(".found").inner_text() and await pg.locator("#ncForm [data-k=base]").input_value() == "")
        await pg.click("[data-brief=use]"); await pg.wait_for_timeout(80); check("brief: fills in what it states, leaves the rest", await pg.locator("#ncForm [data-k=base]").input_value() == "25" and await pg.locator("#ncForm [data-k=name]").input_value() == "Glow" and await pg.locator("#ncForm [data-k=cpm]").input_value() == "" and await pg.locator("#ncForm [data-tier='0'][data-tk=v]").input_value() == "50000")
        await pg.click("#mOk"); await pg.wait_for_timeout(120); g = next(c for c in (await S(pg))["campaigns"] if c["name"] == "Glow"); check("brief: campaign saved clean", g["platforms"] == ["TikTok"] and g["payEvery"] == "" and g["tiers"] == [{"v": 50000, "b": 50}], g)
        sv = await saved(pg); rt = await pg.evaluate("d => { const n = normalize(d), srt = (v) => JSON.stringify(v, (_, x) => x && typeof x === 'object' && !Array.isArray(x) ? Object.fromEntries(Object.entries(x).sort()) : x); return ['plans', 'drafts', 'kit', 'recapSeen'].every(k => srt(n[k]) === srt(d[k])); }", sv); check("everything new survives a restart", rt)
        check("no errors in the new screens", not errs, errs); await ctx.close()
        # auto-DMs from a campaign's setup
        D30 = json.loads(json.dumps(D28)); IG = "17841400000000001"
        ctx, pg, errs = await new_page(b, D30)
        tools = lambda op: pg.evaluate("op => window.__MSGS__.filter(m => m.tool && m.tool.op === op).map(m => m.tool)", op)
        await pg.evaluate("""id => { S.settings.dmSource = 'deployed'; S.settings.dmUrl = 'https://dm.example.com/dashboard/'; camp('a').accounts = ['instagram:' + id]; camp('a').platforms = ['Instagram'];
          ledgerSocial({type: 'status', accounts: {instagram: {hosted: true, linked: true, list: [{id, name: 'clips'}]}}}); openDrawer('a'); }""", IG); await pg.wait_for_timeout(150)
        drawer = lambda: pg.locator("#drawer").inner_text()
        check("auto-DMs: says nothing until the server has answered", "Auto-DMs" not in await drawer())
        tell = lambda accounts: pg.evaluate("a => { document.activeElement && document.activeElement.blur(); ledgerTool({kind: 'dmLedger', accounts: a}); }", accounts)
        mine = lambda **h: [{"ig_id": IG, "username": "clips", "health": h, "posts": []}]
        await tell([]); check("auto-DMs: off for an account the server doesn't have", "Auto-DMs off" in await drawer(), await drawer())
        await pg.evaluate("window.__MSGS__ = []"); await pg.click("[data-dm-add]"); await pg.wait_for_timeout(80); sent = await tools("dmAdd")
        check("auto-DMs: turning on names the account and sends no token", len(sent) == 1 and sent[0]["account"] == IG and sent[0]["url"] == "https://dm.example.com" and "token" not in json.dumps(sent).lower(), sent)
        check("auto-DMs: shows it's working on it", "Turning on" in await drawer())
        await pg.evaluate("id => { document.activeElement && document.activeElement.blur(); ledgerTool({kind: 'dmAdded', account: id, error: 'Meta rejected that: <b>no</b>'}); }", IG)
        check("auto-DMs: a refusal is shown as text and can be retried", "Meta rejected that: <b>no</b>" in await pg.locator("#toastMsg").inner_text() and await pg.locator("[data-dm-add]").count() == 1)
        await pg.evaluate("id => ledgerTool({kind: 'dmAdded', account: id, name: 'clips'})", IG); await tell(mine(needsLink=True)); check("auto-DMs: asks for the link", "need your link" in await drawer())
        await pg.evaluate("window.__MSGS__ = []"); await pg.click("[data-dm-open]"); await pg.wait_for_timeout(120); shown = [m for m in await tools("dmView") if m.get("show")]
        check("auto-DMs: opens that account's replies, in the app", not shown and await pg.evaluate("[view, au.acc, au.tab]") == ["dms", IG, "rules"] and await pg.locator("#drawer.open").count() == 0, shown)
        await pg.evaluate("openDrawer('a')"); await tell(mine()); check("auto-DMs: on", "Auto-DMs on" in await drawer())
        await pg.evaluate("window.__MSGS__ = []"); await tell(mine(signedOut="Session has expired")); await tell(mine(signedOut="Session has expired"))
        n = await pg.evaluate("window.__MSGS__.filter(m => m.notify).map(m => m.notify.title)"); check("auto-DMs: a dead sign-in is one warning, with a fix", n == ["Instagram signed @clips out of auto-DMs"] and "Fix auto-DMs" in await drawer(), n)
        await pg.evaluate("window.__MSGS__ = []"); await pg.evaluate("id => ledgerSocial({type: 'linked', platform: 'instagram', account: 'instagram:' + id, name: 'clips'})", IG); check("auto-DMs: connecting again renews it there too", len(await tools("dmAdd")) == 1)
        check("no errors in auto-DM setup", not errs, errs); await ctx.close()
        # ---------- someone new: from an empty app to a connected Instagram ----------
        ctx, pg, errs = await new_page(b, None)
        tools = lambda op: pg.evaluate("op => window.__MSGS__.filter(m => m.tool && m.tool.op === op).map(m => m.tool)", op)
        tell = lambda o: pg.evaluate("o => { document.activeElement && document.activeElement.blur(); ledgerTool(o); }", o)
        st = (await S(pg))["settings"]
        check("new: nothing points at someone else's folders", st["editorRoot"] == "" and st["dmDir"] == "" and st["dmAutoStart"] is False, st)
        check("new: the app doesn't look for a server on this Mac", not await tools("dmStatus") and not await tools("folders") and not await tools("chats"))
        g = await pg.locator(".guide").inner_text()
        check("new: Home shows what's left to set up", "Getting set up" in g and "0 of 4 done" in g and "Get your auto-DM server" in g, g)
        await tell({"kind": "editorCheck", "claude": "", "skill": False, "root": False, "running": []})
        check("new: no Editing tab without Claude Code", not await pg.locator("#bEditing").is_visible())
        await pg.click(".guide [data-go=dms]"); await pg.wait_for_timeout(100); t = await pg.locator("#page").inner_text()
        check("new: one click to make a server", await pg.locator("#page a.btn.primary").get_attribute("href") == "https://railway.com/new/template/myKILP" and "isn't published" not in t)
        check("new: the DMs tab explains it in plain words", "Make your server" in t and "npm" not in t and ".env" not in t and "server.js" not in t, t)
        await pg.click("[data-dm-pair]"); await pg.wait_for_timeout(120); await modal_fill(pg, {"url": "my-dm.up.railway.app", "password": "hunter2"}); await pg.click("#mOk"); await pg.click("#mOk", force=True); await pg.wait_for_timeout(60); sent = await tools("dmPair")
        check("pair: asks the server once", len(sent) == 1 and sent[0]["url"] == "my-dm.up.railway.app", len(sent))
        await pg.evaluate("ledgerTool({kind: 'dmPaired', error: \"Your server answered, but that isn't its <b>password</b>.\", field: 'password'})")
        check("pair: a wrong password is said next to the field, which is ready to retype", "isn't its <b>password</b>" in await pg.locator("#pairErr").inner_text() and await pg.evaluate("document.activeElement.name") == "password" and await pg.locator("#mOk").is_enabled())
        await pg.fill("#mForm [name=password]", "right one"); await pg.keyboard.press("Enter"); await pg.wait_for_timeout(50); await pg.evaluate("window.__SENT__ = window.__MSGS__.slice(); ledgerTool({kind: 'dmPaired', url: 'https://my-dm.up.railway.app'})"); await pg.wait_for_timeout(120)
        check("pair: the pop-up closes and nothing covers the window", not [m for m in await tools("dmView") if m.get("show")] and await pg.locator("#modalWrap.open").count() == 0)
        sv = await saved(pg); check("pair: the address is saved, the password isn't", sv["settings"]["dmUrl"] == "https://my-dm.up.railway.app/dashboard/" and "right one" not in json.dumps(sv) and "hunter2" not in json.dumps(sv))
        check("pair: its sign-in also covers one-click Connect", any(m.get("social", {}).get("op") == "hosted" and m["social"].get("url") == "https://my-dm.up.railway.app" for m in await pg.evaluate("window.__MSGS__")))
        await pg.evaluate("window.__MSGS__ = []; ledgerTool({kind: 'dmPaired', url: 'https://evil.example.com'})"); check("pair: an answer nobody asked for is ignored", (await S(pg))["settings"]["dmUrl"] == "https://my-dm.up.railway.app/dashboard/")
        await tell({"kind": "dmLedger", "accounts": [], "setup": "app", "shares": True}); await pg.wait_for_timeout(80); v = [m for m in await tools("dmView") if m.get("show")]
        check("pair: a server that isn't set up opens its setup", v and v[-1]["url"] == "https://my-dm.up.railway.app/setup", v)
        await pg.evaluate("window.__MSGS__ = []; ledgerDmBack()"); await pg.wait_for_timeout(80); check("coming back looks at the server again", len(await tools("dmLedger")) >= 1)
        await tell({"kind": "dmLedger", "accounts": [], "setup": "account", "shares": True}); await pg.click(".tab[data-view=overview]"); await pg.evaluate("window.__MSGS__ = []"); await pg.click("[data-dm-setup]"); await pg.wait_for_timeout(80)
        v = [m for m in await tools("dmView") if m.get("show")]; check("guide: Continue opens the server's setup", v and v[-1]["url"] == "https://my-dm.up.railway.app/setup", v)
        await pg.evaluate("ledgerDmBack(); openDms()"); await pg.wait_for_timeout(60); check("…and the DMs tab offers it too until there's an account", await pg.locator("#page [data-dm-setup]").count() == 1)
        await pg.evaluate("S.campaigns.push(normalize({campaigns: [{id: 'nw', name: 'Glow', status: 'active', platforms: ['Instagram', 'TikTok']}]}).campaigns[0]); commit(); ledgerSocial({type: 'status', accounts: {instagram: {list: []}, tiktok: {list: []}}})")
        await tell({"kind": "dmLedger", "accounts": [{"ig_id": IG, "username": "<i>me</i>", "health": {}, "posts": []}], "setup": "done", "shares": True}); await pg.click(".tab[data-view=overview]"); await pg.wait_for_timeout(80)
        check("guide: counts what's done", "3 of 4 done" in await pg.locator(".guide").inner_text(), await pg.locator(".guide").inner_text())
        await pg.click(".guide [data-open=nw]"); await pg.wait_for_timeout(150)
        check("campaign: the server's account is one click, as text", await pg.locator("[data-acc-share]").inner_text() == "Connect @<i>me</i>" and await pg.locator("#dForm [data-setup=instagram]").count() == 0)
        await pg.evaluate("window.__MSGS__ = []"); await pg.click("[data-acc-share]"); sent = await tools("dmShare"); check("campaign: asks Swift for that account", len(sent) == 1 and sent[0]["account"] == IG and sent[0]["url"] == "https://my-dm.up.railway.app", sent)
        await pg.evaluate("id => { ledgerSocial({type: 'status', accounts: {instagram: {linked: true, list: [{id, name: 'me'}]}}}); ledgerSocial({type: 'linked', platform: 'instagram', account: 'instagram:' + id, name: 'me'}); }", IG); await pg.wait_for_timeout(120)
        check("campaign: it now feeds that campaign", (await S(pg))["campaigns"][0]["accounts"] == ["instagram:" + IG])
        await pg.keyboard.press("Escape"); await pg.click(".tab[data-view=overview]"); await pg.wait_for_timeout(100); check("guide: gone once it's all done", await pg.locator(".guide").count() == 0)
        await pg.evaluate("window.__MSGS__ = []; ledgerSocial({type: 'error', platform: 'instagram', message: 'Signed out', relink: true})"); await pg.click(".tab[data-view=settings]"); await pg.wait_for_timeout(120); t = await pg.locator("#page").inner_text()
        check("settings: no folders or developer rows", "Auto-DM folder" not in t and "Campaign folders" not in t and "my-dm.up.railway.app" in t and "Through your auto-DM server" in t, t[:1500])
        await pg.click("[data-link=instagram]"); check("settings: Connect again renews it from the server", len(await tools("dmShare")) == 1)
        await pg.click("[data-dm-unpair]"); await pg.click("[data-dm-unpair]"); await pg.wait_for_timeout(80); check("settings: disconnecting forgets the server", len(await tools("dmUnpair")) == 1 and (await S(pg))["settings"]["dmUrl"] == "")
        check("no errors for someone new", not errs, errs); await ctx.close()
        ctx, pg, errs = await new_page(b, {"campaigns": [{"id": "k", "name": "K"}], "settings": {"dmDir": "~/instagram-auto-dm", "dmSource": "deployed", "dmUrl": "https://dm.example.com/dashboard", "dmAutoStart": False, "editorRoot": "~/ed"}})
        await pg.evaluate("ledgerTool({kind: 'dmLedger', accounts: [{ig_id: '17841400000000001', username: 'clips', health: {}, posts: []}], setup: 'done', shares: false}); ledgerTool({kind: 'editorCheck', claude: '', running: []})"); await pg.wait_for_timeout(80)
        check("existing: no setup guide", await pg.locator(".guide").count() == 0); await pg.click(".tab[data-view=studio]"); check("…and the chat with Claude stays", await pg.locator("#bEditing").is_visible()); await pg.click(".tab[data-view=overview]")
        await pg.click(".tab[data-view=settings]"); await pg.wait_for_timeout(100); t = await pg.locator("#page").inner_text(); check("existing: the folder settings are still there", "Auto-DM folder" in t and "Campaign folders" in t and "Deployed server" in t)
        await pg.evaluate("openDrawer('k')"); await pg.wait_for_timeout(100); check("existing: a server that doesn't share changes nothing in a campaign", await pg.locator("[data-acc-share]").count() == 0)
        check("no errors for an existing ledger", not errs, errs); await ctx.close()
        await b.close()

    bad = [r for r in results if not r[0]]
    print(f"\n{len(results) - len(bad)}/{len(results)} passed")
    for r in bad: print("FAILED:", r[1], r[2])

asyncio.run(main())
