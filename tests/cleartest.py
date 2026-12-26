# Taking videos out of Studio and putting them back. Run: python3 tests/cleartest.py [folder for pictures]
import asyncio, datetime, json, pathlib, sys
exec(pathlib.Path(__file__).with_name("deeptest.py").read_text().split("async def main():")[0])
SHOTS = sys.argv[1] if len(sys.argv) > 1 else ""
def day(n): return (datetime.date.today() + datetime.timedelta(days=n)).isoformat()
def vid(i, **k): return {"id": i, "campaignId": "c1", "title": k.pop("title", i), "raw": f"/ed/raw/{i}.mov", "out": f"/ed/done/{i}.mp4", "made": day(-1), "secs": 11, "caption": "cap", **k}
soon = int((datetime.datetime.now() + datetime.timedelta(days=1)).timestamp() * 1000)
DATA = {"version": 2, "campaigns": [{"id": "c1", "name": "Study app", "status": "active", "base": 20, "postsPerDay": 1, "platforms": ["Instagram"]}], "posts": [],
        "studio": [vid("raw1", out="", title="Desk take one"), vid("raw2", out="", title="Desk take two"), vid("chk1", title="A long hook title that runs over more than one line of the card"), vid("chk2", title="Second <i>to check</i>"), vid("rdy", ok=True, title="Ready one"), vid("sch", ok=True, title="Scheduled one", when=soon, auto=True, jid="jobaaaa", job={"status": "queued"}), vid("old", posted=day(-2), title="Posted one")],
        "studioOut": [vid("long", off=day(-40)), vid("late", off=day(-3), title="Removed before")], "editing": {"vid:late": {"session": "", "log": [{"who": "me", "t": "hi"}]}},
        "settings": {"editorRoot": "~/ed"}}
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx, pg, errs = await new_page(b, DATA, w=1440, h=1000)
        ids = lambda k="studio": pg.evaluate("k => S[k].map(x => x.id).sort()", k)
        async def tell(e): await pg.evaluate("e => ledgerTool(e)", e); await pg.wait_for_timeout(60)
        async def shot(n):
            if SHOTS: await pg.wait_for_timeout(250); await pg.screenshot(path=f"{SHOTS}/{n}.png")
        ops = lambda op: pg.evaluate("op => window.__MSGS__.filter(m => m.tool && m.tool.op === op).map(m => m.tool)", op)
        check("removed videos are kept 30 days", await ids("studioOut") == ["late"]); check("…with what the editor said", await pg.evaluate("!!S.editing['vid:late']"))
        await tell({"kind": "editorCheck", "claude": "/x", "skill": True, "root": True}); await pg.click(".tab[data-view=studio]"); await shot("studio")
        check("a scheduled one has no remove button", await pg.locator(".st-card[data-vid=sch] .st-x").count() == 0 and await pg.locator(".st-x").count() == 5)
        await pg.click(".st-card[data-vid=rdy] .st-x"); check("the x takes it out", "rdy" not in await ids() and "rdy" in await ids("studioOut")); check("…without opening it", not await pg.locator("#vd").count())
        await pg.evaluate("S.studio.push({...S.studio[0], id: 'mid'})"); await pg.click("#toastUndo"); check("Undo brings it back, and keeps what came since", "rdy" in await ids() and "mid" in await ids() and await ids("studioOut") == ["late"]); await pg.evaluate("S.studio = S.studio.filter(x => x.id !== 'mid'); render()")
        # an edit that's running, with one waiting behind it
        await pg.evaluate("queueEdit(byId(S.studio, 'raw1')); queueEdit(byId(S.studio, 'raw2'))"); await pg.wait_for_timeout(60)
        check("the first edit runs, the second waits", await pg.evaluate("tool.running.has('vid:raw1') && vids.queue.join() === 'raw2'"))
        await pg.click(".st-card[data-vid=raw1] .st-x"); check("removing it stops the edit", [x["cid"] for x in await ops("stopEdit")] == ["vid:raw1"])
        await tell({"kind": "edit", "cid": "vid:raw1", "type": "exit", "stopped": True, "code": 15}); check("…and the next one starts", await pg.evaluate("!tool.running.has('vid:raw1') && tool.running.has('vid:raw2')"))
        await pg.click(".st-card[data-vid=raw2] .st-x"); await tell({"kind": "edit", "cid": "vid:raw2", "type": "exit", "stopped": True, "code": 15}); await pg.click("#toastUndo"); check("put back, it can be edited again", await pg.evaluate("stageOf(byId(S.studio,'raw2')) === 'edit' && !vidBusy(byId(S.studio,'raw2'))"))
        # several at once
        await pg.click("[data-act=clearOut] >> nth=0"); check("the list leaves out scheduled and posted ones", await pg.locator("[data-cl]").count() == 4 and "Scheduled one" not in await pg.locator("#modal").inner_text()); check("titles stay plain text", await pg.locator("#modal .cl i").count() == 0); check("nothing ticked: nothing to press", await pg.locator("#clGo").is_disabled())
        await pg.check("[data-cl=chk1]"); await pg.check("[data-cl=raw2]"); check("it counts", await pg.locator("#clGo").inner_text() == "Remove 2 videos"); await shot("clear")
        await pg.click("#clGo"); check("only those go", await ids() == ["chk2", "old", "rdy", "sch"], await ids())
        await pg.click(".cl-more button"); await pg.click("[data-clback=late]"); check("an older one can be put back", "late" in await ids() and await pg.locator("#modal").is_visible()); await pg.click("#clAll"); check("select all", await pg.locator("[data-cl]:checked").count() == await pg.locator("[data-cl]").count()); await pg.click("#clClose"); check("closing removes nothing", "late" in await ids())
        await pg.evaluate("openReview('chk2')"); await shot("review"); await pg.click("[data-rv=drop]"); check("Remove while reviewing goes to the next one", "chk2" not in await ids() and await pg.evaluate("rv.on && rvV().id === 'late'")); await pg.click("[data-rv=drop]"); check("…and ends after the last", "That's all of them" in await pg.locator("#rev").inner_text()); await pg.click("[data-rv=close]")
        await pg.click("[data-vopen=rdy]"); await pg.click("[data-vdo=remove]"); check("Remove in the video's own page", "rdy" not in await ids() and not await pg.locator("#vd").is_visible())
        await pg.wait_for_timeout(700); saved = await pg.evaluate("window.__MSGS__.filter(m => m.save).length"); check("it's saved", saved > 0); check("saved data reads back the same", await pg.evaluate("(() => { const n = normalize(JSON.parse(JSON.stringify(S))); return n.studioOut.length === S.studioOut.length && n.studio.length === S.studio.length; })()"))
        await pg.set_viewport_size({"width": 760, "height": 900}); await shot("narrow")
        check("no page errors", not errs, errs); await b.close()
    bad = [r for r in results if not r[0]]; print(f"\n{len(results) - len(bad)}/{len(results)} passed")
asyncio.run(main())
