"""Debug: at 1440x900 and 1440x1000, is part of the open note (Why would this be true?) scrolled out of sight?"""
from ux_lib import *
ART = "25e4b7ff272b0f77e88b456eef49aa1d"
JS = "() => [...document.querySelectorAll('.rl-card *')].filter(e => e.scrollHeight > e.clientHeight + 4 && ['auto', 'scroll'].includes(getComputedStyle(e).overflowY)).map(e => e.className + ' ' + e.scrollHeight + '/' + e.clientHeight)"
WHY = "() => (b => b ? (r => [Math.round(r.top), Math.round(r.bottom), innerHeight, (c => Math.round(c.top) + '-' + Math.round(c.bottom))(b.closest('.rl-card__body').getBoundingClientRect())])(b.getBoundingClientRect()) : 'no why button')([...document.querySelectorAll('.rl-card button')].find(x => x.innerText.includes('Why would')))"
with sync_playwright() as p:
    b = launch(p)
    for h in [800, 900]:
        ctx = b.new_context(viewport=dict(width=1440, height=h), device_scale_factor=2, storage_state=os.path.join(HERE, ".state-pro.json"))
        pg = ctx.new_page()
        pg.goto(URL + "/read/" + ART + "?persona=trader", wait_until="domcontentloaded")
        pg.wait_for_timeout(6000)
        m = pg.locator(".rl-mark").first
        m.scroll_into_view_if_needed()
        m.click()
        pg.wait_for_timeout(3000)
        print(h, "scrollers", pg.evaluate(JS), "why button", pg.evaluate(WHY))
        shot(pg, "card-pro-1440x" + str(h) + "-light-why-hidden")
        ctx.close()
    b.close()
