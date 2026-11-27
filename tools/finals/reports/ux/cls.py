"""Layout shift (CLS) on first load of the library, reader and profile (Student, 390 and 1440)."""
from ux_lib import *
ART = "25e4b7ff272b0f77e88b456eef49aa1d"
INIT = "window.__cls = []; new PerformanceObserver(l => l.getEntries().forEach(e => e.hadRecentInput || window.__cls.push([Math.round(e.startTime), e.value.toFixed(3), e.sources ? e.sources.map(s => s.node ? (s.node.className || s.node.nodeName).toString().slice(0, 40) : '?').join(' | ') : '']))).observe(Object.fromEntries([['type', 'layout-shift'], ['buffered', true]]));"
with sync_playwright() as p:
    b = launch(p)
    for w in [390, 1440]:
        for name, path in [("library", "/?persona=policy_student"), ("reader", "/read/" + ART + "?persona=policy_student"), ("profile", "/profile?persona=policy_student"), ("digest", "/digest?persona=policy_student")]:
            ctx = context(b, w, os.path.join(HERE, ".state-student.json"))
            ctx.add_init_script(INIT)
            pg = ctx.new_page()
            pg.goto(URL + path, wait_until="domcontentloaded")
            pg.wait_for_timeout(7000)
            shifts = pg.evaluate("() => window.__cls")
            total = sum(float(s[1]) for s in shifts)
            print(name, w, "CLS", round(total, 3), [s for s in shifts if float(s[1]) > 0.01][:6])
            ctx.close()
    b.close()
