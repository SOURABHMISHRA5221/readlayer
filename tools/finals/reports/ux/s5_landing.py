"""Step 5: the signed-out landing at 320/390/768/1440 in light and dark, hscroll, keyboard tab order
and focus visibility for the first stops, and axe (wcag2a/aa)."""
from ux_lib import *

AXE = open(os.path.join(HERE, "../../../../node_modules/.pnpm/axe-core@4.10.3/node_modules/axe-core/axe.min.js")).read()
AXE_RUN = "o => axe.run(document, o).then(r => r.violations.map(v => [v.id, v.impact, v.nodes.length, v.nodes.slice(0, 5).map(n => n.target.join(' ') + ' :: ' + (n.any[0] ? n.any[0].message.slice(0, 140) : '')).join(' || ')]))"
FOCUS = "() => (e => [e.tagName, (e.getAttribute('aria-label') || e.innerText || '').trim().slice(0, 40), getComputedStyle(e).outlineStyle + ' ' + getComputedStyle(e).outlineWidth + ' ' + getComputedStyle(e).outlineColor + ' | shadow ' + getComputedStyle(e).boxShadow.slice(0, 40)])(document.activeElement)"


def axe(pg, label):
    pg.add_script_tag(content=AXE)
    res = pg.evaluate(AXE_RUN, dict(runOnly=["wcag2a", "wcag2aa", "best-practice"]))
    print("AXE", label)
    for v in res:
        print("   ", v)


with sync_playwright() as p:
    b = launch(p)
    for w in [320, 390, 768, 1440]:
        for theme in ["light", "dark"]:
            tag = str(w) + "-" + theme
            ctx = context(b, w)
            pg = ctx.new_page()
            pg.goto(URL + "/", wait_until="networkidle")
            set_theme(pg, theme)
            pg.wait_for_timeout(1200)
            shot(pg, "landing-top-" + tag)
            print("==", tag, "hscroll", hscroll(pg))
            if w in (390, 1440) and theme == "light":
                shot(pg, "landing-full-" + tag, full=True)
            if w in (390, 1440):
                axe(pg, "landing " + tag)
            if w == 1440 and theme == "light":
                pg.mouse.click(5, 300)
                for i in range(14):
                    pg.keyboard.press("Tab")
                    pg.wait_for_timeout(120)
                    print("tab", i + 1, pg.evaluate(FOCUS))
                    if i in (0, 2, 5):
                        shot(pg, "landing-focus-tab" + str(i + 1) + "-" + tag)
            ctx.close()
    # Reduced motion: does the landing still autoplay its clips?
    ctx = context(b, 1440, reduced=True)
    pg = ctx.new_page()
    pg.goto(URL + "/", wait_until="networkidle")
    pg.wait_for_timeout(1500)
    print("reduced motion: videos", pg.evaluate("() => [...document.querySelectorAll('video')].map(v => [v.autoplay, v.paused, v.getAttribute('src') ? 1 : 0].join(','))"))
    print("reduced motion: animations running", pg.evaluate("() => document.getAnimations().filter(a => a.playState === 'running').map(a => (a.animationName || a.constructor.name) + ':' + (a.effect && a.effect.getTiming ? a.effect.getTiming().duration : '')).slice(0, 20)"))
    b.close()
