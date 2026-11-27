"""Step 7: Guess first? flow (chip, question, answer, note), an offline note, the phone sheet's focus,
and keyboard tabbing through the library and the reader (390 and 1440, light)."""
import sys
from ux_lib import *

ART = "25e4b7ff272b0f77e88b456eef49aa1d"
state = os.path.join(HERE, ".state-student.json")
FOCUS = "() => (e => [e.tagName, (e.getAttribute('aria-label') || e.innerText || '').trim().replace(/\\s+/g, ' ').slice(0, 45), getComputedStyle(e).outlineStyle + ' ' + getComputedStyle(e).outlineWidth, Math.round(e.getBoundingClientRect().top), Math.round(e.getBoundingClientRect().width) + 'x' + Math.round(e.getBoundingClientRect().height)])(document.activeElement)"
part = sys.argv[1]

with sync_playwright() as p:
    b = launch(p)
    if part == "guess":
        for w in [390, 1440]:
            for theme in ["light", "dark"]:
                tag = "student-" + str(w) + "-" + theme
                ctx = context(b, w, state)
                pg = ctx.new_page()
                pg.goto(URL + "/read/" + ART + "?persona=policy_student", wait_until="domcontentloaded")
                set_theme(pg, theme)
                pg.wait_for_timeout(6000)
                chip = pg.locator(".rl-guess-chip").first
                if not chip.count():
                    print("no guess chip", tag)
                    ctx.close()
                    continue
                chip.scroll_into_view_if_needed()
                chip.click()
                pg.wait_for_timeout(1500)
                shot(pg, "guess-question-" + tag)
                if theme == "light":
                    print(tag, "guess text:", pg.evaluate("() => (e => e ? e.innerText : 'none')(document.querySelector('.rl-guess'))"))
                    print(tag, "guess controls:", pg.evaluate("() => [...document.querySelectorAll('.rl-guess button')].map(x => x.innerText.trim().slice(0, 50) + ' ' + Math.round(x.getBoundingClientRect().width) + 'x' + Math.round(x.getBoundingClientRect().height))"))
                opts = pg.locator(".rl-guess button")
                if opts.count() > 1:
                    opts.nth(1).click()
                    pg.wait_for_timeout(2500)
                    shot(pg, "guess-answered-" + tag)
                    if theme == "light":
                        print(tag, "after answer:", pg.evaluate("() => (e => e ? e.innerText : 'none')(document.querySelector('.rl-guess'))")[:600])
                        print(tag, "forbidden:", forbidden_hits(pg.evaluate("() => (e => e ? e.innerText : '')(document.querySelector('.rl-guess'))")))
                ctx.close()
    if part == "offline":
        for w in [390, 1440]:
            ctx = context(b, w, state)
            pg = ctx.new_page()
            pg.goto(URL + "/read/" + ART + "?persona=policy_student", wait_until="domcontentloaded")
            pg.wait_for_timeout(6000)
            pg.context.set_offline(True)
            m = pg.locator(".rl-mark").nth(5)
            m.scroll_into_view_if_needed()
            pg.wait_for_timeout(300)
            m.click()
            for i in range(4):
                pg.wait_for_timeout(2000)
                print(w, "t", 2 * (i + 1), pg.evaluate("() => (c => c ? [c.hidden, c.querySelector('.rl-card__explain') ? c.querySelector('.rl-card__explain').dataset.state : '-', c.innerText.slice(0, 200).replace(/\\n/g, ' / ')] : 'none')(document.querySelector('.rl-card'))"))
            shot(pg, "offline-note-student-" + str(w) + "-light")
            ctx.close()
    if part == "keys":
        for w, path, name in [(1440, "/?persona=policy_student", "library"), (390, "/?persona=policy_student", "library"), (1440, "/read/" + ART + "?persona=policy_student", "reader"), (390, "/read/" + ART + "?persona=policy_student", "reader"), (1440, "/profile?persona=policy_student", "profile")]:
            ctx = context(b, w, state)
            pg = ctx.new_page()
            pg.goto(URL + path, wait_until="domcontentloaded")
            pg.wait_for_timeout(6000)
            print("==", name, w)
            nofocus = 0
            for i in range(45):
                pg.keyboard.press("Tab")
                pg.wait_for_timeout(90)
                f = pg.evaluate(FOCUS)
                if "none" in f[2]:
                    nofocus += 1
                print("  tab", i + 1, f)
                if i in (0, 8, 20):
                    shot(pg, "keys-" + name + "-" + str(w) + "-tab" + str(i + 1))
            print("  stops without an outline:", nofocus)
            ctx.close()
    b.close()
