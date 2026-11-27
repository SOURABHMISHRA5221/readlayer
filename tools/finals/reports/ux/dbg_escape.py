"""Debug: how does the note card close (Escape, close button, scrim tap) at a width?"""
import sys
from ux_lib import *
ART = "25e4b7ff272b0f77e88b456eef49aa1d"
w = int(sys.argv[1])
STATE_JS = "() => (c => c ? [c.hidden, c.getAttribute('data-mode'), getComputedStyle(c).visibility, document.activeElement.className, document.activeElement.tagName] : 'none')(document.querySelector('.rl-card'))"
with sync_playwright() as p:
    b = launch(p)
    ctx = context(b, w, os.path.join(HERE, ".state-student.json"))
    pg = ctx.new_page()
    pg.goto(URL + "/read/" + ART + "?persona=policy_student", wait_until="domcontentloaded")
    pg.wait_for_timeout(6000)
    pg.locator(".rl-mark").first.click()
    pg.wait_for_timeout(2500)
    print("open:", pg.evaluate(STATE_JS))
    print("close-ish buttons:", pg.evaluate("() => [...document.querySelectorAll('.rl-card button')].map(x => (x.getAttribute('aria-label') || x.innerText).trim().slice(0, 30) + (x.offsetParent ? '' : ' [hidden]'))"))
    shot(pg, "_dbg-open-" + str(w))
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(800)
    print("after Escape:", pg.evaluate(STATE_JS))
    pg.locator(".rl-card").focus()
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(800)
    print("after focus+Escape:", pg.evaluate(STATE_JS))
    pg.mouse.click(w // 2, 30)
    pg.wait_for_timeout(800)
    print("after outside tap:", pg.evaluate(STATE_JS))
    shot(pg, "_dbg-after-" + str(w))
    b.close()
