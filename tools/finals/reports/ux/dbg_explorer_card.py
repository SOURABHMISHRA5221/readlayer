"""Debug: Explorer's notes at 1440 (the stage width): Hindi or English, settled or still writing?"""
import json
from ux_lib import *
ART = "25e4b7ff272b0f77e88b456eef49aa1d"
with sync_playwright() as p:
    b = launch(p)
    ctx = context(b, 1440, os.path.join(HERE, ".state-explorer.json"))
    pg = ctx.new_page()
    calls = []
    def on_req(r):
        if "/v1/explain" in r.url and r.method == "POST":
            try:
                body = json.loads(r.post_data or "null")
            except Exception:
                body = None
            calls.append(("POST", sorted(body.keys()) if isinstance(body, dict) else None, (body or dict()).get("language") if isinstance(body, dict) else None))
    pg.on("request", on_req)
    pg.goto(URL + "/read/" + ART, wait_until="domcontentloaded")
    pg.wait_for_timeout(7000)
    labels = pg.evaluate("() => [...document.querySelectorAll('.rl-mark')].map(m => m.innerText)")
    print("marks", labels, "prefetch calls", calls)
    for target in ["RBI", "bond yields"]:
        m = pg.locator(".rl-mark", has_text=target).first
        if not m.count():
            continue
        m.scroll_into_view_if_needed()
        pg.wait_for_timeout(300)
        m.click()
        for t in [1, 4, 8]:
            pg.wait_for_timeout(1000 if t == 1 else 3000 if t == 4 else 4000)
            print(target, "t", t, pg.evaluate("() => (c => c ? c.innerText.slice(0, 260).replace(/\\n/g, ' / ') : 'none')(document.querySelector('.rl-card'))"))
        shot(pg, "card-explorer-" + target.replace(" ", "") + "-1440-light-settled")
        pg.mouse.click(700, 60)
        pg.wait_for_timeout(600)
    print("calls", calls)
    b.close()
