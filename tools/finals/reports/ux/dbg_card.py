"""Debug: does the open note's Background text change while it stays open? Logs API calls."""
import sys
from ux_lib import *
ART = "25e4b7ff272b0f77e88b456eef49aa1d"
w = int(sys.argv[1]) if len(sys.argv) > 1 else 390
with sync_playwright() as p:
    b = launch(p)
    ctx = context(b, w, os.path.join(HERE, ".state-student.json"))
    pg = ctx.new_page()
    log = []
    pg.on("request", lambda r: log.append(("REQ", round(time.time() % 1000, 1), r.method, r.url.split("run.app")[-1][:110])) if "run.app" in r.url else None)
    pg.on("response", lambda r: log.append(("RES", round(time.time() % 1000, 1), r.status, r.url.split("run.app")[-1][:110])) if "run.app" in r.url else None)
    pg.goto(URL + "/read/" + ART + "?persona=policy_student", wait_until="domcontentloaded")
    pg.wait_for_timeout(6000)
    log.append(("---- click", round(time.time() % 1000, 1)))
    pg.locator(".rl-mark").first.click()
    seen = []
    for i in range(15):
        pg.wait_for_timeout(2000)
        t = pg.evaluate("() => (e => e ? e.innerText.slice(0, 70) : null)(document.querySelector('.rl-card__text'))")
        seen.append((i * 2, t))
    for s in seen:
        print(s)
    for l in log:
        if "explain" in str(l) or "----" in str(l) or "annotate" in str(l):
            print(l)
    b.close()
