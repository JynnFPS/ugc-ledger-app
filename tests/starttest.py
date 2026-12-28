# The app opens with every kind of saved thing in it. Run: python3 tests/starttest.py
# (Other tests start nearly empty and add things later, which hides anything that breaks while data loads.)
import asyncio, json, pathlib
exec(pathlib.Path(__file__).with_name("deeptest.py").read_text().split("async def main():")[0])
D = "2026-12-20"; V = {"campaignId": "c1", "raw": "/ed/A/raw/r.mov", "out": "/ed/A/finished/a_v2.mp4", "made": D}
FULL = {"version": 2, "campaigns": [{"id": "c1", "name": "A", "status": "active", "folder": "A", "platforms": ["TikTok"], "handles": {"tiktok": "@a"}}],
        "posts": [{"id": "p1", "campaignId": "c1", "platform": "TikTok", "date": D, "views": 5, "caption": "x", "url": "https://a.b/c"}], "payments": [{"id": "y1", "campaignId": "c1", "amount": 5, "date": D}],
        "settings": {"editorRoot": "/ed"}, "editing": {"c1": {"log": [{"who": "me", "t": "hi"}]}, "vid:v1": {"log": [{"who": "me", "t": "hi"}]}},
        "trash": [{"id": "t1"}], "plans": [{"id": "n1", "date": D, "campaignId": "c1", "title": "x"}], "drafts": [{"id": "d1", "title": "x"}], "statements": [{"id": "s1"}],
        "studio": [{**V, "id": "v1", "title": "One", "note": "n", "hook": "h", "files": [{"path": "/ed/.studio-files/a b.png", "name": "a\n b.png", "kind": "picture", "thumb": "data:image/jpeg;base64,/9j/"}, {"path": "/ed/x.mp4", "name": "x.mp4", "kind": "video", "thumb": ""}],
                    "vers": [{"out": "/ed/A/finished/a.mp4", "at": D, "by": "Claude"}], "grade": {"score": 6, "verdict": "ok", "fixes": ["x"]}, "job": {"id": "j", "state": "queued"}}]}

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx, pg, errs = await new_page(b, FULL, w=1280)
        check("it opens", len(await pg.locator("main").inner_text()) > 40 and not errs, errs)
        f = (await S(pg))["studio"][0]["files"]; check("attached files come back", [x["name"] for x in f] == ["a b.png", "x.mp4"], f)
        for v in ["overview", "studio", "posts", "campaigns", "calendar", "earnings", "settings"]:
            if await pg.locator(f".tab[data-view={v}]").count(): await pg.click(f".tab[data-view={v}]"); await pg.wait_for_timeout(60); check(f"{v} opens", len((await pg.locator("main").inner_text()).strip()) > 10 and not errs, errs)
        # one thing at a time, so a break names itself
        for k in ["posts", "payments", "editing", "trash", "plans", "drafts", "statements", "studio"]:
            c2, p2, e2 = await new_page(b, {"version": 2, "campaigns": FULL["campaigns"], "settings": {}, k: FULL[k]}, w=1280); check(f"opens with {k}", len(await p2.locator("main").inner_text()) > 40 and not e2, e2); await c2.close()
        # if it ever can't load, it says so
        html = (pathlib.Path(__file__).resolve().parent.parent / "app/index.html").read_text().replace("function load() {", 'function load() { throw new Error("test <b>"); ', 1)
        c3 = await b.new_context(); p3 = await c3.new_page(); await p3.set_content(html); t = await p3.locator("main").inner_text(); check("a failed start says so, and that nothing changed", "nothing was changed" in t and "test <b>" in t, t[:200]); await b.close()
    bad = [r for r in results if not r[0]]; print(f"\n{len(results) - len(bad)}/{len(results)} passed")
asyncio.run(main())
