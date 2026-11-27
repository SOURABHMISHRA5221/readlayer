"""Debug: trace an Escape keydown on the phone sheet."""
from ux_lib import *
ART = "25e4b7ff272b0f77e88b456eef49aa1d"
with sync_playwright() as p:
    b = launch(p)
    ctx = context(b, 390, os.path.join(HERE, ".state-student.json"))
    pg = ctx.new_page()
    pg.goto(URL + "/read/" + ART + "?persona=policy_student", wait_until="domcontentloaded")
    pg.wait_for_timeout(6000)
    pg.locator(".rl-mark").first.click()
    pg.wait_for_timeout(2500)
    print("cards:", pg.evaluate("() => document.querySelectorAll('.rl-card').length"), pg.evaluate("() => document.querySelector('.rl-card').parentElement.className"))
    pg.evaluate("() => (window.__k = [], window.addEventListener('keydown', e => window.__k.push(['cap', e.key, e.target.className, e.defaultPrevented].join(' ')), true), window.addEventListener('keydown', e => window.__k.push(['bub', e.key, e.defaultPrevented].join(' '))))")
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(500)
    print(pg.evaluate("() => window.__k"))
    print("hidden after:", pg.evaluate("() => document.querySelector('.rl-card').hidden"))
    pg.keyboard.press("Tab")
    pg.wait_for_timeout(300)
    print("focus after Tab:", pg.evaluate("() => document.activeElement.innerText.slice(0, 40)"))
    pg.keyboard.press("Escape")
    pg.wait_for_timeout(500)
    print("hidden after Tab+Esc:", pg.evaluate("() => document.querySelector('.rl-card').hidden"), pg.evaluate("() => window.__k"))
    b.close()
