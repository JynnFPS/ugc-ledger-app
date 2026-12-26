# Late paydays, what's due next, fixing a payment, forms that keep what you typed. Run: python3 tests/paytest.py
import asyncio, datetime, json, pathlib
exec(pathlib.Path(__file__).with_name("deeptest.py").read_text().split("async def main():")[0])
T = datetime.date.today()
def day(n): return (T + datetime.timedelta(days=n)).isoformat()
wd = lambda n: (T + datetime.timedelta(days=n)).strftime("%A")
def post(i, c, ago, v=1000): return {"id": i, "campaignId": c, "title": f"Video {i}", "platform": "TikTok", "postedOn": day(-ago), "views": v, "history": [{"d": day(-ago), "v": v}]}
def ca(i, name, **k): return {"id": i, "name": name, "status": "active", "base": 100, "accounts": [], "platforms": ["TikTok"], "handles": {}, "createdAt": day(-200), **k}
DATA = {"version": 2, "campaigns": [ca("a", "Ahab", payEvery="weekly", payDay=wd(-5)), ca("b", "Glow", payEvery="weekly", payDay=wd(1), createdAt=day(-3)), ca("c", "Kelp", payEvery="weekly", payDay=wd(1), createdAt=day(-3)), ca("d", "Lumo & a very long brand name that goes on", postsPerDay=1)],
        "posts": [post("a1", "a", 8), post("a2", "a", 9), post("a3", "a", 2), post("b1", "b", 2), post("c1", "c", 3), post("d1", "d", 4)], "payments": [], "settings": {"editorRoot": "/ed", "goal": 500},
        "studio": [{"id": "vv1", "campaignId": "d", "title": "Due now", "raw": "/ed/a.mov", "out": "/ed/a_v1.mp4", "made": day(0), "secs": 20, "ok": True, "when": int((datetime.datetime.now().timestamp() - 60) * 1000)}]}

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx, pg, errs = await new_page(b, DATA); pg.set_default_timeout(6000); ev = pg.evaluate; txt = lambda sel: pg.locator(sel).inner_text()
        go_ = lambda v: ev("v => goTo(v)", v)
        # late
        l = await ev("(() => { const l = lateOf(camp('a')); return [l.amount, l.since, l.days]; })()"); check("late: earned by that payday only, not what came after", l == [200, day(-5), 5], l)
        check("not late: the first payday hasn't come", await ev("[lateOf(camp('b')), lateOf(camp('d'))]") == [None, None])
        await go_("overview"); t = await txt(".move"); check("Home puts it first, with both ways to chase it", "$200 is late" in t and "5 days ago" in t and await pg.locator(".move [data-act=newPayment][data-cid=a]").count() >= 1 and await pg.locator(".move [data-act=statement]").count() == 1, t)
        t = await txt(".hm-foot"); check("Home: what's late, then the whole next payday", "Late" in t and "$200" in t and "Next $200 tomorrow" in t, t)
        d = await ev("(() => { const p = payStatus(); return [p.due.sum, p.due.who, p.due.d]; })()"); check("two brands on one day are added up", d == [200, "2 brands", day(1)], d)
        await ev("barSend()"); check("the menu bar says it first", "Ahab: $200 is late" == (await ev("window.__MSGS__.filter(m => m.bar).pop().bar.todo[0]")))
        await go_("earnings"); t = await txt("#page"); check("Earnings agrees", "$200 late" in t and f"$200 due" in t and "5 days, since" in t and "Ahab" in await txt(".owes tbody tr >> nth=0"), t[:500])
        await go_("campaigns"); check("so does its card", "$200 late" in await txt(".crow[data-id=a]")); await go_("plan"); await ev("(d => { calMonth = d.slice(0, 7); calDay = d; plan(); })('%s')" % day(-5)); check("and the calendar", "$200 late" in await txt(".cal-g") and "Ahab, late" in await txt("#dayPanel"))
        PAID = "(([on, amt, post]) => { const was = S.posts; if (post) S.posts = [...was, {id: 'z', campaignId: 'a', title: 'x', platform: 'TikTok', postedOn: post, views: 9, history: [{d: post, v: 9}]}]; S.payments = [{id: 'x', campaignId: 'a', amount: amt, date: on, note: ''}]; const l = lateOf(camp('a')); S.payments = []; S.posts = was; return l && [l.amount, l.days]; })"
        paid = lambda *a: ev(PAID, list(a))
        check("paid on the day: that week's new earnings aren't late", await paid(day(-5), 150, None) is None)
        check("part paid for older videos: the rest is late", await paid(day(-5), 50, day(-13)) == [50, 5], await paid(day(-5), 50, day(-13)))
        check("paid last time, missed this time: late since this one", await paid(day(-12), 100, day(-20)) == [200, 5], await paid(day(-12), 100, day(-20)))
        check("two missed paydays: late since the first", await ev("(d => { S.posts.push({id: 'a9', campaignId: 'a', title: 'x', platform: 'TikTok', postedOn: d, views: 9, history: [{d, v: 9}]}); const l = lateOf(camp('a')); S.posts.pop(); return [l.amount, l.days]; })('%s')" % day(-13)) == [300, 12])
        check("an ended campaign that still owes you isn't forgotten", await ev("(() => { camp('a').status = 'ended'; const n = nextMove().first; camp('a').status = 'active'; return n.k + n.who; })()") == "lateAhab")
        check("other schedules don't break it", await ev("['biweekly','twice','monthly','video','end','other',''].map(k => { try { lateOf({...camp('a'), payEvery: k, payDay: k === 'monthly' ? '31' : 'Friday'}); return 1; } catch (e) { return String(e); } }).every(x => x === 1)"))
        # logging and fixing a payment
        await go_("earnings"); await pg.click(".owes [data-act=newPayment][data-cid=a]"); check("says what they owe", "Pays everything" in await txt("#mh-amount")); await pg.fill("[name=amount]", "19000"); check("too much is said before you save", "$18,700 more than they owe" in await txt("#mh-amount"), await txt("#mh-amount"))
        await pg.keyboard.press("Enter"); check("…and after, with Undo", "$18,700 more" in await txt("#toast") and "$18,700 ahead" in await txt(".owes")); await pg.click("#toastUndo"); check("Undo takes it back", await ev("S.payments.length") == 0)
        await pg.click(".owes [data-act=newPayment][data-cid=a]"); await pg.fill("[name=amount]", "200"); await pg.click("#mOk"); check("the late part paid, it's not late", await ev("lateOf(camp('a'))") is None and "$100 still owed" in await txt("#toast"))
        await pg.click("[data-change-pay]"); check("a payment opens to change it", await pg.input_value("[name=amount]") == "200" and "$100 still owed" in await txt("#mh-amount"), await txt("#mh-amount")); i = await ev("S.payments[0].id"); await pg.fill("[name=amount]", "250"); await pg.click("#mOk"); check("changed in place", await ev("S.payments.map(p => [p.id, p.amount])") == [[i, 250]]); await pg.click("#toastUndo"); check("…and undone", await ev("S.payments[0].amount") == 200)
        await ev("newEarning('a')"); await pg.fill("[name=amount]", "12.5"); await pg.click("#mOk"); await pg.click("[data-change-earn]"); await pg.fill("[name=amount]", "15"); await pg.click("#mOk"); check("other earnings too", await ev("S.earnings.map(x => x.amount)") == [15])
        # payments in search
        pay = lambda q: ev("q => ckPay(q).map(x => x.t)", q)
        for q, w in (("500 ahab", "$500 from Ahab"), ("ahab 500", "$500 from Ahab"), ("500ahab", "$500 from Ahab"), ("500lumo", "$500 from Lumo & a very long brand name that goes on"), ("1.5k ahab", "$1,500 from Ahab"), ("ahab paid me 500", "$500 from Ahab"), ("$1,900.50 ahab", "$1,900.50 from Ahab")): r = await pay(q); check(f"search: {q}", r == [w], r)
        check("not payments", [await pay(q) for q in ("day 12", "ahab", "ahab 5 6", "0 ahab", "-5 ahab", "12")][:5] == [[]] * 5); check("a name with a number still finds the campaign first", await ev("(() => { camp('c').name = 'Kelp 5'; const r = ckFind('kelp 5')[0]; camp('c').name = 'Kelp'; return r.g; })()") == "Campaigns")
        check("invoice and a name", await ev("ckFind('invoice kelp').some(x => x.t === 'Payout statement for Kelp')"))
        # posted, not synced in yet
        await ev("camp('d').accounts = ['tiktok:1']; S.studio[0].posted = today(); S.studio[0].when = 0; commit()"); await go_("overview"); check("posted counts before it syncs: Home", "more video" not in await txt("#page")); await go_("plan"); await ev("calDay = today(); calMonth = ''; plan()"); check("…and Calendar", "still needs" not in await txt("#dayPanel"), await txt("#dayPanel"))
        # forms keep what you typed
        await ev("newCampaign()"); await pg.fill("#ncForm [data-k=name]", "Half done"); keep = lambda: ev("document.querySelector('#ncForm [data-k=name]')?.value")
        for c in ("newPayment", "newPost", "settings", "newCampaign", "go:plan", "find", "importJSON", "studioAdd"): await ev("c => ledgerCommand(c)", c); check(f"{c} doesn't throw it away", await keep() == "Half done")
        await pg.mouse.click(4, 300); check("nor a click beside it", await keep() == "Half done" and "still open" in await txt("#toast")); await pg.keyboard.press("Escape"); check("Esc asks first", await ev("formOpen()") and "Esc again" in await txt("#toast")); await pg.keyboard.press("Escape"); check("…and then closes", not await ev("formOpen()"))
        await ev("newCampaign()"); await pg.keyboard.press("Escape"); check("an untouched form just closes", not await ev("formOpen()")); await ev("logPayment()"); await ev("ledgerCommand('go:earnings')"); check("…and doesn't stop you leaving", await ev("view") == "earnings" and not await ev("formOpen()"))
        await ev("S.studio.push({...S.studio[0], id: 'vv2', posted: '', ok: false}); openReview('vv2')"); v = await ev("view"); await ev("ledgerCommand('newCampaign'); ledgerCommand('settings')"); check("nothing opens over a review", not await ev("formOpen()") and await ev("view") == v and await ev("rv.on")); await ev("closeReview()"); check("focus isn't lost after a review", await ev("document.activeElement !== document.body"))
        # names and focus
        await ev("logPayment()"); check("fields have names, the pop-up is a dialog", await pg.get_by_label("Amount").count() == 1 and await pg.get_by_role("dialog", name="Log a payment").count() == 1); await pg.focus("#mOk"); await pg.keyboard.press("Tab"); check("Tab stays inside", await ev("document.getElementById('modal').contains(document.activeElement)")); await ev("closeModal()")
        await ev("goTo('posts'); openPage('a1')"); check("a video's page starts on Back", await ev("'back' in document.activeElement.dataset")); await pg.keyboard.press("Enter"); check("Back lands on the row you came from", await ev("document.activeElement.dataset.vpage") == "a1")
        # long names
        for w in (980, 1180, 1320, 1600):
            await pg.set_viewport_size({"width": w, "height": 760}); await pg.wait_for_timeout(100); await go_("posts"); check(f"names stay in their column at {w}", await ev("[...document.querySelectorAll('.prow .camp')].every(x => x.getBoundingClientRect().right <= x.parentElement.getBoundingClientRect().right + 1)"))
            await go_("studio"); check(f"Studio's names fit at {w}", await ev("[...document.querySelectorAll('.td-h')].every(x => x.scrollWidth <= x.clientWidth + 1 && x.offsetHeight < 30)"))
        n = await ev("S.payments.length"); await ev("logPayment({campaignId: 'b', amount: 5}); window.__F = document.querySelector('#mForm'); closeModal()"); await pg.wait_for_timeout(350)
        check("a closed form can't be reached or take the cursor", not await ev("document.querySelector('#modal').contains(document.activeElement) || document.querySelector('#mOk').checkVisibility({visibilityProperty: true})"))
        await ev("window.__F.requestSubmit()"); check("…or save anything", await ev("S.payments.length") == n)
        # base pay and the other kinds, month by month
        await ev("""closeModal(); (() => { const d = (n, k) => addMonths(curMonth(), -n) + '-' + k, H = (...h) => h.map(([d, v]) => ({d, v})), C = (o) => ({status: 'active', tiers: [], ...o}), P = (id, c, on, h) => ({id, campaignId: c, title: id, platform: 'Instagram', postedOn: on, views: h[h.length - 1].v, history: h});
          S = normalize({version: 2, campaigns: [C({id: 'q', name: 'Flatly', base: 30, minViews: 1000, tiers: [{v: 10000, b: 50}], postsPerDay: 2, maxVideos: 40}), C({id: 'r', name: 'Permille', cpm: 2, cap: 25, flat: 100, earnedOn: d(1, '05')})],
            posts: [P('p1', 'q', d(1, '02'), H([d(1, '03'), 5000], [d(0, '01'), 12000])), P('p2', 'q', d(1, '04'), H([d(1, '05'), 900])), P('p3', 'r', d(1, '06'), H([d(1, '07'), 8000])), P('p4', 'r', d(1, '08'), H([d(1, '09'), 50000]))], payments: [{id: 'y', campaignId: 'q', amount: 30, date: d(0, '01')}], settings: {}}); eligCache = null; goTo('earnings'); })()"""); await pg.wait_for_timeout(100)
        M = await ev("[monthPay(addMonths(curMonth(), -1)), monthPay(curMonth())]"); check("each month splits into base, bonuses, views and fees", [round(M[0][k], 2) for k in ("base", "bonus", "cpm", "other")] == [30, 0, 41, 100] and [round(M[1][k], 2) for k in ("base", "bonus", "cpm", "other")] == [0, 50, 0, 0], M)
        check("…which add up to what was earned", all(abs(sum(m[k] for k in ("base", "bonus", "cpm", "other")) - m["earned"]) < .01 for m in M), M)
        t = await txt("#page"); check("a full month of base stops at the paid videos", "$1,200" in t and "Flatly, 40 videos" in t, t[:900]); T = await txt(".months"); check("the table has a column for each kind, and a total", all(x in T for x in ("Base pay", "Bonuses", "Per 1,000 views", "Fees and other", "All 2 months", "$221")), T)
        check("the chart stacks them", await pg.locator("#chart .bar").count() == 4 and await ev("document.querySelector('.main').scrollWidth <= document.querySelector('.main').clientWidth + 1")); await pg.locator("#chart .hit").nth(4).hover(); g = await txt("#chart .gtip"); check("pointing at a month reads it out", all(x in g for x in ("Base pay", "Earned", "$171")), g); await pg.set_viewport_size({"width": 980, "height": 620}); check("nothing is cut off in the smallest window", await ev("[...document.querySelectorAll('#page .tbl-wrap')].every((x) => x.scrollWidth <= x.clientWidth + 1)"))
        await ev("S.posts = []; S.payments = []; S.campaigns = []; eligCache = null; goTo('earnings')"); check("nothing earned: no empty strip", await pg.locator(".stats").count() == 1 and "What you make" not in await txt("#page"))
        check("no page errors", not errs, errs); await b.close()
    bad = [r for r in results if not r[0]]; print(f"\n{len(results) - len(bad)}/{len(results)} passed")
asyncio.run(main())
