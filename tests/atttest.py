# Files that go along with what you tell Claude. Run: python3 tests/atttest.py
import asyncio, json, pathlib
exec(pathlib.Path(__file__).with_name("deeptest.py").read_text().split("async def main():")[0].replace('resolve().parent.parent', 'resolve().parent.parent'))
OUT = "/ed/Ahab/finished/2026-12-20/a.mp4"
DATA = {"version": 2, "campaigns": [{"id": "c1", "name": "Ahab", "status": "active", "folder": "Ahab", "platforms": ["TikTok"]}], "posts": [], "settings": {"editorRoot": "/ed"},
        "studio": [{"id": "rawraw", "campaignId": "c1", "title": "Raw one", "raw": "/ed/Ahab/raw/r.mov", "made": "2026-12-20"}, {"id": "donedo", "campaignId": "c1", "title": "Done one", "raw": "/ed/Ahab/raw/r.mov", "out": OUT, "made": "2026-12-20"}]}
P = "data:image/jpeg;base64,/9j/4AAQ"
F = lambda n, k="picture", t=P: {"path": f"/ed/.studio-files/d/{n}", "name": n, "kind": k, "thumb": t}

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx, pg, errs = await new_page(b, DATA, w=1280)
        ops = lambda op: pg.evaluate("op => window.__MSGS__.filter(m => m.tool && m.tool.op === op).map(m => m.tool)", op)
        async def tell(e): await pg.evaluate("e => ledgerTool(e)", e); await pg.wait_for_timeout(50)
        J = pg.evaluate; txt = lambda s: pg.locator(s).inner_text()
        async def drop(sel, kind="drop"): await J("""([s, k]) => { const d = new DataTransfer(); d.items.add(new File(['hello'], 'shot <b>.png', {type: 'image/png'})); const el = document.querySelector(s); el.dispatchEvent(k === 'paste' ? new ClipboardEvent('paste', {clipboardData: d, bubbles: true, cancelable: true}) : new DragEvent('drop', {dataTransfer: d, bubbles: true, cancelable: true})); }""", [sel, kind]); await pg.wait_for_timeout(80)
        await tell({"kind": "editorCheck", "claude": "/x", "skill": True, "root": True}); await pg.click(".tab[data-view=studio]")
        # the upload window
        await tell({"kind": "studioFiles", "files": [{"token": "T1", "name": "clip.mov"}]}); await pg.click("#modal [data-attadd]"); a = (await ops("attAdd"))[-1]; check("upload window: opens the picker", a["pick"] and a["key"] == "add" and a["root"] == "/ed", a)
        n = len(await ops("studioAdd")); await pg.click("#mOk"); check("it waits for files still being added", len(await ops("studioAdd")) == n)
        await tell({"kind": "att", "key": "add", "files": [F("ref <i>.png"), F("song.mp3", "sound", ""), {"path": "evil", "name": "x"}, F("t.png", "zzz", "javascript:1")]}); t = await txt("#modal .att-l"); check("they're listed, as plain text", "ref <i>.png" in t and "song.mp3" in t and await pg.locator(".att-f").count() == 3 and await pg.locator(".att-f img").count() == 1, t)
        await pg.click("#modal [data-attx='2']"); check("one can be taken off", await pg.locator(".att-f").count() == 2); await pg.fill("#modal textarea", "Make it like this"); await pg.click("#mOk"); a = (await ops("studioAdd"))[-1]
        await tell({"kind": "studio", "id": a["id"], "type": "added", "path": "/ed/Ahab/raw/clip.mov"}); q = (await ops("edit"))[-1]; check("Claude gets them with the notes", "Make it like this" in q["prompt"] and "/ed/.studio-files/d/ref <i>.png (picture)" in q["prompt"] and "song.mp3 (sound)" in q["prompt"], q["prompt"])
        v = next(x for x in (await S(pg))["studio"] if x["id"] == a["id"]); check("kept with the video", len(v["files"]) == 2); r = await J("v => normalize({campaigns: [{id: 'c1', name: 'x'}], studio: [{...v, files: [...v.files, {path: 'no'}, 5]}]}).studio[0].files.length", v); check("…after a restart too, bad ones dropped", r == 2, r)
        await tell({"kind": "edit", "cid": q["cid"], "type": "exit", "code": 143, "stopped": True})
        # a video's page: paste and drop
        await J("openVideo('rawraw')"); await drop("#vd [data-vk=note]", "paste"); a = (await ops("attAdd"))[-1]; check("paste a picture into the notes", a["name"] == "shot <b>.png" and a["data"] == "aGVsbG8=" and a["key"] == "note:rawraw", a)
        await tell({"kind": "att", "key": "note:rawraw", "files": [F("a.png")]}); await drop("#vd [data-vk=note]"); check("drop works too", len(await ops("attAdd")) == 3); await tell({"kind": "att", "key": "note:rawraw", "files": [], "error": "Couldn't add b.png."}); check("a problem is said", "Couldn't add b.png" in await txt("#toastMsg"))
        await J("""() => { const d = new DataTransfer(); d.items.add(new File(['x'], 'image.png', {type: 'image/png'})); d.setData('text/plain', 'words'); document.querySelector('#vd [data-vk=note]').dispatchEvent(new ClipboardEvent('paste', {clipboardData: d, bubbles: true, cancelable: true})); }"""); await pg.wait_for_timeout(60); check("copied words stay words", len(await ops("attAdd")) == 3)
        box = await pg.locator("#vd .att").bounding_box(); await tell({"kind": "studioFiles", "files": [{"token": "V1", "name": "extra.mov"}, {"token": "V2", "name": "p.png"}], "x": box["x"] + 20, "y": box["y"] + 20}); a = (await ops("attAdd"))[-1]; check("a clip dropped on the box goes with the notes, not in as a new video", a.get("tokens") == ["V1", "V2"] and a["key"] == "note:rawraw" and await pg.locator("#vd").count() == 1, a)
        await tell({"kind": "att", "key": "note:rawraw", "files": [F("extra.mov", "video")]}); await pg.click("#vd [data-vdo=edit]"); q = (await ops("edit"))[-1]; check("the edit gets both", "a.png (picture)" in q["prompt"] and "extra.mov (video)" in q["prompt"]); await tell({"kind": "edit", "cid": "vid:rawraw", "type": "exit", "code": 143, "stopped": True})
        # asking for a change
        await J("openVideo('donedo')"); await J("changeBox(byId(S.studio, 'donedo'))"); await tell({"kind": "att", "key": "ask:donedo", "files": [F("logo.png")]}); await pg.fill("#modal textarea", "Put this logo at the end"); await pg.click("#mOk"); q = (await ops("edit"))[-1]; check("ask for a change", "Put this logo at the end\n\nFiles I attached" in q["prompt"] and "logo.png" in q["prompt"], q["prompt"])
        L = (await S(pg))["editing"]["vid:donedo"]["log"]; check("the chat shows their names, not the path", "Attached: logo.png" in L[-1]["t"] and ".studio-files" not in L[-1]["t"], L[-1]); await tell({"kind": "edit", "cid": "vid:donedo", "type": "exit", "code": 143, "stopped": True}); check("sent once", await J("attOf('ask:donedo').length") == 0)
        # review
        await J("closeModal(); openReview('donedo'); RV.fix()"); await tell({"kind": "att", "key": "ask:donedo", "files": [F("r.png")]}); await pg.fill("#rvFix", "Match this"); await pg.click("[data-rv=send]"); q = (await ops("edit"))[-1]; check("review", "Match this" in q["prompt"] and "r.png" in q["prompt"]); await tell({"kind": "edit", "cid": "vid:donedo", "type": "exit", "code": 143, "stopped": True}); await J("closeReview()")
        # the editor
        G = "data:image/gif;base64,R0lGODlhAQABAAAAACwAAAAAAQABAAA="; T = {"version": 1, "sources": {"raw": {"path": "/r"}}, "shots": [{"id": "s0", "name": "Hook", "src": "raw", "in": 0, "frames": 90, "speed": 1, "x": 0, "y": 0, "zoom": 1, "sound": 0}], "texts": [], "music": None, "voice": "", "loudness": None}
        await J("openEditor('donedo')"); await tell({"kind": "timeline", "id": "donedo", "type": "open", "t": T, "draft": False, "fixed": [], "sources": {"raw": {"video": G, "strip": G, "thumbs": 5, "every": .5, "secs": 30, "loud": []}}}); await drop("#teAsk"); await tell({"kind": "att", "key": "ask:donedo", "files": [F("cat.png")]}); await pg.fill("#teAsk", "Show this at 1 second"); await pg.keyboard.press("Enter"); q = (await ops("edit"))[-1]
        check("the editor: a request with a file goes to the full editor", "Show this at 1 second" in q["prompt"] and "cat.png" in q["prompt"] and len(await ops("ask")) == 0, q["prompt"]); await tell({"kind": "edit", "cid": "vid:donedo", "type": "exit", "code": 143, "stopped": True}); await J("closeEditor(true)")
        # the campaign chat
        await J("view = 'editing'; render()"); await tell({"kind": "att", "key": "chat:c1", "files": [F("moodboard.pdf", "file", "")]}); await pg.click("#edSend"); q = (await ops("edit"))[-1]; check("the chat, even with no words", q["cid"] == "c1" and "Here are some files" in q["prompt"] and "moodboard.pdf (file)" in q["prompt"], q["prompt"])
        check("no sideways scroll", await J("document.documentElement.scrollWidth <= innerWidth")); check("no page errors", not errs, errs); await b.close()
    bad = [r for r in results if not r[0]]; print(f"\n{len(results) - len(bad)}/{len(results)} passed")
asyncio.run(main())
