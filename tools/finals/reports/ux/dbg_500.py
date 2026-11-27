"""Debug: how often does the reader's first load answer an error, and which call (status codes only)."""
from ux_lib import *
ART = "25e4b7ff272b0f77e88b456eef49aa1d"
with sync_playwright() as p:
    b = launch(p)
    for slug, key in [("explorer", "newcomer"), ("student", "policy_student"), ("explorer", "newcomer"), ("student", "policy_student"), ("explorer", "newcomer"), ("pro", "trader"), ("explorer", "newcomer"), ("student", "policy_student")]:
        ctx = context(b, 390, os.path.join(HERE, ".state-" + slug + ".json"))
        pg = ctx.new_page()
        bad = []
        pg.on("response", lambda r: bad.append((r.status, r.request.method, r.url.split("run.app")[-1].split("?")[0][:60])) if "run.app" in r.url and r.status >= 400 else None)
        pg.goto(URL + "/read/" + ART + "?persona=" + key, wait_until="domcontentloaded")
        pg.wait_for_timeout(7000)
        print(slug, "marks", pg.locator(".rl-mark").count(), "errors", bad)
        ctx.close()
    b.close()
