import asyncio, os, pathlib
from playwright.async_api import async_playwright
SHOTS = pathlib.Path(__file__).resolve().parent / "shots"
SHOTS.mkdir(exist_ok=True)

# Some pages live inside another one now: All videos in Videos, the chats in Studio.
INSIDE = {"posts": ("analytics", "[data-tabs] [data-go=posts]"), "editing": ("studio", "#bEditing")}
async def go(pg, v):
    home, inner = INSIDE.get(v, (v, ""))
    if await pg.locator("#edBack").is_visible(): await pg.click("#edBack")
    await pg.click(f".tab[data-view={home}]")
    if inner and await pg.evaluate("view") != v: await pg.click(inner)
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(**({"executable_path": os.environ["CHROME"]} if os.environ.get("CHROME") else {}))
        for w,h in [(1320,860),(980,620)]:
            for theme in ["light","dark"]:
                ctx = await b.new_context(viewport={"width":w,"height":h}); pg = await ctx.new_page()
                errs=[]; pg.on("pageerror", lambda e: errs.append(str(e)))
                await pg.goto((pathlib.Path(__file__).resolve().parent.parent / "app/index.html").as_uri())
                await pg.evaluate("sample()")
                # stress: long name, big numbers
                await pg.evaluate("""S.campaigns.push({id:'long',name:'Extremely long campaign name for a big brand partnership test run',brand:'A brand with a very long name indeed',source:'Direct',type:'flat',flat:125000,status:'submitted',earnedOn:today(),due:today(),createdAt:today()}); commit();""")
                await pg.evaluate(f"setTheme('{theme}')")
                await pg.evaluate("document.getElementById('toast').classList.remove('show')")
                tag=f"{w}-{theme}"
                for v in ["overview","campaigns","posts","earnings","settings"]:
                    await go(pg, v); await pg.wait_for_timeout(250)
                    await pg.screenshot(path=f"{SHOTS}/{tag}-{v}.png")
                    if v in ("overview","earnings") and w==1320 and theme=="light":
                        await pg.screenshot(path=f"{SHOTS}/{tag}-{v}-full.png", full_page=False)
                        await pg.evaluate("document.getElementById('main').scrollTop=2000"); await pg.wait_for_timeout(100)
                        await pg.screenshot(path=f"{SHOTS}/{tag}-{v}-bottom.png")
                await pg.click(".tab[data-view=campaigns]"); await pg.wait_for_timeout(200)
                for cid_sel,name in [(".col[data-status=live] .ccard >> nth=0","hybrid"),(".ccard[data-id=long]","long")]:
                    await pg.click(cid_sel); await pg.wait_for_timeout(500)
                    await pg.screenshot(path=f"{SHOTS}/{tag}-drawer-{name}.png")
                    await pg.evaluate("document.getElementById('drawer').scrollTop=2000"); await pg.wait_for_timeout(100)
                    await pg.screenshot(path=f"{SHOTS}/{tag}-drawer-{name}-bottom.png")
                    await pg.keyboard.press("Escape"); await pg.wait_for_timeout(450)
                await pg.evaluate("newCampaign()"); await pg.wait_for_timeout(350)
                await pg.select_option("#mForm [name=type]","hybrid")
                await pg.screenshot(path=f"{SHOTS}/{tag}-modal-campaign.png")
                await pg.keyboard.press("Escape"); await pg.wait_for_timeout(250)
                await pg.evaluate("postForm()"); await pg.wait_for_timeout(350)
                await pg.screenshot(path=f"{SHOTS}/{tag}-modal-post.png")
                print(tag, "errors:", errs)
                await ctx.close()
        await b.close()
asyncio.run(main())
