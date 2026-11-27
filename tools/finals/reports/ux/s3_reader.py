"""Step 3: the shared demo article per persona and width/theme: page with notes, the note card,
prompts (Before you read, Guess first?, Know this?), the end (recap, recheck typing state).
Recheck waiting/result/error are forced with a mocked POST (no model call)."""
import json
import sys
from ux_lib import *

ART = "25e4b7ff272b0f77e88b456eef49aa1d"
slug = sys.argv[1]
widths = [int(w) for w in sys.argv[2].split(",")] if len(sys.argv) > 2 else WIDTHS
themes = sys.argv[3].split(",") if len(sys.argv) > 3 else ["light", "dark"]
key = dict(pro="trader", student="policy_student", explorer="newcomer")[slug]
state = os.path.join(HERE, ".state-" + slug + ".json")
MOCK_DELAY_MS = 16000
PENDING = []


def mock_compare(route):
    req = route.request
    if req.method != "POST" or "/offer" in req.url or "/transcribe" in req.url:
        return route.continue_()
    body = dict(
        points=[
            dict(id="p1", text="Sensex and Nifty fell as crude oil stayed high.", state="captured", quote="markets fell because oil was expensive", sources=[]),
            dict(id="p2", text="Wholesale inflation rose, adding to the pressure.", state="partly", quote="prices going up", sources=[]),
            dict(id="p3", text="Foreign investors kept selling Indian shares.", state="not_mentioned", quote=None, sources=[]),
        ],
        caught=["p1", "p2"], look_at=["p3"], differently=[],
    )
    PENDING.append((route, json.dumps(body)))


def wait_marks(pg, t=20):
    last, stable = -1, 0
    for _ in range(t * 2):
        pg.wait_for_timeout(500)
        n = pg.locator(".rl-mark").count()
        stable = stable + 1 if n == last and n > 0 else 0
        last = n
        if stable >= 4:
            break
    return last


with sync_playwright() as p:
    b = launch(p)
    for w in widths:
        for theme in themes:
            tag = slug + "-" + str(w) + "-" + theme
            ctx = context(b, w, state)
            pg = ctx.new_page()
            pg.goto(URL + "/read/" + ART + "?persona=" + key, wait_until="domcontentloaded")
            set_theme(pg, theme)
            t0 = time.time()
            n = wait_marks(pg)
            print("==", tag, "marks", n, "after", round(time.time() - t0, 1), "s; hscroll", hscroll(pg))
            shot(pg, "reader-top-" + tag)
            first = w == widths[0] and theme == themes[0]
            if first:
                shot(pg, "reader-full-" + tag, full=True)
                labels = pg.evaluate("() => [...document.querySelectorAll('.rl-mark')].map(m => m.innerText)")
                print("marks:", labels)
                print("present:", pg.evaluate("() => ['.rl-preread', '.preread', '.rl-guess-chip', '.rl-ask', '.recheck', '.selfrate', '.end', '.rail', '.drawer', '.reader__disclaimer', '.coverage'].map(s => s + '=' + document.querySelectorAll(s).length).join(' ')"))
                small = [c for c in controls(pg) if int(c[4].split("x")[1]) < 44 or int(c[4].split("x")[0]) < 24]
                print("small targets:", small[:40])
            for sel, name in [(".preread, .rl-preread", "preread"), (".rl-guess-chip", "guess-chip"), (".rl-ask", "knowthis")]:
                loc = pg.locator(sel).first
                if loc.count():
                    loc.scroll_into_view_if_needed()
                    pg.wait_for_timeout(400)
                    shot(pg, name + "-" + tag)
            # Open the first note card.
            marks = pg.locator(".rl-mark")
            if marks.count():
                m = marks.first
                m.scroll_into_view_if_needed()
                pg.wait_for_timeout(300)
                m.click()
                pg.wait_for_timeout(3500)
                shot(pg, "card-" + tag)
                if first:
                    card_txt = pg.evaluate("() => (document.querySelector('.rl-card') || document.body).innerText")
                    print("card text:", card_txt[:1500])
                    print("card controls:", pg.evaluate("() => [...document.querySelectorAll('.rl-card button, .rl-card a')].filter(e => e.offsetParent).map(e => (e.getAttribute('aria-label') || e.innerText).trim().slice(0, 50) + ' ' + Math.round(e.getBoundingClientRect().width) + 'x' + Math.round(e.getBoundingClientRect().height))"))
                    print("card overflow:", pg.evaluate("() => (c => c ? [c.scrollWidth, c.clientWidth, Math.round(c.getBoundingClientRect().right), Math.round(c.getBoundingClientRect().bottom), innerHeight] : null)(document.querySelector('.rl-card'))"))
                pg.keyboard.press("Escape")
                pg.wait_for_timeout(500)
                if pg.locator(".rl-card:not([hidden])").count():
                    print("NOTE: card still open after Escape at", tag)
                    pg.mouse.click(w // 2, 20)
                    pg.wait_for_timeout(500)
            # The end of the article.
            end = pg.locator(".reader__end")
            if end.count():
                end.scroll_into_view_if_needed()
                pg.wait_for_timeout(2500)
                pg.evaluate("() => document.querySelector('.reader__end').scrollIntoView()")
                pg.wait_for_timeout(1500)
                shot(pg, "end-" + tag)
                if first:
                    print("end text:", pg.evaluate("() => document.querySelector('.reader__end').innerText")[:1500])
                start = pg.get_by_role("button", name="Let me try")
                link = pg.get_by_role("button", name="Put it in your own words")
                if start.count() or link.count():
                    pg.route("**/v1/recheck/**", mock_compare)
                    (start if start.count() else link).first.click()
                    pg.wait_for_timeout(600)
                    pg.locator("#recheck-text").fill("Markets fell because oil was expensive and prices going up.")
                    pg.locator(".recheck").scroll_into_view_if_needed()
                    shot(pg, "recheck-typing-" + tag)
                    if first:
                        print("recheck controls:", pg.evaluate("() => [...document.querySelectorAll('.recheck button, .recheck textarea')].map(e => (e.getAttribute('aria-label') || e.innerText || e.tagName).trim().slice(0, 40) + ' ' + Math.round(e.getBoundingClientRect().width) + 'x' + Math.round(e.getBoundingClientRect().height))"))
                    pg.get_by_role("button", name="Check", exact=True).click()
                    pg.wait_for_timeout(2000)
                    shot(pg, "recheck-waiting-2s-mock-" + tag)
                    pg.wait_for_timeout(10000)
                    shot(pg, "recheck-waiting-12s-mock-" + tag)
                    while PENDING:
                        r, bd = PENDING.pop()
                        r.fulfill(status=200, content_type="application/json", body=bd)
                    pg.wait_for_timeout(1500)
                    pg.locator(".recheck").scroll_into_view_if_needed()
                    shot(pg, "recheck-result-mock-" + tag)
                    if first:
                        print("result text:", pg.evaluate("() => document.querySelector('.recheck').innerText")[:1200])
            ctx.close()
    b.close()
