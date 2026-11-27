"""Step 2: fresh demo, time the setup overlay, switch persona from the header menu, then capture the
library tabs at 390/768/1440 in light and dark. Saves the demo session for later steps."""
import sys
from ux_lib import *

persona_label = sys.argv[1] if len(sys.argv) > 1 else "Professional"
key = dict(Professional="trader", Student="policy_student", Explorer="newcomer")[persona_label]
slug = dict(trader="pro", policy_student="student", newcomer="explorer")[key]
state = os.path.join(HERE, ".state-" + slug + ".json")

with sync_playwright() as p:
    b = launch(p)
    if not os.path.exists(state):
        ctx = context(b, 390)
        pg = ctx.new_page()
        pg.goto(URL + "/", wait_until="networkidle")
        pg.get_by_role("button", name="Try the demo").first.click()
        t0 = time.time()
        seen = False
        while time.time() - t0 < 90:
            pg.wait_for_timeout(250)
            vis = pg.locator(".demo-setup[data-visible=true]").count()
            if vis:
                seen = True
            if seen and not vis:
                break
        print("first copy overlay seconds", round(time.time() - t0, 1))
        pg.wait_for_timeout(1500)
        shot(pg, "library-explorer-390-light-firstload")
        if key != "newcomer":
            pg.locator("[data-persona-chip]").click()
            pg.wait_for_timeout(500)
            shot(pg, "persona-menu-390-light")
            for c in pg.locator(".persona__option").all():
                bb = c.bounding_box()
                print("option box", bb)
            print("hscroll with menu", hscroll(pg))
            pg.locator(".persona__option", has_text=persona_label).first.click()
            t0 = time.time()
            seen = False
            while time.time() - t0 < 90:
                pg.wait_for_timeout(250)
                vis = pg.locator(".demo-setup[data-visible=true]").count()
                if vis and not seen:
                    seen = True
                    pg.wait_for_timeout(300)
                    shot(pg, "demo-setup-" + slug + "-390-light")
                if seen and not vis:
                    break
            print("switch overlay seconds", round(time.time() - t0, 1), pg.url)
            pg.wait_for_timeout(2000)
        ctx.storage_state(path=state, indexed_db=True)
        ctx.close()

    for w in WIDTHS:
        for theme in ["light", "dark"]:
            ctx = context(b, w, state)
            pg = ctx.new_page()
            pg.goto(URL + "/?persona=" + key, wait_until="networkidle")
            set_theme(pg, theme)
            for tab in ["foryou", "topics", "saved"]:
                q = "" if tab == "foryou" else "&tab=" + tab
                pg.goto(URL + "/?persona=" + key + q, wait_until="networkidle")
                pg.wait_for_timeout(2500)
                name = "library-" + tab + "-" + slug + "-" + str(w) + "-" + theme
                shot(pg, name)
                if w == 390 and theme == "light":
                    shot(pg, name + "-full", full=True)
                    print("==", tab, hscroll(pg))
                    print(text(pg)[:2500])
                    print("forbidden:", forbidden_hits(text(pg)))
                    small = [c for c in controls(pg) if int(c[4].split("x")[1]) < 44 or int(c[4].split("x")[0]) < 24]
                    print("small targets:", small[:30])
                elif w != 390:
                    sw = hscroll(pg)
                    if sw[0] > sw[1]:
                        print("HSCROLL", name, sw)
            ctx.close()
    b.close()
