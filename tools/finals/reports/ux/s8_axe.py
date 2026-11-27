"""Step 8: axe-core (wcag2a, wcag2aa) on the signed-in surfaces, light and dark, plus the map focus ring."""
from ux_lib import *

ART = "25e4b7ff272b0f77e88b456eef49aa1d"
AXE = open(os.path.join(HERE, "../../../../node_modules/.pnpm/axe-core@4.10.3/node_modules/axe-core/axe.min.js")).read()
AXE_RUN = "o => axe.run(document, o).then(r => r.violations.map(v => [v.id, v.impact, v.nodes.length, v.nodes.slice(0, 6).map(n => n.target.join(' ') + ' :: ' + (n.any[0] ? n.any[0].message.slice(0, 160) : (n.all[0] ? n.all[0].message.slice(0, 160) : ''))).join(' || ')]))"
PAGES = [
    ("library-foryou", "/?persona=policy_student", None),
    ("library-saved", "/?persona=policy_student&tab=saved", None),
    ("reader", "/read/" + ART + "?persona=policy_student", None),
    ("reader-card", "/read/" + ART + "?persona=policy_student", "card"),
    ("profile", "/profile?persona=policy_student", None),
    ("digest", "/digest?persona=policy_student", None),
]
with sync_playwright() as p:
    b = launch(p)
    for w in [390, 1440]:
        for theme in ["light", "dark"]:
            for name, path, extra in PAGES:
                if w == 1440 and name in ("library-saved",):
                    continue
                ctx = context(b, w, os.path.join(HERE, ".state-student.json"))
                pg = ctx.new_page()
                pg.goto(URL + path, wait_until="domcontentloaded")
                set_theme(pg, theme)
                pg.wait_for_timeout(6000)
                if extra == "card":
                    pg.locator(".rl-mark").first.click()
                    pg.wait_for_timeout(3000)
                pg.add_script_tag(content=AXE)
                res = pg.evaluate(AXE_RUN, dict(runOnly=["wcag2a", "wcag2aa"]))
                print("AXE", name, w, theme, "violations:", len(res))
                for v in res:
                    print("   ", v[0], v[1], v[2], "|", v[3][:900])
                if name == "profile" and theme == "light" and w == 1440:
                    g = pg.locator("svg [tabindex='0']").first
                    if g.count():
                        g.focus()
                        g.scroll_into_view_if_needed()
                        pg.wait_for_timeout(300)
                        shot(pg, "keys-profile-map-node-focus-1440-light")
                ctx.close()
    b.close()
