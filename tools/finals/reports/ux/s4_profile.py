"""Step 4: profile (map, growth, Learning settings, goals), digest and the account menu, per persona,
at the given widths and themes. Read-only: no switches are flipped."""
import sys
from ux_lib import *

slug = sys.argv[1]
widths = [int(w) for w in sys.argv[2].split(",")] if len(sys.argv) > 2 else WIDTHS
themes = sys.argv[3].split(",") if len(sys.argv) > 3 else ["light", "dark"]
key = dict(pro="trader", student="policy_student", explorer="newcomer")[slug]
state = os.path.join(HERE, ".state-" + slug + ".json")

with sync_playwright() as p:
    b = launch(p)
    for w in widths:
        for theme in themes:
            tag = slug + "-" + str(w) + "-" + theme
            first = w == widths[0] and theme == themes[0]
            ctx = context(b, w, state)
            pg = ctx.new_page()
            pg.goto(URL + "/profile?persona=" + key, wait_until="networkidle")
            set_theme(pg, theme)
            pg.wait_for_timeout(3000)
            shot(pg, "profile-top-" + tag)
            print("==", tag, "profile hscroll", hscroll(pg))
            if first or w == 1440:
                shot(pg, "profile-full-" + tag, full=True)
            if first:
                print(text(pg)[:6000])
                print("forbidden:", forbidden_hits(text(pg)))
                small = [c for c in controls(pg) if int(c[4].split("x")[1]) < 44 or int(c[4].split("x")[0]) < 24]
                print("small targets:", small[:40])
                print("headings:", pg.evaluate("() => [...document.querySelectorAll('h1,h2,h3')].map(h => h.tagName + ' ' + h.innerText.trim().slice(0, 60))"))
            # Growth view toggle, if any.
            for label in ["How your knowledge grew", "Growth", "Over time", "Show growth"]:
                g = pg.get_by_role("button", name=label)
                if g.count():
                    g.first.scroll_into_view_if_needed()
                    g.first.click()
                    pg.wait_for_timeout(2500)
                    shot(pg, "growth-" + tag)
                    if first:
                        print("growth via", label)
                    break
            # Digest.
            pg.goto(URL + "/digest?persona=" + key, wait_until="networkidle")
            pg.wait_for_timeout(3000)
            shot(pg, "digest-" + tag)
            if first or w == 1440:
                shot(pg, "digest-full-" + tag, full=True)
            if first:
                print("DIGEST:", text(pg)[:3000])
                print("forbidden:", forbidden_hits(text(pg)))
                print("digest hscroll", hscroll(pg))
            # Account menu.
            pg.goto(URL + "/?persona=" + key, wait_until="networkidle")
            pg.wait_for_timeout(1500)
            pg.locator(".account__chip").click()
            pg.wait_for_timeout(600)
            shot(pg, "account-menu-" + tag)
            if first:
                print("ACCOUNT:", pg.evaluate("() => document.querySelector('.account__panel').innerText"))
                print("account controls:", pg.evaluate("() => [...document.querySelectorAll('.account__panel button, .account__panel a')].map(e => e.innerText.trim() + ' ' + Math.round(e.getBoundingClientRect().width) + 'x' + Math.round(e.getBoundingClientRect().height))"))
                print("panel box:", pg.evaluate("() => (r => [r.left, r.right, r.bottom, innerWidth])(document.querySelector('.account__panel').getBoundingClientRect())"))
            ctx.close()
    b.close()
