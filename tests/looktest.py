# How it looks, measured: text sizes, pale text, card edges, drop-down arrows, late money, button order. Run: python3 tests/looktest.py
import pathlib
exec(pathlib.Path(__file__).with_name("paytest.py").read_text().split("\nasync def main():")[0])
MEASURE = r"""() => { const P = document.getElementById('page'), sizes = {}, pale = [], edge = [];
  const rgb = (c) => { const m = c.match(/[\d.]+/g).map(Number); if (c.startsWith('color(')) return [m[0] * 255, m[1] * 255, m[2] * 255, m[3] ?? 1]; return [m[0], m[1], m[2], m[3] ?? 1]; };
  const L = (c) => { const f = (x) => { x /= 255; return x <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4; }; return .2126 * f(c[0]) + .7152 * f(c[1]) + .0722 * f(c[2]); };
  const over = (a, b) => [0, 1, 2].map((i) => a[i] * a[3] + b[i] * (1 - a[3]));
  const bgOf = (e) => { const st = []; for (; e; e = e.parentElement) { const s = getComputedStyle(e); if (s.backgroundImage !== 'none' && !e.matches('select, input')) return null; const c = rgb(s.backgroundColor); if (c[3]) st.push(c); if (c[3] === 1) break; } let b = [255, 255, 255]; for (const c of st.reverse()) b = over(c, b); return b; };
  const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n;
  while (n = w.nextNode()) { if (!n.textContent.trim()) continue; const e = n.parentElement, r = document.createRange(); r.selectNodeContents(n); const b = r.getBoundingClientRect(); if (!b.width || !b.height || e.closest('.cover, :disabled, option, script, style') || !e.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) continue;
    const s = getComputedStyle(e); (sizes[parseFloat(s.fontSize)] ??= []).push(n.textContent.trim().slice(0, 24)); const g = bgOf(e); if (!g) continue;
    let op = 1; for (let x = e; x; x = x.parentElement) op *= +getComputedStyle(x).opacity; const q = rgb(s.fill && e.namespaceURI.includes('svg') ? s.fill : s.color); q[3] *= op; const c = over(q, g), [x, y] = [L(c), L(g)].sort((a, b) => b - a), k = (x + .05) / (y + .05); if (k < 4.4) pale.push([+k.toFixed(2), n.textContent.trim().slice(0, 24), e.className || e.tagName]); }
  for (const c of P.querySelectorAll('.card, .stats, .kpis')) { if (c.closest('.cal, .st-board') || c.querySelector('.card') || c.matches('.st-card, .dp, .mix')) continue; const a = c.getBoundingClientRect(), w = document.createTreeWalker(c, NodeFilter.SHOW_TEXT); let m = 1e9, t = ''; while (n = w.nextNode()) { if (!n.textContent.trim() || n.parentElement.closest('svg')) continue; const r = document.createRange(); r.selectNodeContents(n); const b = r.getBoundingClientRect(); if (b.width && b.left - a.left < m) { m = b.left - a.left; t = n.textContent.trim().slice(0, 24); } }
    const im = c.querySelector('.cover'); if (im) m = Math.min(m, im.getBoundingClientRect().left - a.left); if (m < 1e9 && (m < 19 || m > 22.5)) edge.push([Math.round(m), t]); }
  return { sizes, pale, edge }; }"""

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx, pg, errs = await new_page(b, DATA); pg.set_default_timeout(6000); ev = pg.evaluate; seen = {}
        for th in ("light", "dark"):
            await ev("t => setTheme(t)", th)
            for v in ("overview", "studio", "analytics", "posts", "campaigns", "plan", "earnings", "recap", "kit", "settings"):
                await ev("v => goTo(v)", v); await pg.wait_for_timeout(330); m = await ev(MEASURE); seen.update({k: (v, x[0]) for k, x in m["sizes"].items()})
                check(f"{v}, {th}: no pale text", not m["pale"], m["pale"][:6]); 
                if th == "light": check(f"{v}: cards start at one edge", not m["edge"], m["edge"][:6])
        check("seven text sizes at most", len(seen) <= 7, seen)
        check("no floating light/dark button", await pg.locator("#themeBtn, .theme-btn").count() == 0)
        await ev("setTheme('light')"); await ev("ledgerCommand('find')"); await pg.wait_for_timeout(150); await pg.fill("#ckQ", "switch to dark"); await pg.wait_for_timeout(200); hit = await ev("(document.querySelector(\".ck [aria-selected=true]\") || {}).innerText"); await pg.keyboard.press("Enter"); await pg.wait_for_timeout(150); check("search still switches light and dark", await ev("document.documentElement.dataset.theme") == "dark", hit); await ev("setTheme('light')")
        await ev("logPayment()"); await pg.wait_for_timeout(400); m = await ev(MEASURE); check("a form has no pale text", not m["pale"], m["pale"][:6]); check("a drop-down keeps its arrow while it's focused", "url(" in await ev("(() => { const s = document.querySelector('#mForm select'); s.focus(); return getComputedStyle(s).backgroundImage; })()")); await pg.keyboard.press("Escape")
        await ev("goTo('earnings')"); s = pg.locator(".stats .stat").nth(0); check("late money is the first number on Earnings", "Late" in await s.inner_text() and "$200" in await s.inner_text(), await s.inner_text())
        late, owed, bad = await ev("(() => { const c = (e) => getComputedStyle(e).color, v = document.querySelectorAll('.stats .stat .v'), t = document.body.appendChild(document.createElement('i')); t.style.color = 'var(--bad)'; return [c(v[0]), c(v[1]), c(t)]; })()"); check("…in red, and what's owed isn't", late == bad != owed, [late, owed, bad])
        await ev("goTo('overview')"); check("on Home only the late line is red", await ev("(() => { const h = document.querySelector('.move h2'), o = document.querySelector('.move .also .t'); return !o || getComputedStyle(h).color !== getComputedStyle(o).color; })()"))
        await ev("S.studio.push({...S.studio[0], id: 'chk', title: 'chk', ok: false, when: 0, grade: {score: 8, verdict: 'Good', hook: {score: 8, why: 'ok'}, soundOff: {score: 8, why: 'ok'}, pace: {score: 8, why: 'ok'}, rules: {score: 8, why: 'ok'}, fixes: ['Add #ad'], caption: 'c', at: today(), heard: true}}); render(); openVideo('chk')"); await pg.wait_for_timeout(100)
        shown = await ev("[...document.querySelectorAll('#vd .btnrow .btn')].filter((x) => x.checkVisibility()).map((x) => x.innerText.trim())"); check("a video leads with Looks good, four buttons at most", shown and shown[0] == "Looks good" and len(shown) <= 4, shown)
        await pg.click("#vd .more summary"); check("…and the rest are under More", await pg.locator("#vd [data-vdo=hooks]").is_visible() and await pg.locator("#vd [data-vdo=chat]").is_visible()); box = await pg.locator("#vd .more > div").bounding_box(); check("…which stays on screen", box["y"] >= 0 and box["x"] >= 0, box)
        await ev("closeVideo && closeVideo()") if await ev("typeof closeVideo === 'function'") else await pg.click("#vd [data-vdo=close]")
        await ev("openPost ? openPost('a1') : 0") if await ev("typeof openPost === 'function'") else await ev("(() => { goTo('posts'); })()")
        await ev("goTo('posts')"); await pg.wait_for_timeout(100); a = await ev("[...document.querySelectorAll('.vt a')].map((x) => x.getBoundingClientRect().width)"); check("arrows that open a post are easy to hit", all(x >= 24 for x in a), a[:3])
        await pg.set_viewport_size({"width": 980, "height": 620})
        for v in ("overview", "earnings", "recap", "kit"): await ev("v => goTo(v)", v); check(f"{v} fits the smallest window", await ev("document.querySelector('.main').scrollWidth <= document.querySelector('.main').clientWidth + 1"))
        check("no errors", not errs, errs[:3]); await b.close()
    bad = [r for r in results if not r[0]]; print(f"\n{len(results) - len(bad)}/{len(results)} passed")
asyncio.run(main())
