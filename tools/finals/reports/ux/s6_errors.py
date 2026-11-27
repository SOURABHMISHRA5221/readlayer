"""Step 6: error, slow and empty states, forced by aborting or delaying API calls (no model calls).
390 light and dark for each; 1440 light for the library."""
from ux_lib import *

ART = "25e4b7ff272b0f77e88b456eef49aa1d"
state = os.path.join(HERE, ".state-student.json")
API = "**/readlayer-api-finals-*.run.app/**"
HELD = []


def run(b, w, theme, path, name, mode, after=None, wait=5000):
    ctx = context(b, w, state)
    pg = ctx.new_page()
    pg.goto(URL + "/?persona=policy_student", wait_until="domcontentloaded")
    set_theme(pg, theme)
    if mode == "abort":
        pg.route(API, lambda r: r.abort())
    elif mode == "500":
        pg.route(API, lambda r: r.fulfill(status=500, content_type="application/json", body="{}"))
    elif mode == "hold":
        pg.route(API, lambda r: HELD.append(r))
    pg.goto(URL + path, wait_until="domcontentloaded")
    pg.wait_for_timeout(wait)
    if after:
        after(pg)
    tag = name + "-" + str(w) + "-" + theme
    shot(pg, tag)
    t = text(pg)
    print("==", tag, "|", t.replace("\n", " / ")[:700])
    del HELD[:]
    ctx.close()


def offline_card(pg):
    pg.context.set_offline(True)
    pg.locator(".rl-mark").nth(3).click()
    pg.wait_for_timeout(4000)


def offline_ask(pg):
    pg.context.set_offline(True)
    b = pg.locator(".rl-ask__btn").first
    if b.count():
        b.scroll_into_view_if_needed()
        b.click()
        pg.wait_for_timeout(2500)


with sync_playwright() as p:
    b = launch(p)
    for theme in ["light", "dark"]:
        run(b, 390, theme, "/?persona=policy_student", "error-library-abort", "abort")
        run(b, 390, theme, "/?persona=policy_student&tab=topics", "error-topics-abort", "abort")
        run(b, 390, theme, "/?persona=policy_student&tab=saved", "error-saved-500", "500")
        run(b, 390, theme, "/read/" + ART + "?persona=policy_student", "error-reader-abort", "abort")
        run(b, 390, theme, "/profile?persona=policy_student", "error-profile-abort", "abort")
        run(b, 390, theme, "/digest?persona=policy_student", "error-digest-abort", "abort")
        run(b, 390, theme, "/read/" + ART + "?persona=policy_student", "loading-reader-held", "hold", wait=2500)
        run(b, 390, theme, "/?persona=policy_student", "loading-library-held", "hold", wait=2500)
        run(b, 390, theme, "/read/" + ART + "?persona=policy_student", "offline-card", None, after=offline_card, wait=7000)
        run(b, 390, theme, "/read/" + ART + "?persona=policy_student", "offline-knowthis", None, after=offline_ask, wait=7000)
        run(b, 390, theme, "/read/doesnotexist0000?persona=policy_student", "missing-article", None)
        run(b, 390, theme, "/nowhere", "missing-route", None, wait=2500)
    run(b, 1440, "light", "/?persona=policy_student", "error-library-abort", "abort")
    run(b, 1440, "light", "/read/" + ART + "?persona=policy_student", "offline-card", None, after=offline_card, wait=7000)
    b.close()
