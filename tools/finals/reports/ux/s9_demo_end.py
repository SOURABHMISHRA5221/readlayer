"""Step 9: a fresh demo at 1440 dark and 768 light: landing View as -> Try the demo -> setup overlay ->
library -> account menu -> End demo. Plus which fonts load for a Hindi note (Explorer, 390)."""
from ux_lib import *

ART = "25e4b7ff272b0f77e88b456eef49aa1d"
with sync_playwright() as p:
    b = launch(p)
    for w, theme, who in [(1440, "dark", "Student"), (768, "light", "Professional")]:
        tag = str(w) + "-" + theme
        ctx = context(b, w)
        pg = ctx.new_page()
        pg.goto(URL + "/", wait_until="networkidle")
        set_theme(pg, theme)
        pg.locator(".segmented__option", has_text=who).first.click()
        pg.wait_for_timeout(500)
        pg.get_by_role("button", name="Try the demo").first.click()
        t0 = time.time()
        seen = False
        while time.time() - t0 < 60:
            pg.wait_for_timeout(200)
            vis = pg.locator(".demo-setup[data-visible=true]").count()
            if vis and not seen:
                seen = True
                pg.wait_for_timeout(250)
                shot(pg, "demo-setup-" + who.lower() + "-" + tag)
            if seen and not vis:
                break
        print(tag, "overlay seen", seen, "seconds", round(time.time() - t0, 1), pg.url)
        pg.wait_for_timeout(2500)
        shot(pg, "library-after-setup-" + who.lower() + "-" + tag)
        pg.locator(".account__chip").click()
        pg.wait_for_timeout(500)
        pg.get_by_role("button", name="End demo").click()
        pg.wait_for_timeout(250)
        shot(pg, "end-demo-busy-" + tag)
        print(tag, "after End demo tap:", pg.evaluate("() => (e => e ? e.innerText : 'panel gone')(document.querySelector('.account__panel'))"))
        pg.wait_for_timeout(4000)
        shot(pg, "end-demo-after-" + tag)
        print(tag, "after End demo:", pg.url, text(pg)[:200].replace("\n", " / "))
        ctx.close()
    ctx = context(b, 390, os.path.join(HERE, ".state-explorer.json"))
    pg = ctx.new_page()
    pg.goto(URL + "/read/" + ART, wait_until="domcontentloaded")
    pg.wait_for_timeout(6000)
    pg.locator(".rl-mark").first.click()
    pg.wait_for_timeout(3000)
    print("fonts loaded:", pg.evaluate("() => [...document.fonts].filter(f => f.status === 'loaded').map(f => f.family + ' ' + f.weight).join(', ')"))
    print("Hindi text font:", pg.evaluate("() => (e => e ? [getComputedStyle(e).fontFamily, e.lang || e.closest('[lang]')?.lang] : 'none')(document.querySelector('.rl-card__text'))"))
    ctx.close()
    b.close()
